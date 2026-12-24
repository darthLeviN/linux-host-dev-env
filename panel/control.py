"""Domain discovery and control. Launches share one advisory lock with @LAUNCHER@."""
import base64
import fcntl
import json
import os
import re
from pathlib import Path
import subprocess as sp
import sys
import time
import xml.etree.ElementTree as ET
import libvirt as lv

URI = 'qemu:///system'
HOME = Path.home()
KUBUNTU = '@UUID@'
LAUNCHER = HOME / '.local/bin/@LAUNCHER@'
PROFILES = Path(__file__).with_name('profiles.json')
SLEEP_MARK = HOME/'.local/state/vm-panel'/('sleep-'+KUBUNTU)
GIB = 1024**3
STATES = ['Unknown','Running','Blocked','Paused','Stopping','Off','Crashed','Suspended']
lv.registerErrorHandler(lambda *_: None, None)

def passthrough(xml):
    devices = ET.fromstring(xml).find('devices')
    return (any(d.get('type') in ('pci','mdev') for d in devices.findall('hostdev'))
            or devices.find("interface[@type='hostdev']") is not None)

def start_guard(uid, pci, connection=None):
    # Keep this descriptor alive until libvirt has accepted the new domain.
    lock = open(Path(os.environ['XDG_RUNTIME_DIR'])/'vm-panel-start.lock','a')
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        lock.close()
        raise RuntimeError('Another VM is starting. Try again in a moment.')
    if pci:
        c = connection or lv.openReadOnly(URI)
        for other in c.listAllDomains(lv.VIR_CONNECT_LIST_DOMAINS_ACTIVE):
            if other.UUIDString()!=uid and passthrough(other.XMLDesc(0)):
                lock.close()
                raise RuntimeError(f'Passthrough in use by {other.name()}. Shut it down first.')
    return lock

def profiles():
    return json.loads(PROFILES.read_text()) if PROFILES.exists() else {}

def launch(*args):
    env=os.environ.copy()
    env.pop('QT_WAYLAND_SHELL_INTEGRATION',None)
    env.pop('QT_QPA_PLATFORM',None)
    sp.Popen(args, env=env,start_new_session=True, stdin=sp.DEVNULL,
             stdout=sp.DEVNULL, stderr=sp.DEVNULL)

def action(cmd, uid):
    if cmd == 'manage':
        launch('virt-manager','--connect',URI)
        return
    c = lv.open(URI)
    d = c.lookupByUUIDString(uid)
    if cmd == 'start':
        if d.isActive():
            raise RuntimeError('Already active.')
        if uid == KUBUNTU:
            os.execv(LAUNCHER,[str(LAUNCHER),'start'])
        with start_guard(uid,passthrough(d.XMLDesc(lv.VIR_DOMAIN_XML_INACTIVE)),c):
            d.create()
    elif cmd == 'sleep' and uid == KUBUNTU:
        if d.state()[0]!=lv.VIR_DOMAIN_RUNNING or not passthrough(d.XMLDesc(0)):
            raise RuntimeError('Sleep requires the running GPU guest.')
        with start_guard(uid,True,c):
            hibernate(d)
    elif cmd == 'wake' and d.state()[0]==lv.VIR_DOMAIN_PMSUSPENDED:
        d.pMWakeup(0)
    elif cmd == 'stop':
        if d.state()[0]!=lv.VIR_DOMAIN_RUNNING:
            raise RuntimeError('The VM is no longer running.')
        # No forced power-off. Give a connected guest agent priority over ACPI.
        try:
            d.shutdownFlags(lv.VIR_DOMAIN_SHUTDOWN_GUEST_AGENT)
        except lv.libvirtError:
            if d.isActive():
                d.shutdownFlags(lv.VIR_DOMAIN_SHUTDOWN_ACPI_POWER_BTN)
    elif cmd == 'resume':
        d.resume()
    elif cmd=='ssh':
        alias=profiles()[uid]['ssh']
        launch('konsole','-e','ssh','--',alias)
    elif cmd=='connect' and uid==KUBUNTU:
        if not d.isActive():
            raise RuntimeError('Start the VM first.')
        if sp.run(['pgrep','-u',str(os.getuid()),'-f',r'/moonlight stream .*'+re.escape('@GUEST_IP@')+r' Desktop$'],
                  stdout=sp.DEVNULL).returncode==0:
            raise RuntimeError('Moonlight is already streaming. Switch to its window with Alt+Tab.')
        launch(LAUNCHER,'launch')
    elif cmd in ('console','connect'):
        launch('virt-manager','--connect',URI,'--show-domain-console',uid)
    else:
        raise RuntimeError('Unknown action')

PROBE = r"""LC_ALL=C; export LC_ALL
export XDG_RUNTIME_DIR=/run/user/$(id -u)
export DBUS_SESSION_BUS_ADDRESS=unix:path=$XDG_RUNTIME_DIR/bus
awk '/^MemTotal:/{total=$2} /^MemAvailable:/{print "mem",total,$2}' /proc/meminfo
df -B1 --output=size,used / | awk 'NR==2{print "disk",$1,$2}'
awk '{print "up",int($1)}' /proc/uptime
systemctl --user is-active --quiet sunshine && echo sunshine
if test -c /dev/nvidia0; then
  timeout 2 nvidia-smi --query-gpu=name,utilization.gpu,memory.used,memory.total,temperature.gpu,power.draw,utilization.encoder --format=csv,noheader,nounits
fi
"""

def ssh_ready(alias):
    """Check the agent locally without sending a login attempt to the VM."""
    try:
        config=sp.check_output(['ssh','-G','--',alias],stderr=sp.DEVNULL,text=True,timeout=2)
        keys=sp.check_output(['ssh-add','-L'],stderr=sp.DEVNULL,text=True,timeout=2)
        loaded={line.split()[1] for line in keys.splitlines() if len(line.split())>=2}
        if 'identitiesonly yes' not in config.splitlines():
            return bool(loaded)
        for line in config.splitlines():
            if line.startswith('identityfile '):
                pub=Path(line.split(' ',1)[1]+'.pub').expanduser()
                if pub.is_file() and pub.read_text().split()[1] in loaded:
                    return True
    except (OSError,sp.SubprocessError,IndexError,ValueError):
        pass
    return False

def agent_exec(domain,path,args,seconds=3):
    import libvirt_qemu
    def call(command, **arguments):
        payload=json.dumps(dict(execute=command,arguments=arguments))
        return json.loads(libvirt_qemu.qemuAgentCommand(domain,payload,1,0))['return']
    proc=call('guest-exec',**{'path':path,'arg':args,'capture-output':True})
    deadline=time.monotonic()+seconds
    while time.monotonic()<deadline:
        time.sleep(.08)
        result=call('guest-exec-status',pid=proc['pid'])
        if result.get('exited'):
            return result.get('exitcode',1),base64.b64decode(result.get('out-data','')).decode(errors='replace')
    return 1,''

def agent_probe():
    domain=lv.open(URI).lookupByUUIDString(KUBUNTU)
    return agent_exec(domain,'/usr/sbin/runuser',
        ['-u','@GUEST_USER@','--','/bin/sh','-c',PROBE])[1]

CHECK_SLEEP=r'''set -eu
export LC_ALL=C
fail() { echo "$1"; exit 1; }
if test -d /sys/module/virtio_gpu; then
  grep -Eq ' virtgpu_restore([.[:space:]]|$)' /proc/kallsyms || fail "The guest needs Virtio GPU resume support (Linux 7.3 or a backport)."
fi
temp=$(timeout 5 nvidia-smi --query-gpu=temperature.gpu --format=csv,noheader,nounits) || fail "GPU unavailable. Sleep cancelled."
case "$temp" in
  *"requires reset"*) fail "RTX needs recovery. Save work and shut down cleanly before using Sleep.";;
  ''|*[!0-9]*) fail "Cannot verify GPU health.";;
esac
test "$(readlink -f /boot/vmlinuz)" = "/boot/vmlinuz-$(uname -r)" || fail "Boot kernel changed. Start the updated kernel before Sleep."
uuid=$(findmnt -no UUID -T /swapfile)
offset=$(filefrag -v /swapfile | awk '$1=="0:" {split($4,a,".");print a[1];exit}')
test "$(swapon --noheadings --show=NAME)" = /swapfile &&
grep -Fxq "RESUME=UUID=$uuid" /etc/vm-panel-resume.conf &&
grep -Fxq "resume_offset=$offset" /etc/vm-panel-resume.conf || fail "Check guest resume settings before Sleep."
test "$(cat /sys/power/resume_offset)" = "$offset" || fail "Guest resume offset does not match the swap file."
test "$(awk '/^SwapFree:/{print $2}' /proc/meminfo)" -gt $(( $(cat /sys/power/image_size)/1024 + 524288 )) || fail "Free more guest swap before Sleep."
test "$(df -B1 --output=avail /var | tail -1)" -gt $(( $(nvidia-smi --query-gpu=memory.total --format=csv,noheader,nounits)*1100000 )) || fail "Insufficient guest disk space for GPU memory."
systemctl is-enabled --quiet nvidia-hibernate.service
systemctl is-enabled --quiet nvidia-resume.service
busctl call org.freedesktop.login1 /org/freedesktop/login1 org.freedesktop.login1.Manager CanHibernate | grep -q '"yes"' || fail "Guest hibernation unavailable."
'''

def hibernate(domain):
    code,msg=agent_exec(domain,'/bin/sh',['-c',CHECK_SLEEP],10)
    if code:
        raise RuntimeError(msg.strip() or 'Guest sleep checks failed.')
    SLEEP_MARK.parent.mkdir(parents=True,exist_ok=True)
    SLEEP_MARK.write_text(str(domain.ID()))
    try:
        code,_=agent_exec(domain,'/usr/bin/systemctl',['--no-block','hibernate'],5)
        if code:
            raise RuntimeError('Guest refused hibernation.')
        deadline=time.monotonic()+150
        while domain.isActive() and time.monotonic()<deadline:
            time.sleep(1)
        if domain.isActive():
            raise RuntimeError('Sleep unconfirmed. Check the guest before retrying.')
    except Exception:
        SLEEP_MARK.unlink(missing_ok=True)
        raise

def enrich(row, alias):
    text=''
    if row['uid']==KUBUNTU:
        try:
            text=agent_probe()
        except (ImportError,lv.libvirtError,ValueError,KeyError):
            pass
    if text:
        row['source']='guest agent'
    elif not ssh_ready(alias):
        row['reason']='Unlock your SSH key for guest readings.'
        return
    else:
        try:
            text=sp.check_output(['ssh','-T','-oBatchMode=yes','-oConnectTimeout=2',
                '-oStrictHostKeyChecking=yes','-oClearAllForwardings=yes','--',alias,PROBE],
                timeout=3,stderr=sp.DEVNULL,text=True)
            row['source']='SSH'
        except (OSError,sp.SubprocessError):
            row['reason']='Guest agent and SSH unavailable.'
            return
    row['online']=True
    for line in text.splitlines():
        try:
            if line.startswith('mem '):
                total,free=map(int,line.split()[1:])
                row.update(ram=(total-free)/1048576,ramTotal=total/1048576)
            elif line.startswith('disk '):
                total,used=map(int,line.split()[1:])
                row.update(storage=used/GIB,capacity=total/GIB,filesystem=True)
            elif line.startswith('up '):
                row['uptime']=int(line.split()[1])
            elif line=='sunshine':
                row['sunshine']=True
            elif line.count(',')==6:
                gpu,usage,used,total,temp,watts,encoder=map(str.strip,line.split(','))
                row.update(gpu=gpu.replace('NVIDIA GeForce ','').replace(' Laptop GPU',''),
                           load=float(usage),vram=float(used)/1024,vramTotal=float(total)/1024)
                for key,value in [('temp',temp),('watts',watts),('encoder',encoder)]:
                    if value.replace('.','',1).isdigit():
                        row[key]=float(value)
        except ValueError:
            continue
    if 'GPU requires reset' in text:
        row['reason']='NVIDIA reports a GPU reset is required.'
    elif 'load' not in row:
        row['reason']='No NVIDIA readings from the guest.'

def snapshot(selected, expanded):
    c=lv.openReadOnly(URI)
    conf=profiles()
    items=[]
    flags=sum(getattr(lv,'VIR_DOMAIN_STATS_'+s) for s in
              ('STATE','VCPU','BALLOON','INTERFACE','BLOCK'))
    for domain,stat in c.getAllDomainStats(flags,lv.VIR_CONNECT_GET_ALL_DOMAINS_STATS_NOWAIT):
        uid=domain.UUIDString()
        xml=domain.XMLDesc(0)
        doc=ET.fromstring(xml)
        active=domain.isActive()==1
        pci=passthrough(xml) or (not active and uid==KUBUNTU)
        profile=conf.get(uid,{})
        state=stat.get('state.state',0)
        cores=stat.get('vcpu.current') or int(doc.findtext('vcpu','1'))
        ram=int(doc.findtext('memory'))/1048576
        row=dict(uid=uid,name=profile.get('label',domain.name()),domain=domain.name(),
                 active=active,pci=pci,state=STATES[state] if state<len(STATES) else 'Unknown',
                 kubuntu=uid==KUBUNTU,ssh=bool(profile.get('ssh')),cores=cores,allocated=ram,
                 ramTotal=ram,online=False,sunshine=False,filesystem=False,ts=time.monotonic())
        if uid==KUBUNTU and SLEEP_MARK.exists():
            if not active and state==lv.VIR_DOMAIN_SHUTOFF:
                row['state']='Sleeping'
            elif active and SLEEP_MARK.read_text()!=str(domain.ID()):
                SLEEP_MARK.unlink(missing_ok=True)
        if active:
            if 'vcpu.0.time' in stat:
                row['cpuTime']=sum(stat.get(f'vcpu.{n}.time',0) for n in range(cores))/1e9
            if stat.get('balloon.last-update',0)>time.time()-30 and 'balloon.usable' in stat:
                row['ram']=max(0,stat.get('balloon.available',ram*1048576)-stat['balloon.usable'])/1048576
            for key,group,field in [('rx','net','rx.bytes'),('tx','net','tx.bytes'),
                                    ('rd','block','rd.bytes'),('wr','block','wr.bytes'),
                                    ('capacity','block','capacity'),('storage','block','allocation')]:
                metrics=[stat[f'{group}.{i}.{field}'] for i in range(stat.get(group+'.count',0))
                         if f'{group}.{i}.{field}' in stat]
                if metrics:
                    row[key]=sum(metrics)/(GIB if key in ('capacity','storage') else 1)
        items.append(row)
    items.sort(key=lambda r:(not r['kubuntu'],r['name'].casefold()))
    chosen=next((r for r in items if r['uid']==selected),items[0] if items else None)
    if chosen and expanded and chosen['state']=='Running' and chosen['ssh']:
        enrich(chosen,conf[chosen['uid']]['ssh'])
    return items

if __name__=='__main__':
    try:
        if sys.argv[1]=='ssh-ready':
            sys.exit(0 if ssh_ready(sys.argv[2]) else 1)
        elif sys.argv[1]=='stats':
            print(json.dumps(snapshot(sys.argv[2],sys.argv[3]=='1')))
        else:
            action(sys.argv[1],sys.argv[2])
    except Exception as e:
        sys.exit(str(e))
