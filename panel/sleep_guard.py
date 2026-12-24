"""Keep automatic idle policy separate from deliberate host suspend."""
import os
import time

import dbus
from dbus.mainloop.glib import DBusGMainLoop
from gi.repository import GLib
import libvirt as lv
from control import KUBUNTU, URI, passthrough, agent_exec


class Coordinator:
    def __init__(self, manager, connection, budget):
        self.manager = manager
        self.conn = connection
        self.budget = budget
        self.idle = self.delay = None
        self.preparing = False

    def guest(self):
        try:
            return self.conn.lookupByUUIDString(KUBUNTU)
        except lv.libvirtError as err:
            if err.get_error_code() == lv.VIR_ERR_NO_DOMAIN:
                return None
            raise

    def inhibit(self, what, why, mode):
        return self.manager.Inhibit(what, 'VM Panel', why, mode, timeout=4).take()

    def release(self, name):
        fd = getattr(self, name)
        if fd is not None:
            os.close(fd)
            setattr(self, name, None)

    def tick(self):
        if self.preparing:
            return True
        vm = self.guest()
        running = vm is not None and vm.state()[0] == lv.VIR_DOMAIN_RUNNING
        if running and self.idle is None:
            self.idle = self.inhibit('idle', 'Virtual machine running', 'block')
        if not running:
            self.release('idle')
        if running and self.delay is None:
            self.delay = self.inhibit('sleep', 'Prepare guest graphics for sleep', 'delay')
        if not running:
            self.release('delay')
        return True

    def prepare(self, sleeping):
        if not sleeping:
            # Host resume only refreshes inhibitors. Wake is a manual panel action.
            self.preparing = False
            self.tick()
            return
        if self.preparing:
            return
        self.preparing = True
        deadline = time.monotonic()+self.budget
        try:
            vm = self.guest()
            if vm is None or vm.state()[0] != lv.VIR_DOMAIN_RUNNING or not passthrough(vm.XMLDesc(0)):
                return
            code,temp = agent_exec(vm,'/usr/bin/timeout',
                ['4','nvidia-smi','--query-gpu=temperature.gpu','--format=csv,noheader,nounits'],5)
            if code or not temp.strip().isdigit():
                print('GPU health check failed; skipping unsafe guest suspend', flush=True)
                return
            # Avoid guest-suspend-ram's raw sysfs fallback on systemd failure.
            code,_ = agent_exec(vm,'/usr/bin/systemctl',['--no-block','suspend'],4)
            if code:
                print('Guest suspend request unconfirmed', flush=True)
            while time.monotonic() < deadline:
                if vm.state()[0] == lv.VIR_DOMAIN_PMSUSPENDED:
                    print('Guest entered suspend-to-RAM', flush=True)
                    return
                time.sleep(.15)
            print('Guest sleep unconfirmed before host deadline', flush=True)
        finally:
            self.release('delay')


def main():
    DBusGMainLoop(set_as_default=True)
    bus = dbus.SystemBus()
    login = bus.get_object('org.freedesktop.login1','/org/freedesktop/login1')
    name = 'org.freedesktop.login1.Manager'
    manager = dbus.Interface(login, name)
    props = dbus.Interface(login, 'org.freedesktop.DBus.Properties')
    budget = min(25, max(0, int(props.Get(name,'InhibitDelayMaxUSec'))/1e6 - 1))
    guard = Coordinator(manager, lv.open(URI), budget)
    loop = GLib.MainLoop()

    def tick():
        try:
            return guard.tick()
        except (lv.libvirtError, dbus.DBusException, OSError) as exc:
            print('Reconnecting sleep service:', exc, flush=True)
            loop.quit()
            return False

    def signal(sleeping):
        try:
            guard.prepare(bool(sleeping))
        except (lv.libvirtError, dbus.DBusException, OSError) as exc:
            print('Guest power transition:', exc, flush=True)

    manager.connect_to_signal('PrepareForSleep', signal)
    guard.tick()
    GLib.timeout_add_seconds(2, tick)
    loop.run()


if __name__ == '__main__':
    main()
