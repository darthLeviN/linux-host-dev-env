"""Host accounting. Read physical devices once, excluding tap/bridge traffic."""
from pathlib import Path
import re
import time
import psutil as ps

GIB = 1024**3


def counters(path):
    return {k: int(v) for k, v in (line.split() for line in path.read_text().splitlines())}


def vm_usage():
    for scope in Path('/sys/fs/cgroup/machine.slice').glob('machine-qemu*scope'):
        try:
            name = re.sub(r'\\x([\da-f]{2})', lambda m: chr(int(m[1], 16)), scope.stem)
            mem = counters(scope/'memory.stat')
            yield name.split('-', 3)[-1], counters(scope/'cpu.stat')['usage_usec']/1e6, (
                mem['anon'] + mem.get('shmem', 0) + mem.get('kernel', 0))/GIB
        except (OSError, KeyError, ValueError):
            continue  # A machine can exit during collection.


class Monitor:
    def __init__(self):
        self.previous = {}
        self.last = time.monotonic()
        self.cores = ps.cpu_count(logical=False)
        ps.cpu_percent(percpu=True)

    def sample(self):
        now = time.monotonic()
        elapsed = max(.001, now-self.last)
        current = {}

        def rate(key, value):
            current[key] = value
            return max(0, value-self.previous.get(key, value))/elapsed

        threads = ps.cpu_percent(percpu=True)
        n = len(threads)
        cpu = sum(threads)/n
        mem, swap = ps.virtual_memory(), ps.swap_memory()
        guests = [dict(name=name, cpu=100*rate('vm:'+name, ticks)/n, ram=ram)
                  for name, ticks, ram in vm_usage()]
        out = dict(threads=threads, cores=self.cores, cpu=cpu, guests=guests,
                   guestCPU=sum(g['cpu'] for g in guests), guestRAM=sum(g['ram'] for g in guests),
                   ram=(mem.total-mem.available)/GIB, total=mem.total/GIB,
                   swap=swap.used/GIB, swapTotal=swap.total/GIB,
                   uptime=int(time.time()-ps.boot_time()), disks=[], nets=[])
        temps = ps.sensors_temperatures()
        for key, sensor in [('temp','k10temp'), ('gpuTemp','amdgpu')]:
            if temps.get(sensor):
                out[key] = temps[sensor][0].current
        for path in Path('/sys/class/drm').glob('card[0-9]*/device/gpu_busy_percent'):
            try:
                if (path.parent/'vendor').read_text().strip() != '0x1002':
                    continue
                out['gpu'] = int(path.read_text())
                for key, field in [('vram','vram_used'), ('vramTotal','vram_total'), ('gtt','gtt_used')]:
                    out[key] = int((path.parent/('mem_info_'+field)).read_text())/GIB
            except (OSError, ValueError):
                continue
        io = ps.disk_io_counters(perdisk=True)
        for part in ps.disk_partitions():
            if part.mountpoint != '/' and not part.mountpoint.startswith(('/run/media/', '/media/', '/mnt/')):
                continue
            try:
                usage = ps.disk_usage(part.mountpoint)
            except OSError:
                continue
            device = Path(part.device).resolve().name
            disk = dict(name=Path(part.mountpoint).name or 'System /', used=usage.used/GIB,
                        total=usage.total/GIB, free=usage.free/GIB)
            if device in io:
                disk.update(read=rate(device+'r', io[device].read_bytes),
                            write=rate(device+'w', io[device].write_bytes))
            out['disks'].append(disk)
        net = ps.net_io_counters(pernic=True)
        for name, info in ps.net_if_stats().items():
            if info.isup and name in net and (Path('/sys/class/net')/name/'device').exists():
                out['nets'].append(dict(name=name, rx=rate(name+'rx', net[name].bytes_recv),
                                        tx=rate(name+'tx', net[name].bytes_sent)))
        battery = ps.sensors_battery()
        if battery:
            out.update(battery=battery.percent, plugged=battery.power_plugged)
        self.previous, self.last = current, now
        return out
