"""No hardware access, guest commands or real libvirt writes."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch
import xml.etree.ElementTree as ET

import gpu_setup as g

XML = """<domain type="kvm"><name>example</name>
<os firmware="efi"><type arch="x86_64" machine="q35">hvm</type></os>
<devices><disk type="file"/><graphics type="spice"/><video><model type="virtio"/></video></devices>
</domain>"""


class Setup(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.gpu = self.root/'0000:ab:00.0'
        self.audio = self.root/'0000:ab:00.1'
        self.host = self.root/'host'
        self.cards = [self.host,self.gpu]
        group = self.root/'group'
        (group/'devices').mkdir(parents=True)
        for d in (self.gpu,self.audio):
            d.mkdir()
            (d/'iommu_group').symlink_to(group)
            (group/'devices'/d.name).symlink_to(d)
        (self.gpu/'boot_vga').write_text('0')
        (self.audio/'class').write_text('0x040300')
        (self.audio/'vendor').write_text('0x10de')
        for d in self.cards:
            status = d/'drm/card0/card0-DP-1/status'
            status.parent.mkdir(parents=True)
            status.write_text('connected' if d==self.host else 'disconnected')
        self.new = g.plan(XML,self.gpu)

    def test_preserves_vm_and_repeated_run(self):
        doc = ET.fromstring(self.new)
        self.assertTrue(g.assigned(doc,self.gpu))
        self.assertIsNotNone(doc.find('devices/disk'))
        self.assertEqual(g.plan(self.new,self.gpu),self.new)

    def test_refuses_shared_group(self):
        g.hardware(self.gpu,self.cards)
        (self.root/'group/devices/other').touch()
        with self.assertRaises(g.Action):
            g.hardware(self.gpu,self.cards)

    def test_host_display_is_protected(self):
        for path, value in [('boot_vga','1'), ('drm/card0/card0-DP-1/status','connected')]:
            f = self.gpu/path
            previous = f.read_text()
            f.write_text(value)
            with self.assertRaises(g.Action):
                g.hardware(self.gpu,self.cards)
            f.write_text(previous)
        with self.assertRaises(g.Action):
            g.hardware(self.gpu,[self.gpu])

    def test_incompatible_guest_and_existing_assignment(self):
        for xml in [XML.replace('q35','pc'), XML.replace('virtio','none'), self.new.replace('managed="yes"','managed="no"')]:
            with self.assertRaises(g.Action):
                g.plan(xml,self.gpu)

    def test_start_rollback_and_backup(self):
        conn, vm = Mock(), Mock()
        conn.listAllDomains.return_value = []
        vm.state.return_value = [g.lv.VIR_DOMAIN_SHUTOFF,0]
        vm.hasManagedSaveImage.return_value = False
        vm.XMLDesc.return_value = XML
        vm.isActive.return_value = False
        conn.defineXMLFlags.return_value = vm
        vm.create.side_effect = g.lv.libvirtError('simulated')
        with patch.dict(g.os.environ, XDG_RUNTIME_DIR=str(self.root)), patch.object(g,'STATE',self.root), \
                patch.object(g,'unused'), self.assertRaises(g.lv.libvirtError):
            g.apply(conn,vm,self.gpu,self.cards,XML,self.new,'skip')
        conn.defineXML.assert_called_once_with(XML)
        self.assertEqual(next(self.root.glob('before-*.xml')).read_text(),XML)

    def test_another_vm_has_passthrough(self):
        vm, other, conn = Mock(), Mock(), Mock()
        other.XMLDesc.return_value = self.new
        conn.listAllDomains.return_value = [other]
        with self.assertRaises(g.Action):
            g.guard(conn,vm)

    def test_no_unapproved_driver_install(self):
        with patch.object(g,'guest_run') as command, self.assertRaises(g.Action):
            g.driver(Mock(),'skip')
        command.assert_not_called()

    def test_ambiguous_selection_never_guesses(self):
        with self.assertRaises(g.Action):
            g.choose(['first','second'],'VM')
        self.assertEqual(g.choose(['first','second'],'VM','second'),'second')


if __name__ == '__main__':
    unittest.main()
