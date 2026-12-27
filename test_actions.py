"""Pruebas con un HOME temporal y respuestas de diálogo simuladas."""
import contextlib
import errno
import io
import json
import stat
import subprocess
import sys
import tempfile
import time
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



    # ------------------------------------------------------------------
    # Secure file-management, search and eject operations
    # ------------------------------------------------------------------
    def _fresh(self, name):
        path = root / name
        if path.is_symlink() or path.is_file():
            path.unlink()
        elif path.exists():
            shutil.rmtree(path)
        path.mkdir(parents=True)
        return path

    def _cli(self, op, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = ui._run_cli(op, list(args))
        return code, out.getvalue(), err.getvalue()

    def test_copy_preserves_files_links_mode_mtime_and_reports_progress(self):
        base = self._fresh("copy-basic")
        src = base / "origen"
        dst = base / "destino"
        src.mkdir()
        dst.mkdir()
        note = src / "nota.txt"
        note.write_text("hola mundo", encoding="utf-8")
        os.chmod(note, 0o640)
        os.utime(note, ns=(1_600_000_000_000_000_000, 1_600_000_000_000_000_000))
        sub = src / "sub"
        sub.mkdir()
        os.chmod(sub, 0o750)
        other = sub / "b.txt"
        other.write_text("mundo", encoding="utf-8")
        (src / "enlace").symlink_to("nota.txt")
        (src / "enlace_roto").symlink_to("no-existe")
        out = io.StringIO()
        res = ui.copy_paths([str(src)], str(dst), out=out)
        target = dst / "origen"
        self.assertEqual(res, [("copied", str(target))])
        self.assertEqual((target / "nota.txt").read_text(encoding="utf-8"), "hola mundo")
        self.assertEqual(stat.S_IMODE((target / "nota.txt").stat().st_mode), 0o640)
        self.assertLess(abs((target / "nota.txt").stat().st_mtime - 1_600_000_000), 0.001)
        self.assertEqual(stat.S_IMODE((target / "sub").stat().st_mode), 0o750)
        self.assertEqual((target / "sub" / "b.txt").read_text(encoding="utf-8"), "mundo")
        self.assertTrue((target / "enlace").is_symlink())
        self.assertEqual(os.readlink(target / "enlace"), "nota.txt")
        self.assertTrue((target / "enlace_roto").is_symlink())
        self.assertEqual(os.readlink(target / "enlace_roto"), "no-existe")
        self.assertTrue(src.exists())
        lines = out.getvalue().splitlines()
        self.assertIn("COPIED " + str(target), lines)
        total = len("hola mundo") + len("mundo")
        progress = [line for line in lines if line.startswith("PROGRESS ")]
        self.assertTrue(progress)
        self.assertEqual(progress[-1], "PROGRESS %d %d %s" % (total, total, target))
        self.assertFalse([p.name for p in dst.iterdir() if p.name.startswith(".vein-")])
        # Regular file copy, including a filename with spaces.
        spaced = src / "con espacio.txt"
        spaced.write_text("x", encoding="utf-8")
        out = io.StringIO()
        res = ui.copy_paths([str(spaced)], str(dst), out=out)
        self.assertEqual(res, [("copied", str(dst / "con espacio.txt"))])
        self.assertEqual((dst / "con espacio.txt").read_text(encoding="utf-8"), "x")
        # Special files are refused and leave no destination behind.
        if hasattr(os, "mkfifo"):
            fifo = src / "tubo"
            os.mkfifo(fifo)
            with self.assertRaises(ValueError):
                ui.copy_paths([str(fifo)], str(dst), out=io.StringIO())
            self.assertFalse((dst / "tubo").exists())
            self.assertFalse((dst / "tubo").is_symlink())

    def test_transfer_rejects_self_copy_root_and_traversal_names(self):
        base = self._fresh("copy-security")
        src = base / "carpeta"
        src.mkdir()
        (src / "a.txt").write_text("a", encoding="utf-8")
        inner = src / "dentro"
        inner.mkdir()
        out = io.StringIO()
        with self.assertRaises(ValueError):
            ui.copy_paths([str(src)], str(src), out=out)
        with self.assertRaises(ValueError):
            ui.copy_paths([str(src)], str(inner), out=out)
        with self.assertRaises(ValueError):
            ui.copy_paths([str(src)], str(base), out=out)
        with self.assertRaises(ValueError):
            ui.move_paths([str(src)], str(inner), out=out)
        with self.assertRaises(ValueError):
            ui.move_paths([str(src)], str(base), out=out)
        with self.assertRaises(ValueError):
            ui.copy_paths(["/"], str(base), out=out)
        with self.assertRaises(ValueError):
            ui.move_paths(["/"], str(base), out=out)
        with self.assertRaises(ValueError):
            ui.duplicate_path("/", out=out)
        self.assertFalse((inner / "carpeta").exists())
        self.assertTrue((src / "a.txt").exists())
        self.assertEqual(out.getvalue(), "")
        # Names must not escape the parent folder.
        parent = self._fresh("name-parent")
        for bad in ("", ".", "..", "../fuera", "a/b", "x\x00y"):
            with self.assertRaises(ValueError):
                ui.make_dir(str(parent), bad)
            with self.assertRaises(ValueError):
                ui.touch_file(str(parent), bad)
        self.assertFalse((base / "fuera").exists())
        self.assertEqual(list(parent.iterdir()), [])
        with self.assertRaises(ValueError):
            ui.make_dir(str(base / "no-existe"), "x")
        with self.assertRaises(ValueError):
            ui.touch_file(str(base / "no-existe"), "x")

    def test_copy_conflicts_are_never_silent_and_policies_work(self):
        base = self._fresh("copy-conflict")
        src = base / "src"
        dst = base / "dst"
        src.mkdir()
        dst.mkdir()
        new = src / "a.txt"
        new.write_text("nuevo", encoding="utf-8")
        old = dst / "a.txt"
        old.write_text("viejo", encoding="utf-8")
        out = io.StringIO()
        with self.assertRaises(ui.ConflictError) as ctx:
            ui.copy_paths([str(new)], str(dst), out=out)
        self.assertEqual(ctx.exception.paths, [str(old)])
        self.assertEqual(old.read_text(encoding="utf-8"), "viejo")
        self.assertEqual(out.getvalue(), "")
        self.assertEqual(sorted(p.name for p in dst.iterdir()), ["a.txt"])
        code, out, err = self._cli("copy", str(new), str(dst))
        self.assertEqual(code, 4)
        self.assertIn("CONFLICT " + str(old), out)
        self.assertEqual(old.read_text(encoding="utf-8"), "viejo")
        # Multi-source conflict is detected before anything is copied.
        extra = src / "b.txt"
        extra.write_text("b", encoding="utf-8")
        with self.assertRaises(ui.ConflictError):
            ui.copy_paths([str(extra), str(new)], str(dst), out=io.StringIO())
        self.assertFalse((dst / "b.txt").exists())
        # rename
        out = io.StringIO()
        res = ui.copy_paths([str(new)], str(dst), conflict="rename", out=out)
        renamed = dst / "a (2).txt"
        self.assertEqual(res, [("copied", str(renamed))])
        self.assertEqual(renamed.read_text(encoding="utf-8"), "nuevo")
        self.assertEqual(old.read_text(encoding="utf-8"), "viejo")
        self.assertIn("COPIED " + str(renamed), out.getvalue())
        ui.copy_paths([str(new)], str(dst), conflict="rename", out=io.StringIO())
        self.assertEqual((dst / "a (3).txt").read_text(encoding="utf-8"), "nuevo")
        # skip
        out = io.StringIO()
        res = ui.copy_paths([str(new)], str(dst), conflict="skip", out=out)
        self.assertEqual(res, [("skipped", str(old))])
        self.assertEqual(old.read_text(encoding="utf-8"), "viejo")
        self.assertIn("SKIPPED " + str(old), out.getvalue())
        # overwrite file
        ui.copy_paths([str(new)], str(dst), conflict="overwrite", out=io.StringIO())
        self.assertEqual(old.read_text(encoding="utf-8"), "nuevo")
        self.assertEqual(sorted(p.name for p in dst.iterdir()),
                         ["a (2).txt", "a (3).txt", "a.txt"])
        # overwrite directory replaces the whole tree, no leftover backup
        srcd = src / "dir"
        srcd.mkdir()
        (srcd / "nuevo.txt").write_text("n", encoding="utf-8")
        dstd = dst / "dir"
        dstd.mkdir()
        (dstd / "viejo.txt").write_text("v", encoding="utf-8")
        (dstd / "sub").mkdir()
        (dstd / "sub" / "x").write_text("x", encoding="utf-8")
        ui.copy_paths([str(srcd)], str(dst), conflict="overwrite", out=io.StringIO())
        self.assertEqual(sorted(p.name for p in dstd.iterdir()), ["nuevo.txt"])
        self.assertFalse([p.name for p in dst.iterdir() if p.name.startswith(".vein-")])
        # ask: declined means skip, accepted means overwrite
        old.write_text("viejo", encoding="utf-8")
        with patch.object(ui, "confirm", return_value=False) as ask:
            res = ui.copy_paths([str(new)], str(dst), conflict="ask", out=io.StringIO())
        self.assertTrue(ask.called)
        self.assertEqual(res, [("skipped", str(old))])
        self.assertEqual(old.read_text(encoding="utf-8"), "viejo")
        with patch.object(ui, "confirm", return_value=True):
            ui.copy_paths([str(new)], str(dst), conflict="ask", out=io.StringIO())
        self.assertEqual(old.read_text(encoding="utf-8"), "nuevo")

    def test_overwrite_does_not_follow_destination_symlink_and_symlinked_self_copy(self):
        base = self._fresh("overwrite-link")
        src = base / "src"
        dst = base / "dst"
        src.mkdir()
        dst.mkdir()
        victim = dst / "victim.txt"
        victim.write_text("victima", encoding="utf-8")
        link = dst / "a.txt"
        link.symlink_to("victim.txt")
        new = src / "a.txt"
        new.write_text("nuevo", encoding="utf-8")
        ui.copy_paths([str(new)], str(dst), conflict="overwrite", out=io.StringIO())
        self.assertFalse(link.is_symlink())
        self.assertEqual(link.read_text(encoding="utf-8"), "nuevo")
        self.assertEqual(victim.read_text(encoding="utf-8"), "victima")
        link.unlink()
        link.symlink_to("victim.txt")
        move_src = src / "a.txt"
        move_src.write_text("movido", encoding="utf-8")
        ui.move_paths([str(move_src)], str(dst), conflict="overwrite", out=io.StringIO())
        self.assertFalse(link.is_symlink())
        self.assertEqual(link.read_text(encoding="utf-8"), "movido")
        self.assertEqual(victim.read_text(encoding="utf-8"), "victima")
        self.assertFalse(move_src.exists())
        # A dangling destination symlink is still a conflict without a policy.
        broken = dst / "roto"
        broken.symlink_to("no-existe")
        broken_src = src / "roto"
        broken_src.write_text("r", encoding="utf-8")
        with self.assertRaises(ui.ConflictError):
            ui.copy_paths([str(broken_src)], str(dst), out=io.StringIO())
        self.assertTrue(broken.is_symlink())
        self.assertFalse((dst / "roto").exists())
        # Copying a directory through a symlink that points back into itself.
        folder = base / "carpeta"
        folder.mkdir()
        (folder / "x").write_text("x", encoding="utf-8")
        alias = base / "alias"
        alias.symlink_to(folder, target_is_directory=True)
        with self.assertRaises(ValueError):
            ui.copy_paths([str(folder)], str(alias), out=io.StringIO())
        self.assertEqual(sorted(p.name for p in folder.iterdir()), ["x"])

    def test_move_same_filesystem_conflicts_and_directory_replacement(self):
        base = self._fresh("move-same")
        src = base / "src"
        dst = base / "dst"
        src.mkdir()
        dst.mkdir()
        item = src / "m.txt"
        item.write_text("mover", encoding="utf-8")
        os.chmod(item, 0o600)
        out = io.StringIO()
        res = ui.move_paths([str(item)], str(dst), out=out)
        self.assertEqual(res, [("moved", str(dst / "m.txt"))])
        self.assertFalse(item.exists())
        self.assertEqual((dst / "m.txt").read_text(encoding="utf-8"), "mover")
        self.assertEqual(stat.S_IMODE((dst / "m.txt").stat().st_mode), 0o600)
        self.assertIn("MOVED " + str(dst / "m.txt"), out.getvalue())
        # Conflict without policy: nothing changes.
        item2 = src / "m.txt"
        item2.write_text("nuevo", encoding="utf-8")
        old = dst / "m.txt"
        old.write_text("viejo", encoding="utf-8")
        with self.assertRaises(ui.ConflictError):
            ui.move_paths([str(item2)], str(dst), out=io.StringIO())
        self.assertTrue(item2.exists())
        self.assertEqual(old.read_text(encoding="utf-8"), "viejo")
        code, out, err = self._cli("move", str(item2), str(dst))
        self.assertEqual(code, 4)
        self.assertIn("CONFLICT " + str(old), out)
        # skip keeps source
        out = io.StringIO()
        res = ui.move_paths([str(item2)], str(dst), conflict="skip", out=out)
        self.assertEqual(res, [("skipped", str(old))])
        self.assertTrue(item2.exists())
        self.assertEqual(old.read_text(encoding="utf-8"), "viejo")
        # rename leaves existing and moves to a unique name
        res = ui.move_paths([str(item2)], str(dst), conflict="rename", out=io.StringIO())
        self.assertEqual(res, [("moved", str(dst / "m (2).txt"))])
        self.assertFalse(item2.exists())
        self.assertEqual((dst / "m (2).txt").read_text(encoding="utf-8"), "nuevo")
        # overwrite file
        item3 = src / "m.txt"
        item3.write_text("otra", encoding="utf-8")
        ui.move_paths([str(item3)], str(dst), conflict="overwrite", out=io.StringIO())
        self.assertFalse(item3.exists())
        self.assertEqual(old.read_text(encoding="utf-8"), "otra")
        # overwrite non-empty directory
        sd = src / "carpeta"
        sd.mkdir()
        (sd / "a").write_text("a", encoding="utf-8")
        dd = dst / "carpeta"
        dd.mkdir()
        (dd / "b").write_text("b", encoding="utf-8")
        ui.move_paths([str(sd)], str(dst), conflict="overwrite", out=io.StringIO())
        self.assertFalse(sd.exists())
        self.assertEqual(sorted(p.name for p in dd.iterdir()), ["a"])
        self.assertFalse([p.name for p in dst.iterdir() if p.name.startswith(".vein-")])
        # moving onto itself / into itself is rejected.
        with self.assertRaises(ValueError):
            ui.move_paths([str(dd)], str(dst), conflict="overwrite", out=io.StringIO())
        inner = dd / "dentro"
        inner.mkdir()
        with self.assertRaises(ValueError):
            ui.move_paths([str(dd)], str(inner), conflict="overwrite", out=io.StringIO())
        # Hardlink to the same inode must not be mistaken for a successful move.
        hard_src = src / "h.txt"
        hard_dst = dst / "h.txt"
        hard_src.write_text("h", encoding="utf-8")
        try:
            os.link(hard_src, hard_dst)
        except OSError:
            pass
        else:
            with self.assertRaises(ValueError):
                ui.move_paths([str(hard_src)], str(dst), conflict="overwrite", out=io.StringIO())
            self.assertTrue(hard_src.exists())
            self.assertTrue(hard_dst.exists())

    def test_move_cross_filesystem_copies_verifies_then_removes_source(self):
        base = self._fresh("move-cross")
        src = base / "src"
        dst = base / "dst"
        src.mkdir()
        dst.mkdir()
        tree = src / "carpeta"
        tree.mkdir()
        os.chmod(tree, 0o750)
        (tree / "a.txt").write_text("contenido", encoding="utf-8")
        (tree / "sub").mkdir()
        (tree / "sub" / "b.bin").write_bytes(b"\x00\x01" * 50)
        (tree / "link").symlink_to("a.txt")
        old = ui._same_device
        ui._same_device = lambda src_st, dst_fd: False
        try:
            out = io.StringIO()
            res = ui.move_paths([str(tree)], str(dst), out=out)
            target = dst / "carpeta"
            self.assertEqual(res, [("moved", str(target))])
            self.assertFalse(tree.exists())
            self.assertEqual((target / "a.txt").read_text(encoding="utf-8"), "contenido")
            self.assertEqual((target / "sub" / "b.bin").read_bytes(), b"\x00\x01" * 50)
            self.assertTrue((target / "link").is_symlink())
            self.assertEqual(os.readlink(target / "link"), "a.txt")
            self.assertEqual(stat.S_IMODE(target.stat().st_mode), 0o750)
            self.assertIn("PROGRESS ", out.getvalue())
            self.assertIn("MOVED " + str(target), out.getvalue())
            self.assertEqual(sorted(p.name for p in dst.iterdir()), ["carpeta"])
            # Verification failure leaves the source untouched and no temp/target.
            src2 = base / "src2"
            src2.mkdir()
            item = src2 / "dato.txt"
            item.write_text("dato", encoding="utf-8")
            dst2 = base / "dst2"
            dst2.mkdir()
            with patch.object(ui, "_verify_node", side_effect=ValueError("no coincide")):
                with self.assertRaises(ValueError):
                    ui.move_paths([str(item)], str(dst2), out=io.StringIO())
            self.assertTrue(item.exists())
            self.assertEqual(list(dst2.iterdir()), [])
            # Overwrite across filesystems replaces the destination atomically.
            src3 = base / "src3"
            src3.mkdir()
            item3 = src3 / "x.txt"
            item3.write_text("nuevo", encoding="utf-8")
            dst3 = base / "dst3"
            dst3.mkdir()
            (dst3 / "x.txt").write_text("viejo", encoding="utf-8")
            ui.move_paths([str(item3)], str(dst3), conflict="overwrite", out=io.StringIO())
            self.assertFalse(item3.exists())
            self.assertEqual((dst3 / "x.txt").read_text(encoding="utf-8"), "nuevo")
            self.assertEqual(sorted(p.name for p in dst3.iterdir()), ["x.txt"])
        finally:
            ui._same_device = old

    def test_cancel_cleans_partial_temps_and_returns_code_2(self):
        base = self._fresh("cancel")
        src = base / "src"
        dst = base / "dst"
        src.mkdir()
        dst.mkdir()
        item = src / "grande.bin"
        item.write_bytes(b"abcdefghij")
        flag = base / "cancel.flag"
        old_env = os.environ.get("VEIN_CANCEL_FILE")
        old_chunk = ui.CHUNK_SIZE
        old_write = ui._write_all
        calls = {"n": 0}

        def write_then_cancel(fd, data):
            old_write(fd, data)
            calls["n"] += 1
            flag.write_text("1", encoding="utf-8")

        try:
            os.environ["VEIN_CANCEL_FILE"] = str(flag)
            ui.CHUNK_SIZE = 4
            ui._write_all = write_then_cancel
            with self.assertRaises(ui.CancelledError):
                ui.copy_paths([str(item)], str(dst), out=io.StringIO())
            self.assertGreaterEqual(calls["n"], 1)
            self.assertEqual(list(dst.iterdir()), [])
            self.assertTrue(item.exists())
            # Cancelled cross-filesystem move also leaves source intact.
            calls["n"] = 0
            flag.unlink()
            old_same = ui._same_device
            ui._same_device = lambda src_st, dst_fd: False
            try:
                with self.assertRaises(ui.CancelledError):
                    ui.move_paths([str(item)], str(dst), out=io.StringIO())
            finally:
                ui._same_device = old_same
            self.assertEqual(list(dst.iterdir()), [])
            self.assertTrue(item.exists())
            # CLI returns 2 and cleans up when the cancel file is already set.
            flag.write_text("1", encoding="utf-8")
            code, out, err = self._cli("copy", str(item), str(dst))
            self.assertEqual(code, 2)
            self.assertIn("CANCELLED", err)
            self.assertEqual(list(dst.iterdir()), [])
            for op, args in (("mkdir", [str(dst), "nueva"]),
                             ("touch", [str(dst), "nuevo"]),
                             ("properties", [str(item)]),
                             ("duplicate", [str(item)]),
                             ("search", [str(base), "x"]),
                             ("move", [str(item), str(dst)])):
                code, out, err = self._cli(op, *args)
                self.assertEqual(code, 2, (op, out, err))
                self.assertIn("CANCELLED", err)
            self.assertEqual(list(dst.iterdir()), [])
            self.assertTrue(item.exists())
        finally:
            ui._write_all = old_write
            ui.CHUNK_SIZE = old_chunk
            if old_env is None:
                os.environ.pop("VEIN_CANCEL_FILE", None)
            else:
                os.environ["VEIN_CANCEL_FILE"] = old_env

    def test_duplicate_names_files_directories_symlinks_and_limits(self):
        base = self._fresh("dup-case")
        item = base / "nota.txt"
        item.write_text("hola", encoding="utf-8")
        os.chmod(item, 0o600)
        out = io.StringIO()
        first = ui.duplicate_path(str(item), out=out)
        self.assertEqual(first, str(base / "nota (copy).txt"))
        self.assertEqual(Path(first).read_text(encoding="utf-8"), "hola")
        self.assertEqual(item.read_text(encoding="utf-8"), "hola")
        self.assertIn("DUPLICATED " + first, out.getvalue())
        self.assertEqual(stat.S_IMODE(Path(first).stat().st_mode), 0o600)
        second = ui.duplicate_path(str(item), out=io.StringIO())
        self.assertEqual(second, str(base / "nota (copy 2).txt"))
        third = ui.duplicate_path(str(item), out=io.StringIO())
        self.assertEqual(third, str(base / "nota (copy 3).txt"))
        readme = base / "README"
        readme.write_text("r", encoding="utf-8")
        self.assertEqual(ui.duplicate_path(str(readme), out=io.StringIO()),
                         str(base / "README (copy)"))
        env = base / ".env"
        env.write_text("e", encoding="utf-8")
        self.assertEqual(ui.duplicate_path(str(env), out=io.StringIO()),
                         str(base / ".env (copy)"))
        folder = base / "carpeta"
        folder.mkdir()
        (folder / "a.txt").write_text("a", encoding="utf-8")
        (folder / "sub").mkdir()
        (folder / "sub" / "b.txt").write_text("b", encoding="utf-8")
        dup_dir = ui.duplicate_path(str(folder), out=io.StringIO())
        self.assertEqual(dup_dir, str(base / "carpeta (copy)"))
        self.assertEqual((Path(dup_dir) / "sub" / "b.txt").read_text(encoding="utf-8"), "b")
        link = base / "enlace"
        link.symlink_to("nota.txt")
        dup_link = ui.duplicate_path(str(link), out=io.StringIO())
        self.assertEqual(dup_link, str(base / "enlace (copy)"))
        self.assertTrue(Path(dup_link).is_symlink())
        self.assertEqual(os.readlink(dup_link), "nota.txt")
        if hasattr(os, "mkfifo"):
            fifo = base / "tubo"
            os.mkfifo(fifo)
            with self.assertRaises(ValueError):
                ui.duplicate_path(str(fifo), out=io.StringIO())
            self.assertFalse((base / "tubo (copy)").exists())
        with self.assertRaises(ValueError):
            ui.duplicate_path(str(base / "no-existe"), out=io.StringIO())

    def test_mkdir_touch_conflicts_traversal_symlink_and_permissions(self):
        base = self._fresh("mk")
        path = ui.make_dir(str(base), "nueva")
        self.assertEqual(path, str(base / "nueva"))
        self.assertTrue((base / "nueva").is_dir())
        with self.assertRaises(ui.ConflictError):
            ui.make_dir(str(base), "nueva")
        code, out, err = self._cli("mkdir", str(base), "nueva")
        self.assertEqual(code, 4)
        self.assertIn("CONFLICT " + str(base / "nueva"), out)
        created_path, created = ui.touch_file(str(base), "archivo.txt")
        self.assertTrue(created)
        self.assertEqual(created_path, str(base / "archivo.txt"))
        self.assertEqual((base / "archivo.txt").read_text(encoding="utf-8"), "")
        old = time.time() - 100
        os.utime(base / "archivo.txt", (old, old))
        _, created_again = ui.touch_file(str(base), "archivo.txt")
        self.assertFalse(created_again)
        self.assertGreater((base / "archivo.txt").stat().st_mtime, old)
        code, out, err = self._cli("touch", str(base), "archivo.txt")
        self.assertEqual(code, 0)
        self.assertIn("TOUCHED " + str(base / "archivo.txt"), out)
        code, out, err = self._cli("touch", str(base), "otro.txt")
        self.assertEqual(code, 0)
        self.assertIn("CREATED " + str(base / "otro.txt"), out)
        # Touching an existing symlink never follows it to the target.
        target = base / "objetivo.txt"
        target.write_text("intacto", encoding="utf-8")
        os.utime(target, (old, old))
        target_mtime = target.stat().st_mtime
        link = base / "enlace"
        link.symlink_to("objetivo.txt")
        _, created = ui.touch_file(str(base), "enlace")
        self.assertFalse(created)
        self.assertTrue(link.is_symlink())
        self.assertEqual(target.read_text(encoding="utf-8"), "intacto")
        self.assertEqual(target.stat().st_mtime, target_mtime)
        # Traversal names and missing parents are rejected.
        for bad in ("", ".", "..", "../mk-fuera", "a/b"):
            with self.assertRaises(ValueError):
                ui.make_dir(str(base), bad)
            with self.assertRaises(ValueError):
                ui.touch_file(str(base), bad)
        self.assertFalse((root / "mk-fuera").exists())
        with self.assertRaises(ValueError):
            ui.make_dir(str(base / "ausente"), "x")
        with self.assertRaises(ValueError):
            ui.touch_file(str(base / "ausente"), "x")
        # Permission errors as a normal user.
        if os.geteuid() != 0:
            locked = base / "bloqueada"
            locked.mkdir()
            os.chmod(locked, 0o500)
            try:
                with self.assertRaises(OSError):
                    ui.make_dir(str(locked), "no")
                with self.assertRaises(OSError):
                    ui.touch_file(str(locked), "no.txt")
                unreadable = base / "privado.txt"
                unreadable.write_text("secreto", encoding="utf-8")
                os.chmod(unreadable, 0o000)
                dest = base / "destino"
                dest.mkdir()
                try:
                    with self.assertRaises(OSError):
                        ui.copy_paths([str(unreadable)], str(dest), out=io.StringIO())
                    self.assertEqual(list(dest.iterdir()), [])
                finally:
                    os.chmod(unreadable, 0o600)
                code, out, err = self._cli("touch", str(locked), "no.txt")
                self.assertEqual(code, 1)
                self.assertIn("ERROR ", err)
            finally:
                os.chmod(locked, 0o700)

    def test_properties_metadata_for_file_directory_symlink_and_fifo(self):
        base = self._fresh("props")
        item = base / "datos.bin"
        item.write_bytes(b"abc123")
        os.chmod(item, 0o640)
        stamp = 1_600_000_000_000_000_000
        os.utime(item, ns=(stamp, stamp))
        st = item.stat()
        props = ui.properties(str(item))
        self.assertEqual(props["type"], "file")
        self.assertEqual(props["size"], "6")
        self.assertEqual(props["mode"], "0640")
        self.assertTrue(props["owner"])
        self.assertTrue(props["group"])
        self.assertEqual(props["modified"], "2020-09-13T12:26:40+00:00")
        self.assertEqual(props["inode"], str(st.st_ino))
        self.assertEqual(props["nlink"], str(st.st_nlink))
        self.assertNotIn("target", props)
        self.assertNotIn("entries", props)
        self.assertTrue(props["filesystem"])
        self.assertNotEqual(props["filesystem"], "unknown")
        folder = base / "dir"
        folder.mkdir()
        (folder / "a").write_text("a", encoding="utf-8")
        (folder / "b").write_text("b", encoding="utf-8")
        dprops = ui.properties(str(folder))
        self.assertEqual(dprops["type"], "directory")
        self.assertEqual(dprops["entries"], "2")
        self.assertEqual(dprops["nlink"], str(folder.stat().st_nlink))
        link = base / "link"
        link.symlink_to("datos.bin")
        lprops = ui.properties(str(link))
        self.assertEqual(lprops["type"], "symlink")
        self.assertEqual(lprops["target"], "datos.bin")
        self.assertEqual(lprops["inode"], str(link.lstat().st_ino))
        if hasattr(os, "mkfifo"):
            fifo = base / "tubo"
            os.mkfifo(fifo)
            self.assertEqual(ui.properties(str(fifo))["type"], "fifo")
        with self.assertRaises(ValueError):
            ui.properties(str(base / "no-existe"))
        code, out, err = self._cli("properties", str(item))
        self.assertEqual(code, 0)
        parsed = dict(line.split("=", 1) for line in out.splitlines())
        self.assertEqual(parsed["type"], "file")
        self.assertEqual(parsed["size"], "6")
        self.assertEqual(parsed["mode"], "0640")
        self.assertIn("filesystem", parsed)
        self.assertIn("modified", parsed)

    def test_search_filters_depth_limit_symlinks_permissions_and_cancel(self):
        self.assertEqual(ui.SEARCH_DEFAULT_LIMIT, 500)
        base = self._fresh("search")
        tree = base / "tree"
        tree.mkdir()
        (tree / "Nota.txt").write_text("1", encoding="utf-8")
        (tree / "otra.md").write_text("2", encoding="utf-8")
        sub = tree / "sub"
        sub.mkdir()
        (sub / "nota_hija.txt").write_text("3", encoding="utf-8")
        deep = sub / "hondo"
        deep.mkdir()
        (deep / "NOTA_FINAL.txt").write_text("4", encoding="utf-8")
        (sub / "loop").symlink_to("..")
        outside = base / "fuera"
        outside.mkdir()
        (outside / "nota_externa.txt").write_text("x", encoding="utf-8")
        (tree / "enlace_fuera").symlink_to(outside, target_is_directory=True)
        out = io.StringIO()
        count = ui.search(str(tree), "nota", out=out)
        lines = out.getvalue().splitlines()
        results = [line[len("RESULT "):] for line in lines if line.startswith("RESULT ")]
        self.assertEqual(count, 3)
        self.assertEqual(len(results), 3)
        self.assertEqual(len({os.path.realpath(p) for p in results}), 3)
        self.assertTrue(all(os.path.isabs(p) and os.path.lexists(p) for p in results))
        self.assertFalse(any("externa" in p for p in results))
        self.assertFalse(any("loop" in p for p in results))
        # case-insensitive basename match
        self.assertIn(str(tree / "Nota.txt"), results)
        self.assertIn(str(deep / "NOTA_FINAL.txt"), results)
        # limit
        out = io.StringIO()
        self.assertEqual(ui.search(str(tree), "nota", limit=2, out=out), 2)
        self.assertEqual(len(out.getvalue().splitlines()), 2)
        # depth: 1 = immediate children only, 2 adds one directory level
        out = io.StringIO()
        self.assertEqual(ui.search(str(tree), "nota", max_depth=1, out=out), 1)
        self.assertEqual([line[len("RESULT "):] for line in out.getvalue().splitlines()],
                         [str(tree / "Nota.txt")])
        out = io.StringIO()
        self.assertEqual(ui.search(str(tree), "nota", max_depth=2, out=out), 2)
        # CLI filters
        code, out, err = self._cli("search", str(tree), "nota", "--limit", "1")
        self.assertEqual(code, 0)
        self.assertEqual(len([l for l in out.splitlines() if l.startswith("RESULT ")]), 1)
        code, out, err = self._cli("search", str(tree), "nota", "--depth=1")
        self.assertEqual(code, 0)
        self.assertEqual(out.splitlines(), ["RESULT " + str(tree / "Nota.txt")])
        for args in (("search", str(tree), "nota", "--limit=0"),
                     ("search", str(tree), "nota", "--limit=x"),
                     ("search", str(tree), "nota", "--depth=0"),
                     ("search", str(tree), "",),
                     ("search", str(base / "no-existe"), "x"),
                     ("search", str(tree / "Nota.txt"), "x"),
                     ("search", str(tree), "nota", "--conflict=skip"),
                     ("search", str(tree), "nota", "--limit"),
                     ("search", str(tree), "nota", "--desconocida")):
            code, out, err = self._cli(*args)
            self.assertEqual(code, 1, (args, out, err))
            self.assertIn("ERROR ", err)
        # Permission errors are skipped, not fatal.
        if os.geteuid() != 0:
            locked = tree / "privada"
            locked.mkdir()
            (locked / "nota_secreta.txt").write_text("s", encoding="utf-8")
            os.chmod(locked, 0o000)
            try:
                out = io.StringIO()
                self.assertEqual(ui.search(str(tree), "nota", out=out), 3)
                self.assertNotIn("secreta", out.getvalue())
            finally:
                os.chmod(locked, 0o700)
        # Cancellation aborts and propagates.
        flag = base / "cancel"
        flag.write_text("1", encoding="utf-8")
        old_env = os.environ.get("VEIN_CANCEL_FILE")
        os.environ["VEIN_CANCEL_FILE"] = str(flag)
        try:
            with self.assertRaises(ui.CancelledError):
                ui.search(str(tree), "nota", out=io.StringIO())
        finally:
            if old_env is None:
                os.environ.pop("VEIN_CANCEL_FILE", None)
            else:
                os.environ["VEIN_CANCEL_FILE"] = old_env

    def test_eject_unmounts_and_powers_off_removable_mount_only(self):
        mounts = [
            ("/run/media/clawside/USB", "vfat", "/dev/sdb1"),
            ("/run/media/clawside/INTERNAL", "ext4", "/dev/nvme0n1p1"),
            ("/", "btrfs", "/dev/sda2"),
            ("/mnt/iso", "iso9660", "/dev/loop7"),
            ("/media/red", "fuse.sshfs", "nas:/export"),
        ]
        state = {"fail": None}
        cmds = []
        blocked = []

        class Done:
            def __init__(self, rc=0, out=""):
                self.returncode = rc
                self.stdout = out
                self.stderr = ""

        def fake_run(cmd, **kw):
            cmds.append(cmd)
            if state["fail"] == "unmount":
                return Done(1, "unmount failed")
            if cmd[1] == "unmount":
                return Done(0, "Unmounted %s\n" % cmd[3])
            if state["fail"] == "power":
                return Done(1, "power-off failed")
            return Done(0, "Powered off\n")

        def block(device):
            blocked.append(device)
            if device == "/dev/nvme0n1p1":
                return "/dev/nvme0n1", False
            return "/dev/sdb", True

        with patch.object(ui, "_read_mountinfo", return_value=mounts), \
             patch.object(ui, "_block_disk_and_removable", side_effect=block), \
             patch.object(ui.subprocess, "run", side_effect=fake_run):
            out = io.StringIO()
            result = ui.eject_mount("/run/media/clawside/USB", out=out)
            self.assertEqual(result, "/run/media/clawside/USB")
            self.assertEqual(out.getvalue(), "EJECTED /run/media/clawside/USB\n")
            self.assertEqual(cmds, [
                ["udisksctl", "unmount", "-b", "/dev/sdb1", "--no-user-interaction"],
                ["udisksctl", "power-off", "-b", "/dev/sdb", "--no-user-interaction"],
            ])
            self.assertEqual(blocked, ["/dev/sdb1"])
            # Non-removable internal mount is refused without running udisks.
            cmds.clear()
            with self.assertRaises(ValueError):
                ui.eject_mount("/run/media/clawside/INTERNAL", out=io.StringIO())
            self.assertEqual(cmds, [])
            # Root, non-mount, and non-block mounts are refused.
            cmds.clear()
            for bad in ("/", "/no/montado", "/media/red"):
                with self.assertRaises(ValueError):
                    ui.eject_mount(bad, out=io.StringIO())
            self.assertEqual(cmds, [])
            # Loop-mounted image: unmount then loop-delete (no power-off).
            cmds.clear()
            result = ui.eject_mount("/mnt/iso", out=io.StringIO())
            self.assertEqual(result, "/mnt/iso")
            self.assertEqual(cmds, [
                ["udisksctl", "unmount", "-b", "/dev/loop7", "--no-user-interaction"],
                ["udisksctl", "loop-delete", "-b", "/dev/loop7", "--no-user-interaction"],
            ])
            # Unmount failure stops before power-off.
            cmds.clear()
            blocked.clear()
            state["fail"] = "unmount"
            with self.assertRaises(ValueError) as ctx:
                ui.eject_mount("/run/media/clawside/USB", out=io.StringIO())
            self.assertEqual(len(cmds), 1)
            self.assertIn("unmount failed", str(ctx.exception))
            # Power-off failure is reported after unmount.
            cmds.clear()
            state["fail"] = "power"
            with self.assertRaises(ValueError):
                ui.eject_mount("/run/media/clawside/USB", out=io.StringIO())
            self.assertEqual(len(cmds), 2)
            # CLI contract.
            state["fail"] = None
            code, out, err = self._cli("eject", "/run/media/clawside/USB")
            self.assertEqual(code, 0)
            self.assertIn("EJECTED /run/media/clawside/USB", out)

    def test_new_cli_headless_contracts_and_subprocess_exit_codes(self):
        base = self._fresh("cli")
        src = base / "src.txt"
        src.write_text("cli", encoding="utf-8")
        dst = base / "dst"
        dst.mkdir()
        for op, args in (("copy", []), ("copy", [str(src)]), ("move", [str(src)]),
                         ("duplicate", []), ("duplicate", [str(src), str(dst)]),
                         ("mkdir", [str(base)]), ("touch", [str(base)]),
                         ("properties", []), ("eject", []), ("search", [str(base)])):
            code, out, err = self._cli(op, *args)
            self.assertEqual(code, 1, (op, args, out, err))
            self.assertIn("ERROR ", err)
        for args in (("copy", "--conflict=bad", str(src), str(dst)),
                     ("copy", "--conflict", str(src), str(dst)),
                     ("copy", "--conflict=skip", "--conflict=rename", str(src), str(dst)),
                     ("copy", "--limit=2", str(src), str(dst)),
                     ("copy", "--desconocida", str(src), str(dst)),
                     ("duplicate", "--conflict=skip", str(src))):
            code, out, err = self._cli(*args)
            self.assertEqual(code, 1, (args, out, err))
            self.assertIn("ERROR ", err)
        # copy success/conflict/skip/rename/overwrite and trailing flag
        code, out, err = self._cli("copy", str(src), str(dst))
        self.assertEqual(code, 0)
        self.assertIn("COPIED " + str(dst / "src.txt"), out)
        self.assertEqual(err, "")
        code, out, err = self._cli("copy", str(src), str(dst))
        self.assertEqual(code, 4)
        self.assertIn("CONFLICT " + str(dst / "src.txt"), out)
        code, out, err = self._cli("copy", str(src), str(dst), "--conflict=skip")
        self.assertEqual(code, 0)
        self.assertIn("SKIPPED " + str(dst / "src.txt"), out)
        code, out, err = self._cli("copy", "--conflict=rename", str(src), str(dst))
        self.assertEqual(code, 0)
        self.assertIn("COPIED " + str(dst / "src (2).txt"), out)
        code, out, err = self._cli("copy", "--conflict=overwrite", str(src), str(dst))
        self.assertEqual(code, 0)
        self.assertIn("COPIED " + str(dst / "src.txt"), out)
        # duplicate / mkdir / touch / properties / search CLI lines
        code, out, err = self._cli("duplicate", str(src))
        self.assertEqual(code, 0)
        self.assertIn("DUPLICATED " + str(base / "src (copy).txt"), out)
        code, out, err = self._cli("mkdir", str(base), "nueva")
        self.assertEqual(code, 0)
        self.assertIn("CREATED " + str(base / "nueva"), out)
        code, out, err = self._cli("touch", str(base), "nuevo.txt")
        self.assertEqual(code, 0)
        self.assertIn("CREATED " + str(base / "nuevo.txt"), out)
        code, out, err = self._cli("touch", str(base), "nuevo.txt")
        self.assertEqual(code, 0)
        self.assertIn("TOUCHED " + str(base / "nuevo.txt"), out)
        code, out, err = self._cli("properties", str(src))
        self.assertEqual(code, 0)
        self.assertIn("type=file", out)
        self.assertTrue(all("=" in line for line in out.splitlines()))
        code, out, err = self._cli("search", str(base), "src", "--limit=1")
        self.assertEqual(code, 0)
        self.assertEqual(len([l for l in out.splitlines() if l.startswith("RESULT ")]), 1)
        # Real subprocess: new ops must work headless with -I (no DISPLAY).
        script = str(Path(__file__).resolve().with_name("vein_actions.py"))
        env = dict(os.environ)
        for key in ("DISPLAY", "WAYLAND_DISPLAY", "VEIN_CANCEL_FILE"):
            env.pop(key, None)
        subdst = base / "subdst"
        subdst.mkdir()
        done = subprocess.run([sys.executable, "-I", script, "copy", str(src), str(subdst)],
                              capture_output=True, text=True, env=env, timeout=30)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("COPIED " + str(subdst / "src.txt"), done.stdout)
        done = subprocess.run([sys.executable, "-I", script, "copy", str(src), str(subdst)],
                              capture_output=True, text=True, env=env, timeout=30)
        self.assertEqual(done.returncode, 4, (done.stdout, done.stderr))
        self.assertIn("CONFLICT ", done.stdout)
        done = subprocess.run([sys.executable, "-I", script, "properties", str(src)],
                              capture_output=True, text=True, env=env, timeout=30)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("type=file", done.stdout)
        self.assertIn("filesystem=", done.stdout)
        done = subprocess.run([sys.executable, "-I", script, "search", str(base), "src", "--limit=1"],
                              capture_output=True, text=True, env=env, timeout=30)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(len([l for l in done.stdout.splitlines() if l.startswith("RESULT ")]), 1)
        done = subprocess.run([sys.executable, "-I", script, "copy"],
                              capture_output=True, text=True, env=env, timeout=30)
        self.assertEqual(done.returncode, 1)
        self.assertIn("ERROR ", done.stderr)
        flag = base / "flag"
        flag.write_text("1", encoding="utf-8")
        env["VEIN_CANCEL_FILE"] = str(flag)
        done = subprocess.run([sys.executable, "-I", script, "mkdir", str(base), "cancelada"],
                              capture_output=True, text=True, env=env, timeout=30)
        self.assertEqual(done.returncode, 2, (done.stdout, done.stderr))
        self.assertIn("CANCELLED", done.stderr)
        self.assertFalse((base / "cancelada").exists())


    def test_copy_and_move_folder_onto_same_name_ancestor_overwrite_rejected(self):
        base = self._fresh("ancestor-guard")
        outer = base / "outer"
        source = outer / "outer"
        source.mkdir(parents=True)
        (source / "inside.txt").write_text("dato importante", encoding="utf-8")
        (outer / "unrelated.txt").write_text("ajeno", encoding="utf-8")
        sibling = outer / "other.txt"
        sibling.write_text("otro", encoding="utf-8")
        out = io.StringIO()
        with self.assertRaises(ValueError):
            ui.copy_paths([str(source)], str(base), conflict="overwrite", out=out)
        with self.assertRaises(ValueError):
            ui.move_paths([str(source)], str(base), conflict="overwrite", out=out)
        with self.assertRaises(ValueError):
            ui.copy_paths([str(source), str(sibling)], str(base), conflict="overwrite", out=out)
        with self.assertRaises(ValueError):
            ui.move_paths([str(source), str(sibling)], str(base), conflict="overwrite", out=out)
        self.assertEqual(out.getvalue(), "")
        self.assertEqual((source / "inside.txt").read_text(encoding="utf-8"), "dato importante")
        self.assertEqual((outer / "unrelated.txt").read_text(encoding="utf-8"), "ajeno")
        self.assertEqual(sibling.read_text(encoding="utf-8"), "otro")
        self.assertFalse([p.name for p in base.iterdir() if p.name.startswith(".vein-")])
        self.assertFalse([p.name for p in outer.iterdir() if p.name.startswith(".vein-")])
        code, stdout, stderr = self._cli("copy", "--conflict=overwrite", str(source), str(base))
        self.assertEqual(code, 1)
        self.assertNotIn("COPIED", stdout)
        self.assertIn("ERROR", stderr)
        self.assertEqual((outer / "unrelated.txt").read_text(encoding="utf-8"), "ajeno")
        self.assertEqual((source / "inside.txt").read_text(encoding="utf-8"), "dato importante")
        # Same alias through a symlinked parent is also refused.
        link = base / "enlace_dir"
        link.symlink_to(outer, target_is_directory=True)
        with self.assertRaises(ValueError):
            ui.copy_paths([str(link / "outer")], str(outer), conflict="overwrite", out=out)
        self.assertEqual((outer / "unrelated.txt").read_text(encoding="utf-8"), "ajeno")

    def test_copy_overwrite_rejects_target_symlink_to_ancestor(self):
        base = self._fresh("symlink-ancestor")
        box = base / "box"
        source = box / "box"
        source.mkdir(parents=True)
        (source / "keep.txt").write_text("conservar", encoding="utf-8")
        (box / "unrelated.txt").write_text("ajeno", encoding="utf-8")
        other = base / "other"
        other.mkdir()
        alias = other / "box"
        alias.symlink_to(box, target_is_directory=True)
        with self.assertRaises(ValueError):
            ui.copy_paths([str(source)], str(other), conflict="overwrite", out=io.StringIO())
        with self.assertRaises(ValueError):
            ui.move_paths([str(source)], str(other), conflict="overwrite", out=io.StringIO())
        self.assertTrue(alias.is_symlink())
        self.assertEqual((box / "unrelated.txt").read_text(encoding="utf-8"), "ajeno")
        self.assertEqual((source / "keep.txt").read_text(encoding="utf-8"), "conservar")

    def test_cross_fs_move_keeps_source_when_changed_after_copy_same_size(self):
        base = self._fresh("move-race-after")
        src = base / "src"
        dst = base / "dst"
        src.mkdir()
        dst.mkdir()
        f = src / "data.bin"
        original = b"AAAA" * 64
        changed = b"BBBB" * 64
        f.write_bytes(original)
        os.utime(f, ns=(1_700_000_000_000_000_000, 1_700_000_000_000_000_000))
        before = f.stat()
        out = io.StringIO()
        orig_verify = ui._verify_node
        calls = {"n": 0}

        def racing(*args, **kwargs):
            result = orig_verify(*args, **kwargs)
            calls["n"] += 1
            if calls["n"] == 1:
                # Same size and same mtime as before, but different content:
                # only a content/identity check can detect this replacement.
                f.write_bytes(changed)
                os.utime(f, ns=(before.st_atime_ns, before.st_mtime_ns))
            return result

        with patch.object(ui, "_same_device", return_value=False), \
                patch.object(ui, "_verify_node", side_effect=racing):
            with self.assertRaises(ValueError):
                ui.move_paths([str(src)], str(dst), out=out)
        self.assertTrue(f.exists(), "the changed source must be preserved")
        self.assertEqual(f.read_bytes(), changed)
        self.assertEqual(len(f.read_bytes()), len(original))
        self.assertNotIn("MOVED", out.getvalue())
        self.assertEqual((dst / "src" / "data.bin").read_bytes(), original)
        self.assertFalse([p.name for p in dst.iterdir() if p.name.startswith(".vein-")])
        self.assertFalse([p.name for p in src.iterdir() if p.name.startswith(".vein-")])

    def test_cross_fs_move_aborts_if_source_changes_during_copy(self):
        base = self._fresh("move-race-during")
        src = base / "src"
        dst = base / "dst"
        src.mkdir()
        dst.mkdir()
        f = src / "data.bin"
        f.write_bytes(b"1111" * 32)
        out = io.StringIO()
        orig_copy = ui._copy_node

        def racing_copy(*args, **kwargs):
            orig_copy(*args, **kwargs)
            if args[1] == "data.bin":
                st = f.stat()
                f.write_bytes(b"2222" * 32)
                os.utime(f, ns=(st.st_atime_ns, st.st_mtime_ns))

        with patch.object(ui, "_same_device", return_value=False), \
                patch.object(ui, "_copy_node", side_effect=racing_copy):
            with self.assertRaises(ValueError):
                ui.move_paths([str(src)], str(dst), out=out)
        self.assertTrue(f.exists())
        self.assertEqual(f.read_bytes(), b"2222" * 32)
        self.assertFalse((dst / "src").exists())
        self.assertNotIn("MOVED", out.getvalue())
        self.assertFalse([p.name for p in dst.iterdir() if p.name.startswith(".vein-")])

    def test_recursive_delete_and_copy_refuse_mountpoints(self):
        base = self._fresh("mount-guard")
        tree = base / "tree"
        mnt = tree / "mnt"
        mnt.mkdir(parents=True)
        (mnt / "important.txt").write_text("no tocar", encoding="utf-8")
        fake = [(str(mnt), "ext4", "fake-source")]
        with patch.object(ui, "_read_mountinfo", return_value=fake):
            dst = base / "dst"
            dst.mkdir()
            with self.assertRaises(ValueError):
                ui.copy_paths([str(tree)], str(dst), out=io.StringIO())
            with self.assertRaises(ValueError):
                ui.move_paths([str(tree)], str(dst), out=io.StringIO())
            pfd = os.open(str(tree), os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
            try:
                with self.assertRaises(ValueError):
                    ui._remove_entry_at(pfd, "mnt")
            finally:
                os.close(pfd)
            with self.assertRaises(ValueError):
                ui._delete_path(str(tree))
        self.assertEqual((mnt / "important.txt").read_text(encoding="utf-8"), "no tocar")
        self.assertFalse((dst / "tree").exists())

    def test_overwrite_target_with_mountpoint_is_refused_before_changes(self):
        base = self._fresh("mount-target")
        src = base / "src"
        dst = base / "dst"
        src.mkdir()
        dst.mkdir()
        s = src / "box"
        s.mkdir()
        (s / "new.txt").write_text("nuevo", encoding="utf-8")
        target = dst / "box"
        mnt = target / "mnt"
        mnt.mkdir(parents=True)
        (mnt / "old.txt").write_text("viejo", encoding="utf-8")
        fake = [(str(mnt), "ext4", "fake-source")]
        with patch.object(ui, "_read_mountinfo", return_value=fake):
            with self.assertRaises(ValueError):
                ui.copy_paths([str(s)], str(dst), conflict="overwrite", out=io.StringIO())
            with self.assertRaises(ValueError):
                ui.move_paths([str(s)], str(dst), conflict="overwrite", out=io.StringIO())
        self.assertEqual((mnt / "old.txt").read_text(encoding="utf-8"), "viejo")
        self.assertEqual((s / "new.txt").read_text(encoding="utf-8"), "nuevo")
        self.assertFalse((target / "new.txt").exists())

    def test_copy_preserves_owner_directories_and_fsyncs_before_success(self):
        base = self._fresh("metadata-durable")
        src = base / "src"
        dst = base / "dst"
        src.mkdir()
        dst.mkdir()
        sub = src / "sub"
        sub.mkdir()
        f = sub / "file.txt"
        f.write_text("contenido", encoding="utf-8")
        os.chmod(sub, 0o750)
        os.chmod(f, 0o640)
        os.utime(f, ns=(1_650_000_000_123_456_789, 1_650_000_000_987_654_321))
        os.utime(sub, ns=(1_650_000_000_111_222_333, 1_650_000_000_444_555_666))
        out = io.StringIO()
        fsyncs = []
        real_fsync = os.fsync

        def counting_fsync(fd):
            fsyncs.append(fd)
            return real_fsync(fd)

        with patch.object(ui.os, "fsync", side_effect=counting_fsync):
            ui.copy_paths([str(src)], str(dst), out=out)
        copied = dst / "src"
        self.assertGreaterEqual(len(fsyncs), 3)
        self.assertEqual((copied / "sub" / "file.txt").stat().st_mtime_ns, 1_650_000_000_987_654_321)
        self.assertEqual((copied / "sub").stat().st_mtime_ns, 1_650_000_000_444_555_666)
        self.assertEqual(stat.S_IMODE((copied / "sub").stat().st_mode), 0o750)
        self.assertEqual(stat.S_IMODE((copied / "sub" / "file.txt").stat().st_mode), 0o640)
        self.assertEqual((copied / "sub" / "file.txt").stat().st_uid, f.stat().st_uid)
        self.assertEqual((copied / "sub" / "file.txt").stat().st_gid, f.stat().st_gid)
        self.assertIn("COPIED " + str(copied), out.getvalue().splitlines())

    def test_failed_fsync_never_reports_success_and_cleans_temp(self):
        base = self._fresh("fsync-failure")
        src = base / "src"
        dst = base / "dst"
        src.mkdir()
        dst.mkdir()
        (src / "a.txt").write_text("dato", encoding="utf-8")
        out = io.StringIO()
        with patch.object(ui, "_fsync_file", side_effect=ValueError("fallo de disco")):
            with self.assertRaises(ValueError):
                ui.copy_paths([str(src / "a.txt")], str(dst), out=out)
        self.assertNotIn("COPIED", out.getvalue())
        self.assertEqual([p.name for p in dst.iterdir()], [])
        self.assertTrue((src / "a.txt").exists())

    def test_stale_named_files_are_preserved_not_deleted_by_name_or_pid(self):
        base = self._fresh("stale-temps")
        dst = base / "dst"
        dst.mkdir()
        stale = dst / ".vein-copy-999999-deadbeef"
        stale.write_text("parcial", encoding="utf-8")
        foreign = dst / ".vein-move-1-ajeno"
        foreign.write_text("contenido ajeno", encoding="utf-8")
        live = dst / (".vein-copy-%d-live" % os.getpid())
        live.write_text("activo", encoding="utf-8")
        backup = dst / ".vein-backup-999999-deadbeef"
        backup.mkdir()
        (backup / "old.txt").write_text("anterior", encoding="utf-8")
        src = base / "src.txt"
        src.write_text("nuevo", encoding="utf-8")
        ui.copy_paths([str(src)], str(dst), out=io.StringIO())
        self.assertTrue(stale.exists(), "files matching temp names must never be auto-deleted")
        self.assertEqual(stale.read_text(encoding="utf-8"), "parcial")
        self.assertTrue(foreign.exists())
        self.assertEqual(foreign.read_text(encoding="utf-8"), "contenido ajeno")
        self.assertTrue(live.exists())
        self.assertTrue((backup / "old.txt").exists(), "backups must be kept for recovery")
        self.assertEqual((backup / "old.txt").read_text(encoding="utf-8"), "anterior")
        self.assertTrue((dst / "src.txt").exists())



    def test_copy_preserves_user_xattrs_when_supported(self):
        if not (hasattr(os, "setxattr") and hasattr(os, "getxattr")):
            self.skipTest("xattrs not supported")
        base = self._fresh("xattr-copy")
        src = base / "src"
        dst = base / "dst"
        src.mkdir()
        dst.mkdir()
        f = src / "f.txt"
        f.write_text("x", encoding="utf-8")
        try:
            os.setxattr(f, "user.vein_test", b"valor-xattr")
        except OSError:
            self.skipTest("user xattrs not supported on this filesystem")
        ui.copy_paths([str(f)], str(dst), out=io.StringIO())
        copied = dst / "f.txt"
        self.assertEqual(os.getxattr(copied, "user.vein_test"), b"valor-xattr")
        d = src / "d"
        d.mkdir()
        try:
            os.setxattr(d, "user.vein_dir", b"dir-xattr")
        except OSError:
            return
        ui.copy_paths([str(d)], str(dst), out=io.StringIO())
        self.assertEqual(os.getxattr(dst / "d", "user.vein_dir"), b"dir-xattr")

    def test_recursive_delete_error_is_not_swallowed(self):
        if os.geteuid() == 0:
            self.skipTest("root can read mode-000 directories")
        base = self._fresh("delete-error")
        parent = base / "parent"
        locked = parent / "locked"
        locked.mkdir(parents=True)
        (locked / "child.txt").write_text("no borrar", encoding="utf-8")
        os.chmod(locked, 0o000)
        pfd = os.open(str(parent), os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            with self.assertRaises(ValueError):
                ui._remove_entry_at(pfd, "locked")
        finally:
            os.close(pfd)
            os.chmod(locked, 0o700)
        self.assertTrue((locked / "child.txt").exists())


    def test_multi_source_partial_failure_reports_completed_and_omits_failed(self):
        base = self._fresh("partial-failure")
        src = base / "src"
        dst = base / "dst"
        src.mkdir()
        dst.mkdir()
        a = src / "a.txt"
        b = src / "b.txt"
        a.write_text("a", encoding="utf-8")
        b.write_text("b", encoding="utf-8")
        real = ui._fsync_file
        calls = {"n": 0}

        def failing_fsync(fd):
            calls["n"] += 1
            if calls["n"] >= 2:
                raise ValueError("fallo al sincronizar")
            return real(fd)

        out = io.StringIO()
        with patch.object(ui, "_fsync_file", side_effect=failing_fsync):
            with self.assertRaises(ValueError):
                ui.copy_paths([str(a), str(b)], str(dst), out=out)
        lines = out.getvalue().splitlines()
        self.assertIn("COPIED " + str(dst / "a.txt"), lines)
        self.assertFalse(any(line.startswith("COPIED " + str(dst / "b.txt")) for line in lines))
        self.assertTrue((dst / "a.txt").exists())
        self.assertFalse((dst / "b.txt").exists())


    def test_move_batch_duplicate_basenames_is_explicit_conflict_before_changes(self):
        base = self._fresh("batch-collision")
        a = base / "a"
        b = base / "b"
        dst = base / "dst"
        a.mkdir()
        b.mkdir()
        dst.mkdir()
        fa = a / "same.txt"
        fb = b / "same.txt"
        fa.write_text("desde A", encoding="utf-8")
        fb.write_text("desde B", encoding="utf-8")
        for policy in ("overwrite", "rename", "skip"):
            out = io.StringIO()
            with self.assertRaises(ui.ConflictError) as ctx:
                ui.move_paths([str(fa), str(fb)], str(dst), conflict=policy, out=out)
            self.assertEqual(ctx.exception.paths, [str(dst / "same.txt")])
            self.assertEqual(out.getvalue(), "")
            self.assertTrue(fa.exists() and fb.exists())
            self.assertFalse((dst / "same.txt").exists())
        with self.assertRaises(ui.ConflictError):
            ui.copy_paths([str(fa), str(fb)], str(dst), conflict="overwrite", out=io.StringIO())
        self.assertEqual(fa.read_text(encoding="utf-8"), "desde A")
        self.assertEqual(fb.read_text(encoding="utf-8"), "desde B")
        self.assertFalse((dst / "same.txt").exists())

    def test_partial_batch_real_cli_error_reports_first_and_keeps_second_source(self):
        if os.geteuid() == 0:
            self.skipTest("root can read mode-000 files")
        base = self._fresh("partial-cli")
        src = base / "src"
        dst = base / "dst"
        src.mkdir()
        dst.mkdir()
        a = src / "a.txt"
        b = src / "b.txt"
        a.write_text("a", encoding="utf-8")
        b.write_text("b", encoding="utf-8")
        os.chmod(b, 0o000)
        try:
            code, out, err = self._cli("copy", str(a), str(b), str(dst))
        finally:
            os.chmod(b, 0o600)
        self.assertEqual(code, 1)
        self.assertIn("COPIED " + str(dst / "a.txt"), out)
        self.assertNotIn("COPIED " + str(dst / "b.txt"), out)
        self.assertTrue((dst / "a.txt").exists())
        self.assertFalse((dst / "b.txt").exists())
        self.assertTrue(a.exists() and b.exists())
        self.assertIn("ERROR", err)

    def _real_cross_device_case(self, name):
        if not os.path.isdir("/dev/shm"):
            self.skipTest("/dev/shm unavailable")
        src_parent = Path(tempfile.mkdtemp(prefix="v061-src-", dir="/dev/shm"))
        dest_parent = Path(tempfile.mkdtemp(prefix="v061-dst-", dir="/tmp"))
        self.addCleanup(lambda: __import__("shutil").rmtree(src_parent, ignore_errors=True))
        self.addCleanup(lambda: __import__("shutil").rmtree(dest_parent, ignore_errors=True))
        if os.stat(src_parent).st_dev == os.stat(dest_parent).st_dev:
            self.skipTest("need two different filesystems")
        xdg = src_parent / "xdg"
        trash = xdg / "Trash"
        files = trash / "files"
        info = trash / "info"
        files.mkdir(parents=True)
        info.mkdir()
        item = files / name
        dest = dest_parent / name
        return src_parent, dest_parent, xdg, trash, files, info, item, dest

    def test_real_cross_device_restore_uses_verified_move_and_removes_info(self):
        src_parent, dest_parent, xdg, trash, files, info, item, dest = self._real_cross_device_case("carpeta")
        item.mkdir()
        (item / "a.txt").write_text("entre dispositivos", encoding="utf-8")
        os.chmod(item / "a.txt", 0o640)
        self._write_info(info, item.name, dest)
        env = dict(os.environ)
        env["XDG_DATA_HOME"] = str(xdg)
        with patch.dict(os.environ, env, clear=False), patch.object(ui, "notify") as notify:
            self.assertTrue(ui.perform("restore", str(item)))
            self.assertTrue(notify.called)
        self.assertFalse(item.exists())
        self.assertFalse((info / (item.name + ".trashinfo")).exists())
        self.assertEqual((dest / "a.txt").read_text(encoding="utf-8"), "entre dispositivos")
        self.assertEqual(stat.S_IMODE((dest / "a.txt").stat().st_mode), 0o640)

    def test_cross_device_restore_detects_concurrent_trash_change_and_preserves_it(self):
        src_parent, dest_parent, xdg, trash, files, info, item, dest = self._real_cross_device_case("race.txt")
        item.write_text("original", encoding="utf-8")
        before = item.stat()
        self._write_info(info, item.name, dest)
        env = dict(os.environ)
        env["XDG_DATA_HOME"] = str(xdg)
        real_delete = ui._delete_source_verified
        calls = {"n": 0}

        def racing_delete(src_fd, src_name, manifest):
            calls["n"] += 1
            # Simulate another process rewriting the trashed file after the
            # destination copy was already verified, same size and mtime.
            item.write_text("mutated!", encoding="utf-8")
            os.utime(item, ns=(before.st_atime_ns, before.st_mtime_ns))
            return real_delete(src_fd, src_name, manifest)

        with patch.dict(os.environ, env, clear=False), \
                patch.object(ui, "_delete_source_verified", side_effect=racing_delete), \
                patch.object(ui, "notify") as notify:
            with self.assertRaises(ValueError):
                ui.perform("restore", str(item))
            self.assertFalse(notify.called)
        self.assertEqual(calls["n"], 1)
        self.assertTrue(item.exists())
        self.assertEqual(item.read_text(encoding="utf-8"), "mutated!")
        self.assertTrue((info / (item.name + ".trashinfo")).exists())
        self.assertEqual(dest.read_text(encoding="utf-8"), "original")

    def test_cross_device_restore_cancel_after_copy_preserves_trash_and_info(self):
        src_parent, dest_parent, xdg, trash, files, info, item, dest = self._real_cross_device_case("cancel.txt")
        item.write_text("no perder", encoding="utf-8")
        self._write_info(info, item.name, dest)
        env = dict(os.environ)
        env["XDG_DATA_HOME"] = str(xdg)
        flag = src_parent / "cancel.flag"
        real_delete = ui._delete_source_verified

        def cancel_delete(src_fd, src_name, manifest):
            flag.write_text("1", encoding="utf-8")
            env2 = dict(os.environ)
            env2["VEIN_CANCEL_FILE"] = str(flag)
            with patch.dict(os.environ, env2, clear=False):
                return real_delete(src_fd, src_name, manifest)

        with patch.dict(os.environ, env, clear=False), \
                patch.object(ui, "_delete_source_verified", side_effect=cancel_delete), \
                patch.object(ui, "notify") as notify:
            with self.assertRaises(ui.CancelledError):
                ui._restore_one(str(item))
            self.assertFalse(notify.called)
        self.assertTrue(item.exists())
        self.assertEqual(item.read_text(encoding="utf-8"), "no perder")
        self.assertTrue((info / (item.name + ".trashinfo")).exists())
        self.assertEqual(dest.read_text(encoding="utf-8"), "no perder")



if __name__ == "__main__":
    main()
