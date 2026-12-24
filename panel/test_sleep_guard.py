"""Host resume must never wake a guest, including after service restarts."""
import unittest
from unittest.mock import Mock, patch

import control
import sleep_guard as guard


class ManualWake(unittest.TestCase):
    def test_resume_and_restart_leave_guest_suspended(self):
        manager, conn = Mock(), Mock()
        vm = conn.lookupByUUIDString.return_value
        vm.state.return_value = (guard.lv.VIR_DOMAIN_RUNNING, 0)
        vm.XMLDesc.return_value = '<domain><devices><hostdev type="pci"/></devices></domain>'

        def request(domain, path, args, timeout):
            if path == '/usr/bin/timeout':
                return 0, '45'
            self.assertEqual(args, ['--no-block', 'suspend'])
            domain.state.return_value = (guard.lv.VIR_DOMAIN_PMSUSPENDED, 0)
            return 0, ''

        with patch.object(guard, 'agent_exec', side_effect=request), patch.object(guard.os, 'close'):
            service = guard.Coordinator(manager, conn, 5)
            service.tick()
            service.prepare(True)
            service.prepare(False)
            self.assertIsNone(service.idle)
            self.assertIsNone(service.delay)
            restarted = guard.Coordinator(manager, conn, 5)
            restarted.tick()
            restarted.prepare(False)
            vm.pMWakeup.assert_not_called()
            with patch.object(control.lv, 'open', return_value=conn):
                control.action('wake', guard.KUBUNTU)
            vm.pMWakeup.assert_called_once_with(0)


if __name__ == '__main__':
    unittest.main()
