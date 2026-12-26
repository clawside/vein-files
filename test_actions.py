"""Pruebas con un HOME temporal y respuestas de diálogo simuladas."""
import tempfile
import os
from pathlib import Path
from unittest.mock import MagicMock
from unittest import TestCase, main

sandbox = tempfile.TemporaryDirectory()
root = Path(sandbox.name)
os.environ.update(HOME=str(root), XDG_DATA_HOME=str(root/"data"))
import vein_actions as ui


class Actions(TestCase):
    def test_rename(self):
        src = root/"café '13.txt"
        src.write_text("uno")
        dst = root/"otro.txt"
        dst.write_text("dos")
        for bad in ["", ".", "..", "../fuera", "a/b"]:
            with self.assertRaises(ValueError):
                ui.rename(str(src), bad)
        with self.assertRaises(FileExistsError):
            ui.rename(str(src), dst.name)
        self.assertEqual(dst.read_text(), "dos")
        ui.rename(str(src), "nuevo nombre.txt")
        self.assertEqual((root/"nuevo nombre.txt").read_text(), "uno")

    def test_trash(self):
        self.assertEqual(ui.GLib.get_user_data_dir(), str(root/"data"))
        src = root/"muestra.txt"
        src.write_text("prueba")
        ui.Gtk = MagicMock()
        dialog = ui.Gtk.MessageDialog.return_value
        dialog.run.return_value = ui.Gtk.ResponseType.CANCEL
        self.assertFalse(ui.perform("trash", str(src)))
        self.assertTrue(src.exists())
        dialog.run.return_value = ui.Gtk.ResponseType.OK
        self.assertTrue(ui.perform("trash", str(src)))
        self.assertFalse(src.exists())
        self.assertEqual((root/"data/Trash/files/muestra.txt").read_text(), "prueba")

    def test_usb_targets_accepts_ntfs_fat_fat32_and_exfat(self):
        tree = {
            "blockdevices": [
                {"name": "sda", "path": "/dev/sda", "type": "disk", "rm": True, "tran": "usb",
                 "hotplug": True, "fstype": None, "mountpoints": [], "children": [
                    {"name": "sda1", "path": "/dev/sda1", "fstype": "ntfs", "mountpoints": [], "label": "NTFS USB"},
                    {"name": "sda2", "path": "/dev/sda2", "fstype": "vfat", "mountpoints": [None], "label": "FAT32"},
                    {"name": "sda3", "path": "/dev/sda3", "fstype": "vfat", "mountpoints": ["/run/media/x/OLD"], "label": "mounted"},
                    {"name": "sda4", "path": "/dev/sda4", "fstype": "exfat", "mountpoints": [], "label": "exFAT"},
                 ]},
                {"name": "sdb", "path": "/dev/sdb", "type": "disk", "rm": False, "tran": "usb",
                 "hotplug": False, "fstype": "vfat", "mountpoints": [], "children": None},
                {"name": "nvme0n1", "path": "/dev/nvme0n1", "type": "disk", "rm": False, "tran": "nvme",
                 "children": [{"name": "nvme0n1p1", "path": "/dev/nvme0n1p1", "fstype": "vfat",
                                "mountpoints": ["/boot/efi"]}]},
            ]
        }
        self.assertEqual(ui.usb_targets(__import__("json").dumps(tree)), [
            ("/dev/sda1", "ntfs", "NTFS USB"),
            ("/dev/sda2", "vfat", "FAT32"),
            ("/dev/sda4", "exfat", "exFAT"),
            ("/dev/sdb", "vfat", ""),
        ])
        self.assertEqual(ui.usb_targets("not json"), [])

    def test_usb_mount_calls_udisks_and_reports_paths(self):
        old_targets, old_run = ui.removable_targets, ui.subprocess.run
        ui.removable_targets = lambda: [("/dev/sda1", "ntfs", "USB")]
        class Done:
            returncode = 0
            stdout = "Mounted /dev/sda1 at /run/media/user/USB\n"
            stderr = ""
        calls = []
        def fake(cmd, **kw):
            calls.append(cmd)
            return Done()
        ui.subprocess.run = fake
        try:
            res = ui.usb_mount()
        finally:
            ui.removable_targets, ui.subprocess.run = old_targets, old_run
        self.assertEqual(res["mounted"], ["/run/media/user/USB"])
        self.assertEqual(res["errors"], [])
        self.assertEqual(calls, [["udisksctl", "mount", "-b", "/dev/sda1", "--no-user-interaction"]])



if __name__ == "__main__":
    main()
