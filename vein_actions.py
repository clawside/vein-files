"""Diálogos de escritorio para Vein Files en Linux."""
import ctypes
import ipaddress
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

Gtk = None


def _gtk():
    global Gtk
    if Gtk is None:
        import gi
        gi.require_version("Gtk", "3.0")
        from gi.repository import Gtk as _Gtk
        Gtk = _Gtk
    return Gtk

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



NET_SCHEMES = {
    "smb": "SMB", "sftp": "SFTP", "ftp": "FTP", "dav": "WebDAV",
    "davs": "WebDAV HTTPS", "nfs": "NFS", "afp": "AFP",
}


def _config_dir():
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config")
    return os.path.join(base, "vein-files")


def _run_quiet(argv, timeout=4):
    try:
        done = subprocess.run(argv, capture_output=True, text=True, errors="replace", timeout=timeout)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return done.stdout or ""


def _uri_label(uri, label=""):
    if label:
        return label
    match = re.match(r"^([a-zA-Z0-9+.-]+)://(?:[^@/]+@)?([^/?#]+)(/[^?#]*)?", uri)
    if not match:
        return uri
    scheme, host, path = match.group(1).lower(), match.group(2), (match.group(3) or "").rstrip("/")
    return "%s%s (%s)" % (host, path, NET_SCHEMES.get(scheme, scheme.upper()))


def _net_sources():
    """Configured SMB host names and explicit URIs from env and network.conf."""
    hosts = []
    uris = []
    discover = None
    env_hosts = os.environ.get("VEIN_NET_HOSTS") or ""
    for item in re.split(r"[,;\n]", env_hosts):
        item = item.strip()
        if item:
            hosts.append(item)
    env_uris = os.environ.get("VEIN_NET_URIS") or ""
    for item in re.split(r"[,;\n]", env_uris):
        item = item.strip()
        if not item:
            continue
        uri, _, label = item.partition("|")
        uris.append((uri.strip(), label.strip()))
    cfg = os.path.join(_config_dir(), "network.conf")
    try:
        with open(cfg, "r", encoding="utf-8", errors="replace") as fh:
            lines = fh.read().splitlines()
    except OSError:
        lines = []
    for raw in lines:
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key, value = key.strip().lower(), value.strip()
        if not value:
            continue
        if key == "host":
            hosts.append(value)
        elif key == "discover":
            discover = value.strip().lower() not in ("0", "no", "false", "off")
        elif key == "uri":
            uri, _, label = value.partition("|")
            uris.append((uri.strip(), label.strip()))
        elif key in NET_SCHEMES:
            if "://" in value:
                uri, _, label = value.partition("|")
                uris.append((uri.strip(), label.strip()))
            elif key == "smb":
                hosts.append(value)
            else:
                uri, _, label = value.partition("|")
                uris.append((key + "://" + uri.strip(), label.strip()))
    env_discover = os.environ.get("VEIN_NET_DISCOVER")
    if env_discover is not None:
        discover = env_discover.strip().lower() not in ("", "0", "no", "false", "off")
    if discover is None:
        discover = not (hosts or uris)
    return hosts, uris, discover


def _broadcast_addresses():
    out = _run_quiet(["ip", "-4", "-o", "addr", "show", "scope", "global"], 2)
    found = []
    for line in out.splitlines():
        parts = line.split()
        if "inet" not in parts:
            continue
        addr = parts[parts.index("inet") + 1]
        try:
            iface = ipaddress.IPv4Interface(addr)
        except ValueError:
            continue
        if iface.ip.is_loopback:
            continue
        bcast = str(iface.network.broadcast_address)
        if bcast not in found:
            found.append(bcast)
    if "255.255.255.255" not in found:
        found.append("255.255.255.255")
    return found


def _netbios_name(ip):
    out = _run_quiet(["nmblookup", "-A", ip], 3)
    for line in out.splitlines():
        if "<00>" in line and "<ACTIVE>" in line:
            words = line.replace("\t", " ").split()
            if words and words[0] not in ("..__MSBROWSE__.", "WORKGROUP"):
                return words[0]
    return ""


def _smb_shares(host):
    out = _run_quiet(["smbclient", "-L", "//" + host, "-N", "-g"], 4)
    shares = []
    for line in out.splitlines():
        parts = line.split("|")
        if len(parts) >= 2 and parts[0].strip().lower() == "disk":
            name = parts[1].strip()
            if name and name.upper() not in ("IPC$", "PRINT$"):
                shares.append(name)
    return shares


def _discovered_hosts():
    hosts = []  # (label target, ip hint)
    seen = set()

    def add_host(name, ip=""):
        key = (name or ip).lower()
        if key and key not in seen:
            seen.add(key)
            hosts.append((name or ip, ip))

    for bcast in _broadcast_addresses():
        out = _run_quiet(["nmblookup", "-B", bcast, "*"], 3)
        for line in out.splitlines():
            match = re.match(r"^\s*(\d{1,3}(?:\.\d{1,3}){3})\s", line)
            if not match:
                continue
            ip = match.group(1)
            if ip in seen:
                continue
            add_host(_netbios_name(ip), ip)
    return hosts


def _avahi_services():
    out = _run_quiet(["timeout", "0.8", "avahi-browse", "-rpt", "-at"], 2)
    smb_hosts = []
    entries = []
    for line in out.splitlines():
        if not line.startswith("="):
            continue
        parts = line.split(";")
        if len(parts) < 9 or parts[2] != "IPv4":
            continue
        host = parts[6].rstrip(".").removesuffix(".local")
        stype = parts[4]
        port = parts[8]
        if not host:
            continue
        if stype == "_smb._tcp":
            smb_hosts.append(host)
        elif stype == "_sftp-ssh._tcp":
            uri = "sftp://" + host + (":" + port if port not in ("", "22") else "") + "/"
            entries.append((uri, host + " (SFTP)"))
        elif stype == "_ftp._tcp":
            uri = "ftp://" + host + (":" + port if port not in ("", "21") else "") + "/"
            entries.append((uri, host + " (FTP)"))
        elif stype in ("_webdav._tcp", "_webdavs._tcp"):
            scheme = "dav" if stype == "_webdav._tcp" else "davs"
            uri = scheme + "://" + host + (":" + port if port not in ("", "80", "443") else "") + "/"
            entries.append((uri, host + " (" + NET_SCHEMES[scheme] + ")"))
    return smb_hosts, entries


def _network_mounts():
    runtime = os.environ.get("XDG_RUNTIME_DIR") or ("/run/user/%d" % os.getuid())
    gvfs = os.path.join(runtime, "gvfs")
    prefixes = ("smb-share:", "sftp:", "ftp:", "dav:", "davs:", "afp:", "nfs:", "network:")
    try:
        names = os.listdir(gvfs)
    except OSError:
        return []
    return [name for name in names if name.startswith(prefixes)]


def net_entries():
    """Discover network hosts/share shortcuts: config/env, NetBIOS/SMB, Avahi.

    Once any network share is mounted, the shortcuts and Connect entry are hidden;
    the mounted share is reachable from the Network place itself.
    """
    if _network_mounts():
        return []
    hosts, uris, discover = _net_sources()
    avahi_smb, avahi_uris = [], []
    if discover:
        avahi_smb, avahi_uris = _avahi_services()
        for item in _discovered_hosts():
            hosts.append(item[0])
        hosts.extend(avahi_smb)
    out = []
    seen = set()

    def add(uri, label):
        uri = uri.strip()
        if not uri or uri.lower() in seen:
            return
        seen.add(uri.lower())
        out.append((uri, _uri_label(uri, label)))

    for host in hosts:
        host = host.strip()
        if not host:
            continue
        for share in _smb_shares(host):
            add("smb://" + host + "/" + share, "%s · %s (SMB)" % (host, share))
    for uri, label in uris:
        add(uri, label)
    for uri, label in avahi_uris:
        add(uri, label)
    return out


def _ask_network_login(message, default_user, default_domain):
    _gtk()
    dlg = Gtk.Dialog(title=t("Credenciales de red", "Network credentials"))
    dlg.add_button(t("Cancelar", "Cancel"), Gtk.ResponseType.CANCEL)
    dlg.add_button(t("Conectar", "Connect"), Gtk.ResponseType.OK)
    dlg.set_default_response(Gtk.ResponseType.OK)
    grid = Gtk.Grid(column_spacing=10, row_spacing=8, margin=12)
    user_entry = Gtk.Entry(text=default_user or "", width_chars=28)
    domain_entry = Gtk.Entry(text=default_domain or "", width_chars=28)
    pass_entry = Gtk.Entry(visibility=False, width_chars=28)
    pass_entry.set_activates_default(True)
    grid.attach(Gtk.Label(label=t("Usuario", "User")), 0, 0, 1, 1)
    grid.attach(user_entry, 1, 0, 1, 1)
    grid.attach(Gtk.Label(label=t("Dominio", "Domain")), 0, 1, 1, 1)
    grid.attach(domain_entry, 1, 1, 1, 1)
    grid.attach(Gtk.Label(label=t("Contraseña", "Password")), 0, 2, 1, 1)
    grid.attach(pass_entry, 1, 2, 1, 1)
    if message:
        hint = Gtk.Label(label=message)
        hint.set_line_wrap(True)
        hint.set_max_width_chars(48)
        grid.attach(hint, 0, 3, 2, 1)
    dlg.get_content_area().add(grid)
    dlg.show_all()
    ok = dlg.run() == Gtk.ResponseType.OK
    data = (user_entry.get_text(), pass_entry.get_text(), domain_entry.get_text())
    dlg.destroy()
    return data if ok else None


def mount_network_uri(uri, username="", password=None, domain=""):
    if not re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*://", uri or ""):
        raise ValueError(t("La dirección de red no es válida.", "The network address is invalid."))
    file = Gio.File.new_for_uri(uri)
    try:
        if file.find_enclosing_mount(None) is not None:
            return True
    except GLib.Error:
        pass
    op = Gio.MountOperation()
    supplied = {"user": username, "password": password, "domain": domain, "cancelled": False}

    def ask_password(op_, message, default_user, default_domain, flags):
        if supplied["user"] != "" and supplied["password"] is not None:
            op_.set_username(supplied["user"])
            op_.set_password(supplied["password"])
            if supplied["domain"]:
                op_.set_domain(supplied["domain"])
            op_.reply(Gio.MountOperationResult.HANDLED)
            return
        login = _ask_network_login(message, supplied["user"] or default_user, supplied["domain"] or default_domain)
        if login is None:
            supplied["cancelled"] = True
            op_.reply(Gio.MountOperationResult.ABORTED)
            return
        user, secret, dom = login
        op_.set_username(user)
        op_.set_password(secret)
        if dom:
            op_.set_domain(dom)
        supplied["user"], supplied["password"], supplied["domain"] = user, secret, dom
        op_.reply(Gio.MountOperationResult.HANDLED)

    op.connect("ask-password", ask_password)
    for sig in ("ask-username", "ask-domain"):
        try:
            op.connect(sig, lambda op_, *args, _sig=sig: None)
        except TypeError:
            pass

    if username:
        op.set_username(username)
    if domain:
        op.set_domain(domain)
    if password is not None:
        op.set_password(password)
    loop = GLib.MainLoop()
    state = {"ok": False, "error": ""}

    def done(f, result):
        try:
            f.mount_enclosing_volume_finish(result)
            state["ok"] = True
        except GLib.Error as exc:
            msg = exc.message or ""
            low = msg.lower()
            if "already mounted" in low or "ya está montada" in low or "already mounted" in low:
                state["ok"] = True
            elif "cancel" in low or "cancelad" in low:
                supplied["cancelled"] = True
            else:
                state["error"] = msg
        loop.quit()

    file.mount_enclosing_volume(Gio.MountMountFlags.NONE, op, None, done)
    loop.run()
    if supplied["cancelled"]:
        return False
    if not state["ok"]:
        raise ValueError(state["error"] or t("No se pudo conectar al recurso de red.",
                                             "Could not connect to the network resource."))
    return True


def network_dialog():
    _gtk()
    dlg = Gtk.Dialog(title=t("Conectar a la red · Vein Files", "Connect to network · Vein Files"))
    dlg.add_button(t("Cancelar", "Cancel"), Gtk.ResponseType.CANCEL)
    dlg.add_button(t("Conectar", "Connect"), Gtk.ResponseType.OK)
    dlg.set_default_response(Gtk.ResponseType.OK)
    grid = Gtk.Grid(column_spacing=10, row_spacing=8, margin=12)
    proto = Gtk.ComboBoxText()
    for scheme, name in (("smb", "SMB / Samba"), ("sftp", "SFTP / SSH"), ("ftp", "FTP"),
                         ("dav", "WebDAV"), ("davs", "WebDAV HTTPS"), ("afp", "AFP"),
                         ("nfs", "NFS (needs gvfs-nfs)")):
        proto.append(scheme, "%s (%s://)" % (name, scheme))
    proto.set_active_id("smb")
    host = Gtk.Entry(placeholder_text="DESK", width_chars=30)
    share = Gtk.Entry(placeholder_text=t("datos (SMB) o ruta", "share (SMB) or path"), width_chars=30)
    user = Gtk.Entry(width_chars=30)
    domain = Gtk.Entry(width_chars=30)
    password = Gtk.Entry(visibility=False, width_chars=30)
    password.set_activates_default(True)
    rows = [
        (t("Protocolo", "Protocol"), proto),
        (t("Servidor", "Server"), host),
        (t("Recurso / ruta", "Share / path"), share),
        (t("Usuario", "User"), user),
        (t("Dominio", "Domain"), domain),
        (t("Contraseña", "Password"), password),
    ]
    for row, (name, widget) in enumerate(rows):
        grid.attach(Gtk.Label(label=name), 0, row, 1, 1)
        grid.attach(widget, 1, row, 1, 1)
    dlg.get_content_area().add(grid)
    dlg.show_all()
    if dlg.run() != Gtk.ResponseType.OK:
        dlg.destroy()
        return False
    scheme = proto.get_active_id() or "smb"
    hostname = host.get_text().strip()
    path = share.get_text().strip().lstrip("/")
    username = user.get_text().strip()
    dom = domain.get_text().strip()
    secret = password.get_text()
    dlg.destroy()
    if not hostname:
        raise ValueError(t("Escribe un servidor.", "Enter a server."))
    if scheme == "smb" and not path:
        raise ValueError(t("Escribe el recurso compartido, por ejemplo datos.",
                           "Enter the share name, for example datos."))
    authority = (username + "@" if username else "") + hostname
    uri = scheme + "://" + authority + ("/" + path if path else "/")
    return mount_network_uri(uri, username=username, password=(secret if secret else None), domain=dom)


def network_action(uri):
    if uri == "@connect":
        return network_dialog()
    return mount_network_uri(uri)

def notify(text, detail=""):
    _gtk()
    dlg = Gtk.MessageDialog(message_type=Gtk.MessageType.INFO, buttons=Gtk.ButtonsType.CLOSE, text=text)
    if detail:
        dlg.format_secondary_text(detail)
    dlg.run()
    dlg.destroy()


def confirm(title, detail, action_label):
    _gtk()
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
    _gtk()
    if op == "network":
        return network_action(path)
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
    if len(sys.argv) > 1 and sys.argv[1] == "net-list":
        for uri, label in net_entries():
            print(uri + "\t" + label)
        sys.exit(0)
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
