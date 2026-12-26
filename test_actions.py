"""Pruebas con un HOME temporal y respuestas de diálogo simuladas."""
import tempfile
import os
from pathlib import Path
from unittest.mock import MagicMock
import urllib.parse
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


    def _trash_case(self, name):
        base = root / name / "Trash"
        files = base / "files"
        info = base / "info"
        files.mkdir(parents=True, exist_ok=True)
        info.mkdir(parents=True, exist_ok=True)
        return files, info

    def _trash_info(self, info, name, original):
        (info / (name + ".trashinfo")).write_text(
            "[Trash Info]\nPath=" + urllib.parse.quote(str(original)) + "\nDeletionDate=2026-01-01T00:00:00\n")

    def test_restore_moves_item_and_removes_info(self):
        ui.Gtk = MagicMock()
        files, info = self._trash_case("restore")
        item = files / "archivo con espacios.txt"
        item.write_text("contenido")
        original = root / "restored" / "archivo con espacios.txt"
        self._trash_info(info, item.name, original)
        self.assertTrue(ui.perform("restore", str(item)))
        self.assertEqual(original.read_text(), "contenido")
        self.assertFalse(item.exists())
        self.assertFalse((info / (item.name + ".trashinfo")).exists())

    def test_delete_permanently_confirms_and_removes_item(self):
        ui.Gtk = MagicMock()
        dialog = ui.Gtk.MessageDialog.return_value
        files, info = self._trash_case("delete")
        item = files / "borrar.txt"
        item.write_text("x")
        self._trash_info(info, item.name, root / "orig" / "borrar.txt")
        dialog.run.return_value = ui.Gtk.ResponseType.CANCEL
        self.assertFalse(ui.perform("delete", str(item)))
        self.assertTrue(item.exists())
        dialog.run.return_value = ui.Gtk.ResponseType.OK
        self.assertTrue(ui.perform("delete", str(item)))
        self.assertFalse(item.exists())
        self.assertFalse((info / (item.name + ".trashinfo")).exists())

    def test_empty_trash_and_restore_all(self):
        ui.Gtk = MagicMock()
        dialog = ui.Gtk.MessageDialog.return_value
        files, info = self._trash_case("empty")
        for index in range(2):
            item = files / ("f%d.txt" % index)
            item.write_text(str(index))
            self._trash_info(info, item.name, root / "back" / "empty" / item.name)
        dialog.run.return_value = ui.Gtk.ResponseType.CANCEL
        self.assertFalse(ui.perform("empty-trash", str(files)))
        self.assertEqual(len(list(files.iterdir())), 2)
        dialog.run.return_value = ui.Gtk.ResponseType.OK
        self.assertTrue(ui.perform("empty-trash", str(files)))
        self.assertEqual(list(files.iterdir()), [])
        self.assertEqual(list(info.iterdir()), [])

        files2, info2 = self._trash_case("restoreall")
        for index in range(2):
            item = files2 / ("g%d.txt" % index)
            item.write_text(str(index))
            self._trash_info(info2, item.name, root / "back2" / item.name)
        dialog.run.return_value = ui.Gtk.ResponseType.OK
        self.assertTrue(ui.perform("restore-all", str(files2)))
        self.assertEqual(list(files2.iterdir()), [])
        for index in range(2):
            self.assertEqual((root / "back2" / ("g%d.txt" % index)).read_text(), str(index))


    def test_network_config_env_and_mounted_shortcuts(self):
        old_cfg, old_hosts, old_runtime = os.environ.get("XDG_CONFIG_HOME"), os.environ.get("VEIN_NET_HOSTS"), os.environ.get("XDG_RUNTIME_DIR")
        old_discover, old_uris = os.environ.get("VEIN_NET_DISCOVER"), os.environ.get("VEIN_NET_URIS")
        try:
            cfg = root / "netcfg" / "vein-files"
            cfg.mkdir(parents=True, exist_ok=True)
            (cfg / "network.conf").write_text("host=DESK\nuri=sftp://claw@server/|Server\ndiscover=no\n")
            os.environ["XDG_CONFIG_HOME"] = str(root / "netcfg")
            os.environ["VEIN_NET_HOSTS"] = "NAS"
            os.environ.pop("VEIN_NET_URIS", None); os.environ.pop("VEIN_NET_DISCOVER", None)
            hosts, uris, discover = ui._net_sources()
            self.assertEqual(hosts, ["NAS", "DESK"])
            self.assertEqual(uris, [("sftp://claw@server/", "Server")])
            self.assertFalse(discover)
            self.assertEqual(ui._uri_label("smb://DESK/datos"), "DESK/datos (SMB)")

            runtime = root / "runtime"
            gvfs = runtime / "gvfs"
            gvfs.mkdir(parents=True, exist_ok=True)
            (gvfs / "smb-share:server=desk,share=datos").mkdir()
            os.environ["XDG_RUNTIME_DIR"] = str(runtime)
            self.assertEqual(ui._network_mounts(), ["smb-share:server=desk,share=datos"])
            self.assertEqual(ui.net_entries(), [])
        finally:
            for key, value in (("XDG_CONFIG_HOME", old_cfg), ("VEIN_NET_HOSTS", old_hosts),
                               ("VEIN_NET_URIS", old_uris), ("VEIN_NET_DISCOVER", old_discover),
                               ("XDG_RUNTIME_DIR", old_runtime)):
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value



if __name__ == "__main__":
    main()
