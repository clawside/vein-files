"""Pruebas con un HOME temporal y respuestas de diálogo simuladas."""
import errno
import io
import json
import stat
import tempfile
import os
import shutil
import tarfile
import zipfile
from pathlib import Path
from unittest.mock import MagicMock, patch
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
        # The home Trash is the only authorized Trash root under this test HOME.
        base = root / "data" / "Trash"
        if base.exists():
            shutil.rmtree(base)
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


    def _make_item(self, info, name, payload=b"data"):
        files = info.parent.parent / "files"
        item = files / name
        item.write_bytes(payload)
        return item

    def _write_info(self, info, name, original, raw=None):
        value = raw if raw is not None else urllib.parse.quote(str(original))
        (info / (name + ".trashinfo")).write_text(
            "[Trash Info]\nPath=" + value + "\nDeletionDate=2026-01-01T00:00:00\n",
            encoding="utf-8")

    def test_restore_relative_home_path(self):
        ui.Gtk = MagicMock()
        files, info = self._trash_case("relative")
        item = files / "relativo.txt"
        item.write_text("relativo", encoding="utf-8")
        dest = root / "relative-restored" / "relativo.txt"
        self._write_info(info, item.name, os.path.relpath(dest, "/"))
        with patch.object(ui, "notify"):
            self.assertTrue(ui.perform("restore", str(item)))
        self.assertEqual(dest.read_text(encoding="utf-8"), "relativo")
        self.assertFalse(item.exists())
        self.assertFalse((info / (item.name + ".trashinfo")).exists())

    def test_restore_rejects_overwrite_and_symlink_target(self):
        ui.Gtk = MagicMock()
        files, info = self._trash_case("noreplace")
        item = files / "victima.txt"
        item.write_text("desde papelera", encoding="utf-8")
        dest = root / "noreplace-out" / "victima.txt"
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text("existente", encoding="utf-8")
        self._write_info(info, item.name, dest)
        with self.assertRaises(ValueError):
            ui._restore_one(str(item))
        self.assertEqual(dest.read_text(encoding="utf-8"), "existente")
        self.assertTrue(item.exists())
        self.assertTrue((info / (item.name + ".trashinfo")).exists())
        # Broken symlink at the destination is also a destination that must not
        # be overwritten or followed.
        dest.unlink()
        dest.symlink_to(root / "target-no-tocado")
        with self.assertRaises(ValueError):
            ui._restore_one(str(item))
        self.assertTrue(dest.is_symlink())
        self.assertTrue(item.exists())

    def test_restore_cross_device_copy_is_no_replace(self):
        files, info = self._trash_case("crossdev")
        item = files / "carpeta"
        item.mkdir()
        (item / "a.txt").write_text("copia", encoding="utf-8")
        dest = root / "crossdev-out" / "carpeta"
        self._write_info(info, item.name, dest)
        real = ui._renameat2
        calls = []

        def fake(src, dst, src_fd=-100, dst_fd=-100):
            calls.append((src, dst))
            if len(calls) == 1:
                raise OSError(errno.EXDEV, "cross-device")
            return real(src, dst, src_fd, dst_fd)

        with patch.object(ui, "_renameat2", side_effect=fake), patch.object(ui, "notify"):
            self.assertTrue(ui.perform("restore", str(item)))
        self.assertEqual((dest / "a.txt").read_text(encoding="utf-8"), "copia")
        self.assertFalse(item.exists())
        self.assertGreaterEqual(len(calls), 2)

    def test_restore_rejects_unauthorized_and_dangling_paths(self):
        ui.Gtk = MagicMock()
        # A path that looks like Trash but is outside the authorized home root.
        rogue_files = root / "rogue" / "Trash" / "files"
        rogue_info = root / "rogue" / "Trash" / "info"
        rogue_files.mkdir(parents=True)
        rogue_info.mkdir()
        item = rogue_files / "x.txt"
        item.write_text("x", encoding="utf-8")
        self._write_info(rogue_info, item.name, root / "rogue-out" / "x.txt")
        with self.assertRaises(ValueError):
            ui._restore_one(str(item))
        # Traversal and malformed encodings in a real home Trash entry.
        files, info = self._trash_case("badpaths")
        item = files / "malo.txt"
        item.write_text("x", encoding="utf-8")
        for bad in ["../fuera.txt", "/tmp/../etc/passwd", "%ZZ", "%00malo", ""]:
            self._write_info(info, item.name, item, raw=bad)
            with self.assertRaises(ValueError):
                ui._restore_one(str(item))
        # Symlinked Trash metadata is never followed.
        target = root / "info-target"
        target.write_text("[Trash Info]\nPath=/tmp/legit\n", encoding="utf-8")
        (info / (item.name + ".trashinfo")).unlink()
        (info / (item.name + ".trashinfo")).symlink_to(target)
        with self.assertRaises(ValueError):
            ui._restore_one(str(item))
        self.assertTrue(item.exists())

    def test_external_trash_mount_and_relative_path(self):
        uid = os.geteuid()
        usb = root / "usb"
        ext = usb / (".Trash-%d" % uid)
        files = ext / "files"
        info = ext / "info"
        files.mkdir(parents=True)
        info.mkdir()
        item = files / "externo.txt"
        item.write_text("usb", encoding="utf-8")
        dest = usb / "docs" / "externo.txt"
        self._write_info(info, item.name, "docs/externo.txt")
        with patch.object(ui, "_is_mount", side_effect=lambda p: os.path.normpath(p) == os.path.normpath(str(usb))), \
             patch.object(ui, "notify"):
            self.assertTrue(ui.perform("restore", str(item)))
            self.assertEqual(dest.read_text(encoding="utf-8"), "usb")
            self.assertFalse(item.exists())
            # Shared .Trash/$uid requires sticky world-writable .Trash.
            shared = usb / ".Trash"
            shared.mkdir()
            os.chmod(shared, 0o1777)
            sub = shared / str(uid)
            sub.mkdir()
            os.chmod(sub, 0o700)
            (sub / "files").mkdir()
            (sub / "info").mkdir()
            subitem = sub / "files" / "s.txt"
            subitem.write_text("shared", encoding="utf-8")
            self._write_info(sub / "info", subitem.name, "shared/s.txt")
            subdest = usb / "shared" / "s.txt"
            self.assertTrue(ui.perform("restore", str(subitem)))
            self.assertEqual(subdest.read_text(encoding="utf-8"), "shared")
            # An absolute path outside the mount point is refused.
            outside = files / "fuera.txt"
            outside.write_text("x", encoding="utf-8")
            self._write_info(info, outside.name, "/etc/fuera-vein")
            with self.assertRaises(ValueError):
                ui._restore_one(str(outside))
            self.assertTrue(outside.exists())

    def test_trash_root_and_files_symlinks_rejected(self):
        ui.Gtk = MagicMock()
        fake = root / "real-trash"
        (fake / "files").mkdir(parents=True)
        (fake / "info").mkdir()
        files, info = self._trash_case("symlinkroot")
        # Replace authorized Trash files with a symlink to another dir.
        shutil.rmtree(files)
        (files.parent / "info").mkdir(exist_ok=True)
        files.symlink_to(fake / "files", target_is_directory=True)
        (fake / "files" / "x.txt").write_text("x", encoding="utf-8")
        self._write_info(fake / "info", "x.txt", root / "x.txt")
        with self.assertRaises(ValueError):
            ui._restore_one(str(files / "x.txt"))

    def _zip(self, name, entries, mode=0o644):
        path = root / name
        with zipfile.ZipFile(path, "w") as zf:
            for item in entries:
                if len(item) == 3:
                    arc, data, attr = item
                    info = zipfile.ZipInfo(arc)
                    info.external_attr = attr
                    zf.writestr(info, data)
                else:
                    zf.writestr(item[0], item[1])
        return path

    def test_extract_zip_safe_and_rejects_traversal_symlink_duplicate(self):
        with patch.object(ui, "confirm", return_value=True), patch.object(ui, "notify"):
            good = self._zip("good.zip", [("a.txt", "hola"), ("sub/b.txt", "mundo")])
            self.assertTrue(ui.extract_archive(str(good)))
            out = root / "good"
            self.assertEqual((out / "a.txt").read_text(), "hola")
            self.assertEqual((out / "sub" / "b.txt").read_text(), "mundo")
            bad = self._zip("traversal.zip", [("../fuera.txt", "mal")])
            with self.assertRaises(ValueError):
                ui.extract_archive(str(bad))
            self.assertFalse((root / "fuera.txt").exists())
            self.assertFalse((root / "traversal").exists())
            link = self._zip("link.zip", [("enlace", "/etc/passwd", (stat.S_IFLNK | 0o777) << 16)])
            with self.assertRaises(ValueError):
                ui.extract_archive(str(link))
            self.assertFalse((root / "link").exists())
            dup = root / "dup.zip"
            with zipfile.ZipFile(dup, "w") as zf:
                zf.writestr("same.txt", "uno")
                zf.writestr("same.txt", "dos")
            with self.assertRaises(ValueError):
                ui.extract_archive(str(dup))
            self.assertFalse((root / "dup").exists())
            # Resource limit is enforced before writing.
            bomb = self._zip("bomb.zip", [("big.txt", "x" * 100)])
            old = ui.MAX_ARCHIVE_BYTES
            try:
                ui.MAX_ARCHIVE_BYTES = 10
                with self.assertRaises(ValueError):
                    ui.extract_archive(str(bomb))
            finally:
                ui.MAX_ARCHIVE_BYTES = old
            self.assertFalse((root / "bomb").exists())

    def test_extract_tar_safe_and_rejects_links_traversal(self):
        def make_tar(name, members):
            path = root / name
            with tarfile.open(path, "w") as tf:
                for member, data in members:
                    tf.addfile(member, io.BytesIO(data) if data is not None else None)
            return path
        with patch.object(ui, "confirm", return_value=True), patch.object(ui, "notify"):
            reg = tarfile.TarInfo("hola.txt"); reg.size = 4; reg.mode = 0o644
            good = make_tar("tar_ok.tar", [(reg, b"hola")])
            self.assertTrue(ui.extract_archive(str(good)))
            self.assertEqual((root / "tar_ok" / "hola.txt").read_text(), "hola")
            # Existing good directory from zip test may collide; use unique name.
            link = tarfile.TarInfo("malo"); link.type = tarfile.SYMTYPE; link.linkname = "/etc/passwd"
            badlink = make_tar("badlink.tar", [(link, None)])
            with self.assertRaises(ValueError):
                ui.extract_archive(str(badlink))
            trav = tarfile.TarInfo("../fuera2.txt"); trav.size = 3; trav.mode = 0o644
            badtrav = make_tar("badtrav.tar", [(trav, b"mal")])
            with self.assertRaises(ValueError):
                ui.extract_archive(str(badtrav))
            self.assertFalse((root / "fuera2.txt").exists())
            # Encrypted/links in 7z listing validation.
            entries = ui._parse_7z_listing("----------\nPath = ../fuera\nSize = 1\n")
            with self.assertRaises(ValueError):
                ui._validate_7z_entries(entries, 1)

    def test_inspect_appimage_never_executes_or_chmods(self):
        fake = root / "fake.AppImage"
        fake.write_bytes(b"\x7fELF\x02\x01\x01\x00AI\x02" + b"\x00" * 64)
        old_mode = fake.stat().st_mode
        entries = [{"path": "AppRun", "size": 10, "packed": 5, "attr": "-rwxr-xr-x", "link": "", "encrypted": False}]
        with patch.object(ui, "_list_7z_fd", return_value=entries), \
             patch.object(ui, "notify") as note, \
             patch.object(ui.subprocess, "Popen", side_effect=AssertionError("executed")):
            self.assertTrue(ui.inspect_appimage(str(fake)))
            self.assertTrue(note.called)
        self.assertEqual(stat.S_IMODE(fake.stat().st_mode), stat.S_IMODE(old_mode))
        self.assertEqual(stat.S_IMODE(fake.stat().st_mode), 0o644)
        bad = root / "not.AppImage"
        bad.write_bytes(b"not an elf")
        with self.assertRaises(ValueError):
            ui.inspect_appimage(str(bad))

    def test_mount_iso_cleans_loop_on_mount_failure(self):
        class Done:
            def __init__(self, rc, out):
                self.returncode, self.stdout, self.stderr = rc, out, ""
        calls = []
        answers = [Done(0, "Set up /dev/loop7\n"), Done(1, "mount failed\n"), Done(0, "")]
        def fake(cmd, **kw):
            calls.append(cmd)
            return answers[len(calls) - 1]
        iso = root / "prueba.iso"
        iso.write_bytes(b"iso")
        with patch.object(ui.subprocess, "run", side_effect=fake):
            with self.assertRaises(ValueError):
                ui.mount_iso(str(iso))
        self.assertEqual(calls[1], ["udisksctl", "mount", "-b", "/dev/loop7", "--no-user-interaction"])
        self.assertEqual(calls[2], ["udisksctl", "loop-delete", "-b", "/dev/loop7", "--no-user-interaction"])

    def test_usb_mount_handles_timeout(self):
        old_targets = ui.removable_targets
        class Boom:
            def run(self, *a, **kw):
                raise __import__("subprocess").TimeoutExpired("udisksctl", 20)
        ui.removable_targets = lambda: [("/dev/sda1", "vfat", "USB")]
        old_run = ui.subprocess.run
        ui.subprocess.run = lambda *a, **kw: (_ for _ in ()).throw(__import__("subprocess").TimeoutExpired("udisksctl", 20))
        try:
            res = ui.usb_mount()
        finally:
            ui.removable_targets, ui.subprocess.run = old_targets, old_run
        self.assertEqual(res["mounted"], [])
        self.assertEqual(len(res["errors"]), 1)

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
