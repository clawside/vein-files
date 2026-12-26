"""Diálogos de escritorio para Vein Files en Linux."""
import ctypes
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.parse
from gi.repository import Gio, GLib

ARCHIVE_EXTS = (".tar.gz", ".tar.xz", ".tar.bz2", ".tgz", ".txz", ".tbz2", ".zip", ".7z", ".rar", ".tar", ".gz", ".xz", ".bz2")
TAR_EXTS = (".tar.gz", ".tar.xz", ".tar.bz2", ".tgz", ".txz", ".tbz2", ".tar")
ISO_EXTS = (".iso", ".img")


def is_spanish():
    locale = (os.environ.get("LC_ALL") or os.environ.get("LC_MESSAGES")
              or os.environ.get("LANG") or "")
    return locale.lower().startswith("es")


def t(es, en):
    return es if is_spanish() else en


def is_archive(path):
    return path.lower().endswith(ARCHIVE_EXTS)


def is_iso(path):
    return path.lower().endswith(ISO_EXTS)


def is_appimage(path):
    return path.lower().endswith(".appimage")


def stem(path):
    name = os.path.basename(path)
    low = name.lower()
    for ext in sorted(ARCHIVE_EXTS, key=len, reverse=True):
        if low.endswith(ext):
            base = name[:-len(ext)]
            if base:
                return base
    return name


def unique_dir(base):
    dest = base
    n = 2
    while os.path.exists(dest):
        dest = "%s (%d)" % (base, n)
        n += 1
    return dest


USB_FSTYPES = ("ntfs", "ntfs3", "vfat", "fat", "fat32", "msdos", "exfat",
               "ext2", "ext3", "ext4", "btrfs", "xfs", "f2fs", "hfs", "hfsplus",
               "iso9660", "udf")


def usb_targets(text):
    """Return unmounted filesystems on removable/USB block devices from `lsblk -J`."""
    try:
        tree = json.loads(text)
    except (ValueError, TypeError):
        return []
    found = []

    def walk(node, removable):
        kids = node.get("children") or []
        usb = (removable or bool(node.get("rm")) or bool(node.get("hotplug"))
               or (node.get("tran") or "").lower() == "usb")
        if kids:
            for kid in kids:
                walk(kid, usb)
            return
        fstype = (node.get("fstype") or "").lower()
        if not usb or fstype not in USB_FSTYPES:
            return
        mounts = [m for m in (node.get("mountpoints") or []) if m]
        if mounts:
            return
        path = node.get("path") or ""
        if path.startswith("/dev/"):
            found.append((path, fstype, node.get("label") or ""))

    for node in tree.get("blockdevices") or []:
        walk(node, False)
    return found


def removable_targets():
    done = subprocess.run(
        ["lsblk", "-J", "-o", "NAME,PATH,TYPE,RM,TRAN,FSTYPE,LABEL,MOUNTPOINTS,HOTPLUG"],
        capture_output=True, text=True, errors="replace")
    if done.returncode != 0:
        return []
    return usb_targets(done.stdout)


def usb_mount(log=None):
    """Mount every unmounted filesystem on removable/USB drives with udisks2.

    Supports NTFS (ntfs-3g / ntfs3), FAT/FAT32 (vfat), exFAT and other
    udisks2 filesystems. Never formats or overwrites anything.
    """
    result = {"mounted": [], "errors": []}
    for device, fstype, label in removable_targets():
        try:
            done = subprocess.run(
                ["udisksctl", "mount", "-b", device, "--no-user-interaction"],
                capture_output=True, text=True, errors="replace")
        except OSError as exc:
            result["errors"].append((device, str(exc)))
            if log:
                log.write("%s: %s\n" % (device, exc))
            continue
        out = ((done.stdout or "") + (done.stderr or "")).strip()
        if done.returncode == 0:
            match = re.search(r"Mounted\s+\S+\s+at\s+(.+?)\s*$", out, re.MULTILINE)
            point = match.group(1).strip() if match else device
            result["mounted"].append(point)
            if log:
                log.write("mounted %s (%s %s) at %s\n" % (device, fstype, label, point))
        else:
            result["errors"].append((device, out or "udisksctl mount failed"))
            if log:
                log.write("error %s (%s): %s\n" % (device, fstype, out))
    return result


def notify(text, detail=""):
    dlg = Gtk.MessageDialog(message_type=Gtk.MessageType.INFO, buttons=Gtk.ButtonsType.CLOSE, text=text)
    if detail:
        dlg.format_secondary_text(detail)
    dlg.run()
    dlg.destroy()


def confirm(title, detail, action_label):
    dlg = Gtk.MessageDialog(message_type=Gtk.MessageType.QUESTION, text=title)
    if detail:
        dlg.format_secondary_text(detail)
    dlg.add_button(t("Cancelar", "Cancel"), Gtk.ResponseType.CANCEL)
    dlg.add_button(action_label, Gtk.ResponseType.OK)
    dlg.set_default_response(Gtk.ResponseType.CANCEL)
    accepted = dlg.run() == Gtk.ResponseType.OK
    dlg.destroy()
    return accepted


def extract_archive(path):
    if not is_archive(path):
        raise ValueError(t("Este archivo no es un formato de archivo compatible.",
                           "This file is not a supported archive format."))
    dest = unique_dir(os.path.join(os.path.dirname(path), stem(path)))
    if not confirm(t("¿Extraer este archivo?", "Extract this archive?"),
                   "%s\n→ %s" % (os.path.basename(path), dest),
                   t("Extraer", "Extract")):
        return False
    os.makedirs(dest, exist_ok=True)
    low = path.lower()
    if low.endswith(".zip"):
        cmd = ["unzip", "-q", "-o", path, "-d", dest]
    elif low.endswith(".rar"):
        cmd = ["unrar", "x", "-o+", "-inul", "-p-", path, dest + os.sep]
    elif low.endswith(TAR_EXTS):
        cmd = ["tar", "-xf", path, "-C", dest]
    else:
        cmd = ["7z", "x", "-y", "-bd", "-bso0", "-bsp0", "-o" + dest, path]
    try:
        done = subprocess.run(cmd, capture_output=True, text=True, errors="replace")
        if done.returncode != 0:
            detail = (done.stderr or done.stdout or "").strip().splitlines()[-4:]
            raise ValueError("\n".join(detail) or t("La herramienta de extracción falló.",
                                                     "The extraction tool failed."))
    except (OSError, subprocess.SubprocessError) as exc:
        raise ValueError(str(exc))
    notify(t("Archivo extraído", "Archive extracted"), dest)
    return True


def mount_iso(path):
    done = subprocess.run(["udisksctl", "loop-setup", "-f", path, "-r", "--no-user-interaction"],
                          capture_output=True, text=True, errors="replace")
    out = (done.stdout or "") + (done.stderr or "")
    match = re.search(r"(/dev/loop\d+)", out)
    if done.returncode != 0 or not match:
        raise ValueError(out.strip() or t("No se pudo configurar el dispositivo de bucle.",
                                          "Could not set up the loop device."))
    device = match.group(1)
    mounted = subprocess.run(["udisksctl", "mount", "-b", device, "--no-user-interaction"],
                             capture_output=True, text=True, errors="replace")
    mout = (mounted.stdout or "") + (mounted.stderr or "")
    if mounted.returncode != 0:
        raise ValueError(mout.strip() or t("No se pudo montar la imagen.", "Could not mount the image."))
    where = re.search(r"\bat\s+(.+?)\.?\s*$", mout, re.MULTILINE)
    point = where.group(1).strip() if where else device
    notify(t("Imagen montada", "Image mounted"), point)
    return True


def mount_appimage(path):
    if not os.access(path, os.X_OK):
        os.chmod(path, os.stat(path).st_mode | 0o111)
    log = tempfile.NamedTemporaryFile(prefix="vein-file-mount-", delete=False)
    proc = subprocess.Popen([path, "--appimage-mount"], stdin=subprocess.DEVNULL,
                            stdout=log, stderr=subprocess.DEVNULL, start_new_session=True)
    point = ""
    for _ in range(80):
        time.sleep(0.1)
        try:
            with open(log.name, "r", errors="replace") as fh:
                text = fh.read().strip()
        except OSError:
            text = ""
        if text:
            point = text.splitlines()[0].strip()
            break
        if proc.poll() is not None:
            break
    if not point or not os.path.isdir(point):
        raise ValueError(t("No se pudo montar el AppImage. Comprueba FUSE y que el archivo sea válido.",
                           "Could not mount the AppImage. Check FUSE and that the file is valid."))
    notify(t("AppImage montado", "AppImage mounted"), point)
    return True


def rename(path, name):
    if name in ("", ".", "..") or "/" in name or "\x00" in name:
        raise ValueError(t("Escribe un nombre válido sin barras.",
                           "Enter a valid name without slashes."))
    target = os.path.join(os.path.dirname(path), name)
    if path == target:
        return
    # RENAME_NOREPLACE impide sustituir incluso un enlace simbólico roto.
    fn = ctypes.CDLL(None, use_errno=True).renameat2
    fn.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint]
    if fn(-100, os.fsencode(path), -100, os.fsencode(target), 1):
        err = ctypes.get_errno()
        raise OSError(err, os.strerror(err), target)


def _trash_layout(path):
    path = path.rstrip("/")
    parent = os.path.dirname(path)
    if os.path.basename(parent) == "files":
        root = os.path.dirname(parent)
        return path, root
    if os.path.basename(path) == "files":
        return path, parent
    raise ValueError(t("Este elemento no está en la Papelera.",
                       "This item is not in the Trash."))


def _trash_info(path, root):
    return os.path.join(root, "info", os.path.basename(path.rstrip("/")) + ".trashinfo")


def trash_original(path):
    path, root = _trash_layout(path)
    info = _trash_info(path, root)
    try:
        with open(info, "r", encoding="utf-8", errors="replace") as fh:
            text = fh.read()
    except OSError:
        raise ValueError(t("Falta el metadato de la Papelera para este elemento.",
                           "Trash metadata is missing for this item."))
    for line in text.splitlines():
        if line.startswith("Path="):
            raw = line[5:].strip()
            return urllib.parse.unquote(raw)
    raise ValueError(t("El metadato de la Papelera no tiene una ruta original.",
                       "The Trash metadata has no original path."))


def _delete_path(path):
    if os.path.islink(path) or not os.path.isdir(path):
        os.unlink(path)
    else:
        shutil.rmtree(path)


def _restore_one(path):
    dest = trash_original(path)
    if not os.path.isabs(dest):
        raise ValueError(t("La ruta original de la Papelera no es válida.",
                           "The original Trash path is invalid."))
    if os.path.lexists(dest):
        raise ValueError(t("Ya existe un elemento en %s", "An item already exists at %s") % dest)
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    try:
        os.rename(path, dest)
    except OSError:
        shutil.move(path, dest)
    try:
        os.unlink(_trash_info(path, _trash_layout(path)[1]))
    except OSError:
        pass
    return dest


def restore_item(path):
    dest = _restore_one(path)
    notify(t("Elemento recuperado", "Item restored"), dest)
    return True


def delete_item(path):
    if not confirm(t("¿Eliminar definitivamente este elemento?",
                     "Delete this item permanently?"), path,
                   t("Eliminar definitivamente", "Delete permanently")):
        return False
    _, root = _trash_layout(path)
    _delete_path(path)
    try:
        os.unlink(_trash_info(path, root))
    except OSError:
        pass
    notify(t("Elemento eliminado", "Item deleted"), path)
    return True


def empty_trash(path):
    files, root = _trash_layout(path)
    try:
        entries = sorted(os.listdir(files))
    except OSError:
        entries = []
    if not entries:
        notify(t("La Papelera está vacía", "Trash is empty"))
        return False
    if not confirm(t("¿Vaciar la Papelera?", "Empty Trash?"),
                   t("Se eliminarán %d elementos permanentemente." % len(entries),
                     "%d items will be permanently deleted." % len(entries)),
                   t("Vaciar Papelera", "Empty Trash")):
        return False
    for name in entries:
        item = os.path.join(files, name)
        if os.path.lexists(item):
            _delete_path(item)
        try:
            os.unlink(os.path.join(root, "info", name + ".trashinfo"))
        except OSError:
            pass
    notify(t("Papelera vaciada", "Trash emptied"))
    return True


def restore_all(path):
    files, _root = _trash_layout(path)
    try:
        entries = sorted(os.listdir(files))
    except OSError:
        entries = []
    if not entries:
        notify(t("La Papelera está vacía", "Trash is empty"))
        return False
    if not confirm(t("¿Recuperar todos los elementos?", "Restore all items?"),
                   t("Se recuperarán %d elementos en sus ubicaciones originales." % len(entries),
                     "%d items will be restored to their original locations." % len(entries)),
                   t("Recuperar todo", "Restore all")):
        return False
    restored = 0
    errors = []
    for name in entries:
        item = os.path.join(files, name)
        try:
            _restore_one(item)
            restored += 1
        except (OSError, ValueError) as exc:
            errors.append("%s: %s" % (name, exc))
    detail = "\n".join(errors[-6:])
    if errors:
        notify(t("Recuperados %d de %d elementos" % (restored, len(entries)),
                 "Restored %d of %d items" % (restored, len(entries))), detail)
    else:
        notify(t("Elementos recuperados: %d" % restored, "Items restored: %d" % restored))
    return restored > 0


def perform(op, path):
    if not os.path.isabs(path) or not os.path.basename(path) or not os.path.lexists(path):
        raise ValueError(t("El elemento ya no está disponible.", "This item is no longer available."))
    item = Gio.File.new_for_path(path)
    if op == "open":
        try:
            return Gio.AppInfo.launch_default_for_uri(item.get_uri(), None)
        except GLib.Error:
            op = "choose"
    if op == "extract":
        return extract_archive(path)
    if op == "mount":
        if is_appimage(path):
            return mount_appimage(path)
        if is_iso(path):
            return mount_iso(path)
        raise ValueError(t("Solo se pueden montar imágenes ISO y AppImage.",
                           "Only ISO and AppImage images can be mounted."))
    if op == "edit":
        if not os.path.isfile(path):
            raise ValueError(t("Selecciona un archivo de texto.", "Select a text file."))
        mime = item.query_info("standard::content-type", Gio.FileQueryInfoFlags.NONE, None).get_content_type()
        if not Gio.content_type_is_a(mime, "text/plain"):
            raise ValueError(t("Para editar este formato, elige Abrir con…",
                               "To edit this format, choose Open with…"))
        editor = Gio.AppInfo.get_default_for_type("text/plain", False)
        if not editor:
            raise ValueError(t("No hay editor predeterminado. Usa Abrir con…",
                               "There is no default editor. Use Open with…"))
        return editor.launch([item], None)
    if op == "choose":
        dlg = Gtk.AppChooserDialog.new(None, Gtk.DialogFlags.MODAL, item)
        dlg.get_widget().set_show_all(True)
        if dlg.run() != Gtk.ResponseType.OK:
            return False
        app = dlg.get_app_info()
        return app is not None and app.launch([item], None)
    if op == "rename":
        dlg = Gtk.Dialog(title=t("Renombrar · Vein Files", "Rename · Vein Files"))
        dlg.add_button(t("Cancelar", "Cancel"), Gtk.ResponseType.CANCEL)
        dlg.add_button(t("Renombrar", "Rename"), Gtk.ResponseType.OK)
        dlg.set_default_response(Gtk.ResponseType.OK)
        entry = Gtk.Entry(text=os.path.basename(path), width_chars=38, activates_default=True)
        dlg.get_content_area().pack_start(entry, True, True, 12)
        dlg.show_all()
        entry.select_region(0, -1)
        if dlg.run() != Gtk.ResponseType.OK:
            return False
        rename(path, entry.get_text())
        return True
    if op == "trash":
        if not confirm(t("¿Enviar este elemento a la Papelera?", "Move this item to the Trash?"),
                       path, t("Enviar a la Papelera", "Move to Trash")):
            return False
        return item.trash(None)
    if op == "restore":
        return restore_item(path)
    if op == "delete":
        return delete_item(path)
    if op == "empty-trash":
        return empty_trash(path)
    if op == "restore-all":
        return restore_all(path)
    raise ValueError(t("Acción desconocida.", "Unknown action."))


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "usb-mount":
        outcome = usb_mount()
        for point in outcome["mounted"]:
            print("mounted\t" + point)
        for device, message in outcome["errors"]:
            print("error\t%s\t%s" % (device, message), file=sys.stderr)
        sys.exit(2 if outcome["errors"] else 0)
    import gi
    gi.require_version("Gtk", "3.0")
    from gi.repository import Gtk
    if not Gtk.init_check()[0]:
        sys.exit(1)
    try:
        sys.exit(0 if perform(*sys.argv[1:]) else 2)
    except (GLib.Error, OSError, ValueError) as exc:
        dlg = Gtk.MessageDialog(message_type=Gtk.MessageType.ERROR, buttons=Gtk.ButtonsType.CLOSE,
                                text=t("No se completó la acción", "The action was not completed"))
        dlg.format_secondary_text(str(exc))
        dlg.run()
        sys.exit(2)
