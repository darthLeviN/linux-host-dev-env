"""Guided NVIDIA passthrough for a persistent, existing system libvirt VM."""
import argparse
import base64
import fcntl
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET

import libvirt as lv
import libvirt_qemu

PCI = Path('/sys/bus/pci/devices')
STATE = Path.home()/'.local/state/linux-host-dev-env'
URI = 'qemu:///system'


class Action(Exception):
    """A specific decision or intervention is needed."""


def require(ok, message):
    if not ok:
        raise Action(message)


def choose(items, label, requested=None, interactive=False, describe=str):
    if requested:
        require(requested in items, f'Choose an available {label}: '+', '.join(items))
        return requested
    if len(items) == 1:
        return items[0]
    if not interactive:
        raise Action(f'Which {label} should I use? Choices: '+', '.join(map(describe,items)))
    print(f'Which {label} should I use?')
    for i, name in enumerate(items, 1):
        print(f'  {i}. {describe(name)}')
    answer = input('Number: ').strip()
    require(answer in [str(i+1) for i in range(len(items))], 'Select a listed number when you run setup again.')
    return items[int(answer)-1]


def read(path):
    return path.read_text().strip() if path.is_file() else ''


def connected(dev):
    return any(read(p) == 'connected' for p in dev.glob('drm/card*/card*-*/status'))


def pair(gpu):
    return {gpu.name, gpu.name[:-1]+'1'}


def gpu_label(address):
    import shutil
    if shutil.which('lspci'):
        result = subprocess.run(['lspci','-D','-s',address], text=True, capture_output=True, timeout=5)
        if result.returncode == 0 and ': ' in result.stdout:
            return result.stdout.strip().split(': ',1)[1] + f' ({address})'
    return f'NVIDIA graphics ({address})'


def hardware(gpu, displays):
    audio = gpu.parent/(gpu.name[:-1]+'1')
    require((read(gpu/'boot_vga') == '0' or (not (gpu/'boot_vga').exists() and
            read(gpu/'class').startswith('0x0302'))) and not connected(gpu),
            'The selected GPU drives a host display. Switch the host to integrated graphics and move external displays off this GPU first.')
    require(any(d != gpu and connected(d) for d in displays),
            'Connect the desktop to a second graphics adapter. Setup needs to confirm the host will keep a display.')
    require(read(audio/'class').startswith('0x0403') and read(audio/'vendor') == '0x10de',
            'This GPU needs a matching NVIDIA audio function. Choose a supported GPU with graphics and HDMI audio.')
    group = gpu/'iommu_group/devices'
    require(group.is_dir(), 'Enable IOMMU (AMD-Vi or Intel VT-d) in firmware, boot Linux and run setup again.')
    require({p.name for p in group.iterdir()} == pair(gpu) and (audio/'iommu_group/devices').resolve() == group.resolve(),
            'The GPU shares hardware isolation with another device. Use a different slot or GPU with its own graphics and audio group.')
    require((gpu/'driver').resolve().name != 'nvidia' or not Path('/dev/nvidia-modeset').exists() or
            (gpu/'drm').is_dir(), 'Switch the desktop to integrated graphics so the NVIDIA display state can be checked.')


def unused(gpu):
    require(read(gpu/'vendor') == '0x10de' and read(gpu/'class').startswith('0x03'),
            'The graphics card changed. Run setup again to identify the current hardware.')
    nodes = [Path('/dev/dri')/p.name for p in (gpu/'drm').glob('*')
             if re.fullmatch(r'card\d+|renderD\d+', p.name)]
    for card in (gpu.parent/(gpu.name[:-1]+'1')).glob('sound/card*'):
        nodes.extend(Path('/dev/snd').glob('pcmC'+card.name[4:]+'D*'))
    info = read(Path('/proc/driver/nvidia/gpus')/gpu.name/'information')
    minor = re.search(r'Device Minor:\s*(\d+)',info)
    if minor:
        nodes.append(Path('/dev')/('nvidia'+minor[1]))
    else:
        nodes.extend(Path('/dev').glob('nvidia[0-9]*'))
    nodes = [p for p in nodes if p.exists()]
    if nodes:
        probe = subprocess.run(['fuser', '-s', *nodes], capture_output=True, timeout=8)
        require(probe.returncode == 1 and not probe.stderr,
                'Close host apps using NVIDIA graphics or HDMI audio, then run setup again. Your VM has not been started.')


def address(dev):
    a = dev.find('source/address')
    return '%04x:%02x:%02x.%x' % tuple(int(a.get(k, '0'), 0) for k in ('domain','bus','slot','function'))


def assigned(doc, gpu):
    devices = doc.findall('devices/hostdev')
    if not devices:
        return False
    require(len(devices) == 2 and all(d.get('type') == 'pci' and d.get('managed') == 'yes' for d in devices)
            and {address(d) for d in devices} == pair(gpu),
            'This VM already has a different device assignment. Choose a VM without other passed-through devices.')
    return True


def plan(xml, gpu):
    doc = ET.fromstring(xml)
    machine = doc.find('os/type')
    require(doc.get('type') == 'kvm' and machine is not None and 'q35' in machine.get('machine','')
            and machine.get('arch') == 'x86_64', 'Select an x86-64 KVM guest created with the Q35 chipset.')
    require(doc.find("os/loader[@type='pflash']") is not None or doc.find('os').get('firmware') == 'efi',
            'Select a VM installed with UEFI. Changing firmware on an existing legacy installation can make it unbootable.')
    require(doc.find("devices/video/model[@type='virtio']") is not None and doc.find('devices/graphics') is not None,
            'In Virtual Machine Manager, keep a graphical console and set Video to Virtio so you can see the guest during setup.')
    require(doc.find("devices/interface[@type='hostdev']") is None and
            not any('vfio-pci' in e.get('value','') for e in doc.iter()),
            'Choose a VM without manual PCI assignments or a passed-through network adapter.')
    if assigned(doc, gpu):
        return xml
    # Insert only the new devices. Preserve libvirt extensions, metadata and guest PCI addresses.
    additions = []
    for slot in sorted(pair(gpu)):
        dev = ET.Element('hostdev', mode='subsystem', type='pci', managed='yes')
        fields = dict(zip(('domain','bus','slot','function'), re.split('[:.]', slot)))
        ET.SubElement(ET.SubElement(dev,'source'), 'address', {k:'0x'+v for k,v in fields.items()})
        if slot == gpu.name:
            ET.SubElement(dev, 'rom', bar='off')
        additions.append(ET.tostring(dev, encoding='unicode'))
    before, sep, after = xml.rpartition('</devices>')
    result = before + '\n'.join(additions) + sep + after
    require(sep and assigned(ET.fromstring(result), gpu), 'Use a standard libvirt VM definition with a devices section.')
    return result


def guard(conn, vm):
    for other in conn.listAllDomains(lv.VIR_CONNECT_LIST_DOMAINS_ACTIVE):
        if other.UUIDString() == vm.UUIDString():
            continue
        doc = ET.fromstring(other.XMLDesc(0))
        if any(d.get('type') in ('pci','mdev') for d in doc.findall('devices/hostdev')) or \
                doc.find("devices/interface[@type='hostdev']") is not None:
            raise Action(f'{other.name()} is using passthrough. Save its work and shut it down before switching.')


def agent(vm, command, **args):
    payload = {'execute':command, 'arguments':args}
    return json.loads(libvirt_qemu.qemuAgentCommand(vm, json.dumps(payload), 4, 0))['return']


def guest_run(vm, path, arguments, limit, capture=True):
    proc = agent(vm, 'guest-exec', **{'path':path, 'arg':arguments, 'capture-output':capture})
    deadline = time.monotonic()+limit
    while time.monotonic() < deadline:
        status = agent(vm, 'guest-exec-status', pid=proc['pid'])
        if status.get('exited'):
            return status.get('exitcode'), base64.b64decode(status.get('out-data','')).decode(errors='replace').lower()
        time.sleep(.5 if limit < 30 else 3)
    raise Action('The guest is still working. Leave it running and check its console before trying again.')


def probe(vm, wait=0):
    deadline = time.monotonic()+wait
    while True:
        try:
            agent(vm, 'guest-ping')
            break
        except lv.libvirtError:
            if time.monotonic() >= deadline or not vm.isActive():
                return None
            time.sleep(2)
    try:
        # Use test to distinguish a missing utility from a disabled guest-exec command.
        if guest_run(vm, '/usr/bin/test', ['-x', '/usr/bin/nvidia-smi'], 10)[0]:
            return ''
        code, text = guest_run(vm, '/usr/bin/nvidia-smi', ['--query-gpu=pci.device_id,temperature.gpu,utilization.gpu','--format=csv,noheader'], 15)
        require('requires reset' not in text.lower(),
                'NVIDIA requires a GPU reset. Save work before a clean guest shutdown and start.')
        return text if code == 0 else 'driver unavailable'
    except lv.libvirtError:
        return None


def driver(vm, mode):
    manual = 'In the guest, open Additional Drivers and select the recommended NVIDIA driver.'
    require(mode != 'skip', manual)
    require(agent(vm,'guest-get-osinfo').get('id') == 'ubuntu', manual)
    require(not guest_run(vm, '/usr/bin/test', ['-x','/usr/bin/ubuntu-drivers'], 10)[0], manual)
    if mode == 'ask':
        require(sys.stdin.isatty(), 'Allow Ubuntu to install the missing driver inside the VM with --install-driver.')
        if input('Install Ubuntu’s recommended NVIDIA driver inside the VM now? This downloads packages. [y/N] ').strip().lower() not in ('y','yes'):
            raise Action(manual)
    print('Installing the driver inside the VM. Keep the VM running while Ubuntu downloads packages.', flush=True)
    code, _ = guest_run(vm, '/usr/bin/env', ['DEBIAN_FRONTEND=noninteractive','/usr/bin/ubuntu-drivers','install'], 900, False)
    require(code == 0, 'Open the guest’s Additional Drivers window to check package access and any Secure Boot approval.')
    raise Action('Ubuntu finished the driver install. Save your work, shut down the guest normally and run ./setup-gpu again to verify it.')


def verify(vm, gpu, wait=0, driver_mode='skip'):
    require(vm.isActive() and assigned(ET.fromstring(vm.XMLDesc(0)), gpu),
            'The guest needs a clean shutdown and start to pick up the GPU. Save your work first.')
    require(all((gpu.parent/name/'driver').resolve().name == 'vfio-pci' for name in pair(gpu)),
            'The VM lists the GPU but Linux has not handed both functions to VFIO. Keep the VM open for inspection.')
    output = probe(vm, wait)
    require(output is not None,
            'Both devices are attached. To verify the driver, enable QEMU Guest Agent in the guest or run nvidia-smi in its console.')
    if not output:
        driver(vm, driver_mode)
    require(read(gpu/'device')+'10de' in output,
            'Both devices are attached, but the guest driver did not report this GPU. Check Additional Drivers and any pending Secure Boot enrollment in the VM console.')
    print(f'{vm.name()} is using the selected NVIDIA GPU. The guest driver responded.')


def apply(conn, vm, gpu, displays, old, new, driver_mode):
    lock = Path(os.environ['XDG_RUNTIME_DIR'])/'vm-panel-start.lock'
    with lock.open('a') as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise Action('Another VM is starting. Let it finish before continuing.')
        guard(conn, vm)
        hardware(gpu, displays)
        unused(gpu)
        require(vm.state()[0] == lv.VIR_DOMAIN_SHUTOFF and not vm.hasManagedSaveImage(0)
                and vm.XMLDesc(lv.VIR_DOMAIN_XML_INACTIVE) == old,
                'The VM state or settings changed. Reopen setup so it can check the current configuration.')
        if old != new:
            STATE.mkdir(mode=0o700, parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(mode='w', dir=STATE, prefix='before-', suffix='.xml', delete=False) as backup:
                backup.write(old)
                backup.flush()
                os.fsync(backup.fileno())
            vm = conn.defineXMLFlags(new, lv.VIR_DOMAIN_DEFINE_VALIDATE)
        try:
            vm.create()
        except lv.libvirtError:
            if old != new and not vm.isActive():
                conn.defineXML(old)
            raise
    verify(vm, gpu, 90, driver_mode)


def main():
    parser = argparse.ArgumentParser(prog='./setup-gpu', description=__doc__)
    parser.add_argument('--vm', help='libvirt domain name')
    parser.add_argument('--gpu', help='full host PCI address')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--check', action='store_true', help='inspect hardware and configuration only')
    mode.add_argument('--yes', action='store_true', help='authorize attaching the pair and starting a stopped guest')
    parser.add_argument('--install-driver', action='store_true', help='allow Ubuntu to install a missing NVIDIA driver inside the guest')
    args = parser.parse_args()
    interactive = sys.stdin.isatty() and not (args.check or args.yes)
    driver_mode = 'install' if args.install_driver else ('ask' if interactive else 'skip')
    require(Path('/dev/kvm').exists(), 'Enable CPU virtualization (SVM or Intel VT-x) in firmware and boot a KVM-enabled Linux kernel.')
    require(Path('/sys/module/vfio_pci').exists() or subprocess.run(
        ['modprobe','--dry-run','vfio-pci'], capture_output=True).returncode == 0,
        'Install the VFIO PCI module for your running kernel.')
    try:
        conn = lv.openReadOnly(URI) if args.check else lv.open(URI)
    except lv.libvirtError:
        raise Action('Open the system QEMU/KVM connection in Virtual Machine Manager and authorize your desktop user.')
    domains = {d.name():d for d in conn.listAllDomains(lv.VIR_CONNECT_LIST_DOMAINS_PERSISTENT)}
    require(domains, 'Create a Kubuntu VM in Virtual Machine Manager using Q35, UEFI and Virtio video first.')
    vm = domains[choose(sorted(domains), 'VM', args.vm, interactive)]
    old = vm.XMLDesc(lv.VIR_DOMAIN_XML_INACTIVE)
    displays = sorted(d for d in PCI.iterdir() if read(d/'class').startswith('0x03'))
    cards = {d.name:d for d in displays if d.name.endswith('.0') and read(d/'vendor') == '0x10de'}
    require(cards, 'This workflow needs a dedicated NVIDIA graphics card visible to Linux.')
    existing = ET.fromstring(old).findall("devices/hostdev[@type='pci']")
    preferred = next((address(d) for d in existing if address(d) in cards), None)
    if not args.gpu and not preferred and len(cards) > 1:
        eligible = {}
        for name, card in cards.items():
            try:
                hardware(card, displays)
                eligible[name] = card
            except Action:
                continue
        require(eligible, 'No spare NVIDIA card has an isolated graphics and audio pair. Check the host display connections and IOMMU groups.')
        cards = eligible
    gpu = cards[choose(sorted(cards), 'GPU', args.gpu or preferred, interactive, gpu_label)]
    hardware(gpu, displays)
    guard(conn, vm)
    new = plan(old, gpu)
    if vm.isActive():
        require(new == old, f'Save your work and shut down {vm.name()} normally. Setup can attach the GPU once the VM is off.')
        if args.check:
            require(assigned(ET.fromstring(vm.XMLDesc(0)), gpu), 'Shut down and start the VM to activate the saved assignment.')
            print(f'{vm.name()} already has the graphics and audio devices. Run ./setup-gpu to verify the guest driver.')
        else:
            verify(vm, gpu, driver_mode=driver_mode)
        return
    require(not vm.hasManagedSaveImage(0), 'Resume the saved guest and shut it down normally first. Setup preserves saved sessions.')
    unused(gpu)
    if args.check:
        print(f'{vm.name()} meets the hardware checks. Run ./setup-gpu to start it with graphics and audio.')
        return
    question = f'Start {vm.name()} with {gpu_label(gpu.name)} and its audio device? The host gives up this card until shutdown.'
    if not args.yes:
        require(interactive, question+' Use --yes to authorize this action.')
        if input(question+' [y/N] ').strip().lower() not in ('y','yes'):
            raise Action('No VM changes made.')
    apply(conn, vm, gpu, displays, old, new, driver_mode)


if __name__ == '__main__':
    os.umask(0o077)
    lv.registerErrorHandler(lambda *_:None, None)
    try:
        main()
    except Action as exc:
        print(exc, file=sys.stderr)
        sys.exit(2)
    except (KeyboardInterrupt, EOFError):
        sys.exit('Setup interrupted. Run ./setup-gpu --check to see the current state.')
    except Exception:
        import traceback
        STATE.mkdir(mode=0o700, parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(mode='w', dir=STATE, prefix='setup-', suffix='.log', delete=False) as log:
            traceback.print_exc(file=log)
        sys.exit(f'Leave the VM in its current state. A private diagnostic was saved at {log.name}.')
