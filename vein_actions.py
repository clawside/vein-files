"""Diálogos de escritorio para Vein Files en Linux."""
import ctypes
import datetime
import errno
import grp
import hashlib
import ipaddress
import json
import os
import pwd
import re
import secrets
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.parse
import zipfile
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

# Safety limits. They are module constants so regression tests can lower
# them without having to create gigabyte fixtures.
MAX_TRASH_INFO_BYTES = 64 * 1024
MAX_ARCHIVE_FILES = 20000
MAX_ARCHIVE_BYTES = 4 * 1024 * 1024 * 1024
MAX_ARCHIVE_RATIO = 1000
EXTRACT_TIMEOUT = 120
MOUNT_TIMEOUT = 25
NETWORK_MOUNT_TIMEOUT = 20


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
    try:
        done = subprocess.run(
            ["lsblk", "-J", "-o", "NAME,PATH,TYPE,RM,TRAN,FSTYPE,LABEL,MOUNTPOINTS,HOTPLUG"],
            stdin=subprocess.DEVNULL, capture_output=True, text=True, errors="replace", timeout=10)
    except (OSError, subprocess.SubprocessError):
        return []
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
                stdin=subprocess.DEVNULL, capture_output=True, text=True, errors="replace",
                timeout=20)
        except (OSError, subprocess.SubprocessError) as exc:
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
    state = {"ok": False, "error": "", "finished": False, "timeout": False}

    def done(f, result):
        if state["finished"]:
            return
        state["finished"] = True
        if state["timeout"]:
            loop.quit()
            return
        try:
            f.mount_enclosing_volume_finish(result)
            state["ok"] = True
        except GLib.Error as exc:
            msg = exc.message or ""
            low = msg.lower()
            if "already mounted" in low or "ya está montada" in low:
                state["ok"] = True
            elif "cancel" in low or "cancelad" in low:
                supplied["cancelled"] = True
            else:
                state["error"] = msg
        loop.quit()

    def on_timeout():
        if not state["finished"]:
            state["timeout"] = True
            state["finished"] = True
            state["error"] = t("La conexión de red tardó demasiado.",
                               "The network connection timed out.")
            loop.quit()
        return False

    source = GLib.timeout_add_seconds(NETWORK_MOUNT_TIMEOUT, on_timeout)
    file.mount_enclosing_volume(Gio.MountMountFlags.NONE, op, None, done)
    loop.run()
    if not state["timeout"]:
        try:
            GLib.source_remove(source)
        except Exception:
            pass
    if state["timeout"]:
        raise ValueError(state["error"])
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


def _open_regular_fd(path):
    if not isinstance(path, str) or not path or "\x00" in path or not os.path.isabs(path):
        raise ValueError(t("La ruta del archivo no es válida.", "The file path is invalid."))
    try:
        fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0))
    except OSError as exc:
        raise ValueError(t("Selecciona un archivo regular, no un enlace simbólico.",
                           "Select a regular file, not a symbolic link.")) from exc
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode):
            raise ValueError(t("Selecciona un archivo regular.", "Select a regular file."))
        return fd, st
    except Exception:
        os.close(fd)
        raise


def _validate_archive_name(name):
    if not isinstance(name, str) or not name or "\x00" in name or "\\" in name:
        raise ValueError(t("El archivo contiene una ruta no válida.",
                           "The archive contains an invalid path."))
    if name.startswith("/") or re.match(r"^[A-Za-z]:", name):
        raise ValueError(t("El archivo contiene una ruta absoluta.",
                           "The archive contains an absolute path."))
    body = name[:-1] if name.endswith("/") else name
    if not body:
        raise ValueError(t("El archivo contiene una ruta no válida.",
                           "The archive contains an invalid path."))
    parts = []
    for part in body.split("/"):
        if part in ("", ".."):
            raise ValueError(t("El archivo contiene una ruta que intenta salir del destino.",
                               "The archive contains a path traversal entry."))
        if part == ".":
            continue  # common benign prefix such as ./file in tar archives
        parts.append(part)
    if not parts:
        raise ValueError(t("El archivo contiene una ruta no válida.",
                           "The archive contains an invalid path."))
    return "/".join(parts)

def _check_archive_limits(count, total, archive_size):
    if count > MAX_ARCHIVE_FILES:
        raise ValueError(t("El archivo contiene demasiados elementos.",
                           "The archive contains too many entries."))
    if total > MAX_ARCHIVE_BYTES:
        raise ValueError(t("El archivo descomprimido es demasiado grande.",
                           "The decompressed archive is too large."))
    if archive_size > 0 and total > archive_size * MAX_ARCHIVE_RATIO:
        raise ValueError(t("El archivo tiene una proporción de compresión insegura.",
                           "The archive has an unsafe compression ratio."))


def _validate_zip(zf, archive_size):
    infos = zf.infolist()
    if len(infos) > MAX_ARCHIVE_FILES:
        raise ValueError(t("El archivo contiene demasiados elementos.",
                           "The archive contains too many entries."))
    accepted = []
    seen = set()
    total = 0
    for info in infos:
        body = _validate_archive_name(info.filename)
        if body in seen:
            raise ValueError(t("El archivo contiene una entrada duplicada: %s", "The archive contains a duplicate entry: %s") % body)
        seen.add(body)
        if info.flag_bits & 0x1:
            raise ValueError(t("El archivo contiene una entrada cifrada.",
                               "The archive contains an encrypted entry."))
        mode = (info.external_attr >> 16) & 0xFFFF
        ftype = stat.S_IFMT(mode)
        if ftype not in (0, stat.S_IFREG, stat.S_IFDIR):
            raise ValueError(t("El archivo contiene enlaces o archivos especiales.",
                               "The archive contains links or special files."))
        if info.is_dir():
            if ftype == stat.S_IFREG:
                raise ValueError(t("El archivo contiene un tipo de entrada no válido.",
                                   "The archive contains an invalid entry type."))
            accepted.append((info, body, True))
            continue
        if ftype == stat.S_IFDIR:
            raise ValueError(t("El archivo contiene un tipo de entrada no válido.",
                               "The archive contains an invalid entry type."))
        size = info.file_size
        if size < 0:
            raise ValueError(t("El archivo contiene un tamaño no válido.",
                               "The archive contains an invalid size."))
        total += size
        _check_archive_limits(len(accepted) + 1, total, archive_size)
        accepted.append((info, body, False))
    return accepted, total


def _write_all(fd, data):
    view = memoryview(data)
    while view:
        written = os.write(fd, view)
        if written <= 0:
            raise OSError(t("No se pudo escribir el archivo extraído.",
                            "Could not write the extracted file."))
        view = view[written:]


def _extract_zip_fd(fd, dest, archive_size):
    os.lseek(fd, 0, os.SEEK_SET)
    stream = os.fdopen(os.dup(fd), "rb")
    try:
        zf = zipfile.ZipFile(stream)
        try:
            accepted, _declared = _validate_zip(zf, archive_size)
            written = 0
            for info, body, is_dir in accepted:
                out = os.path.join(dest, *body.split("/"))
                if is_dir:
                    os.makedirs(out, mode=0o700, exist_ok=True)
                    continue
                os.makedirs(os.path.dirname(out), exist_ok=True)
                flags = (os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0)
                         | getattr(os, "O_CLOEXEC", 0))
                out_fd = os.open(out, flags, 0o600)
                try:
                    with zf.open(info, "r") as src:
                        while True:
                            chunk = src.read(1024 * 1024)
                            if not chunk:
                                break
                            written += len(chunk)
                            _check_archive_limits(len(accepted), written, archive_size)
                            _write_all(out_fd, chunk)
                    mode = ((info.external_attr >> 16) & 0o777) or 0o644
                    os.fchmod(out_fd, mode)
                finally:
                    os.close(out_fd)
        finally:
            zf.close()
    finally:
        stream.close()


def _validate_tar(tf, archive_size):
    accepted = []
    seen = set()
    total = 0
    count = 0
    for member in tf:
        body = _validate_archive_name(member.name)
        if body in seen:
            raise ValueError(t("El archivo contiene una entrada duplicada: %s", "The archive contains a duplicate entry: %s") % body)
        seen.add(body)
        if (member.issym() or member.islnk() or member.ischr() or member.isblk()
                or member.isfifo() or member.isdev() or getattr(member, "issparse", lambda: False)()):
            raise ValueError(t("El archivo contiene enlaces o archivos especiales.",
                               "The archive contains links or special files."))
        if not (member.isfile() or member.isdir()):
            raise ValueError(t("El archivo contiene un tipo de entrada no válido.",
                               "The archive contains an invalid entry type."))
        if member.isdir():
            accepted.append((member, body, True))
            continue
        if member.size < 0:
            raise ValueError(t("El archivo contiene un tamaño no válido.",
                               "The archive contains an invalid size."))
        total += member.size
        count += 1
        _check_archive_limits(count, total, archive_size)
        accepted.append((member, body, False))
    return accepted, total


def _extract_tar_fd(fd, dest, archive_size):
    # First pass validates every entry from one descriptor.
    os.lseek(fd, 0, os.SEEK_SET)
    stream = os.fdopen(os.dup(fd), "rb")
    try:
        tf = tarfile.open(fileobj=stream, mode="r:*")
        try:
            _validate_tar(tf, archive_size)
        finally:
            tf.close()
    finally:
        stream.close()
    # Second pass extracts and re-validates every member.
    os.lseek(fd, 0, os.SEEK_SET)
    stream = os.fdopen(os.dup(fd), "rb")
    try:
        tf = tarfile.open(fileobj=stream, mode="r:*")
        try:
            seen = set()
            files_written = 0
            written = 0
            for member in tf:
                body = _validate_archive_name(member.name)
                if body in seen:
                    raise ValueError(t("El archivo contiene una entrada duplicada: %s",
                                       "The archive contains a duplicate entry: %s") % body)
                seen.add(body)
                if (member.issym() or member.islnk() or member.ischr() or member.isblk()
                        or member.isfifo() or member.isdev()
                        or getattr(member, "issparse", lambda: False)()):
                    raise ValueError(t("El archivo contiene enlaces o archivos especiales.",
                                       "The archive contains links or special files."))
                out = os.path.join(dest, *body.split("/"))
                if member.isdir():
                    os.makedirs(out, mode=0o700, exist_ok=True)
                    continue
                if not member.isfile():
                    raise ValueError(t("El archivo contiene un tipo de entrada no válido.",
                                       "The archive contains an invalid entry type."))
                os.makedirs(os.path.dirname(out), exist_ok=True)
                flags = (os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0)
                         | getattr(os, "O_CLOEXEC", 0))
                out_fd = os.open(out, flags, 0o600)
                try:
                    src = tf.extractfile(member)
                    if src is None:
                        raise ValueError(t("No se pudo leer una entrada del archivo.",
                                           "Could not read an archive entry."))
                    with src:
                        while True:
                            chunk = src.read(1024 * 1024)
                            if not chunk:
                                break
                            written += len(chunk)
                            _check_archive_limits(files_written + 1, written, archive_size)
                            _write_all(out_fd, chunk)
                    files_written += 1
                    _check_archive_limits(files_written, written, archive_size)
                    mode = stat.S_IMODE(member.mode) & 0o777
                    os.fchmod(out_fd, mode or 0o644)
                finally:
                    os.close(out_fd)
        finally:
            tf.close()
    finally:
        stream.close()


def _run_7z(args, fd, timeout):
    try:
        os.lseek(fd, 0, os.SEEK_SET)
    except OSError:
        pass
    archive_arg = "/proc/self/fd/%d" % fd
    cmd = ["7z"] + args + [archive_arg]
    try:
        done = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                              errors="replace", timeout=timeout, pass_fds=(fd,))
    except FileNotFoundError as exc:
        raise ValueError(t("Falta la herramienta 7z para este formato.",
                           "The 7z tool is required for this format.")) from exc
    except subprocess.TimeoutExpired as exc:
        raise ValueError(t("La operación con el archivo tardó demasiado.",
                           "The archive operation timed out.")) from exc
    except OSError as exc:
        raise ValueError(str(exc)) from exc
    return done


def _parse_7z_listing(stdout):
    entries = []
    in_entries = False
    current = None
    for raw in stdout.splitlines():
        line = raw.rstrip("\r")
        if line.startswith("----------"):
            in_entries = True
            continue
        if not in_entries:
            continue
        if line.startswith("Path = "):
            if current is not None:
                entries.append(current)
                if len(entries) > MAX_ARCHIVE_FILES:
                    raise ValueError(t("El archivo contiene demasiados elementos.",
                                       "The archive contains too many entries."))
            current = {"path": line[7:], "size": 0, "packed": 0, "attr": "", "link": "",
                       "encrypted": False}
        elif current is not None:
            if line.startswith("Size = "):
                try:
                    current["size"] = int(line[7:].strip() or "0")
                except ValueError:
                    raise ValueError(t("El listado del archivo no es válido.",
                                       "The archive listing is invalid."))
            elif line.startswith("Packed Size = "):
                try:
                    current["packed"] = int(line[14:].strip() or "0")
                except ValueError:
                    current["packed"] = 0
            elif line.startswith("Attributes = "):
                current["attr"] = line[13:].strip()
            elif line.startswith("Symbolic Link = "):
                current["link"] = line[16:].strip()
            elif line.startswith("Encrypted = "):
                current["encrypted"] = line[12:].strip() == "+"
    if current is not None:
        entries.append(current)
    return entries


def _validate_7z_entries(entries, archive_size):
    if not entries:
        raise ValueError(t("El archivo no contiene elementos válidos.",
                           "The archive contains no valid entries."))
    accepted = []
    seen = set()
    total = 0
    count = 0
    for entry in entries:
        name = entry["path"]
        body = _validate_archive_name(name)
        if body in seen:
            raise ValueError(t("El archivo contiene una entrada duplicada: %s",
                               "The archive contains a duplicate entry: %s") % body)
        seen.add(body)
        if entry["encrypted"]:
            raise ValueError(t("El archivo contiene una entrada cifrada.",
                               "The archive contains an encrypted entry."))
        if entry["link"]:
            raise ValueError(t("El archivo contiene enlaces o archivos especiales.",
                               "The archive contains links or special files."))
        mode_token = None
        for token in entry["attr"].split():
            if len(token) >= 10 and re.match(r"^[dlbcps-][rwxStTs-]{9}$", token):
                mode_token = token
        if mode_token and mode_token[0] not in "-d":
            raise ValueError(t("El archivo contiene enlaces o archivos especiales.",
                               "The archive contains links or special files."))
        size = entry["size"]
        if size < 0:
            raise ValueError(t("El archivo contiene un tamaño no válido.",
                               "The archive contains an invalid size."))
        total += size
        if not name.endswith("/") and (mode_token is None or mode_token[0] == "-"):
            count += 1
            _check_archive_limits(count, total, archive_size)
        accepted.append(entry)
    _check_archive_limits(count, total, archive_size)
    return accepted, total


def _audit_extracted_tree(dest, max_files, max_bytes):
    count = 0
    total = 0
    for root, dirs, files in os.walk(dest, followlinks=False):
        for name in dirs + files:
            path = os.path.join(root, name)
            st = os.lstat(path)
            if stat.S_ISLNK(st.st_mode) or not (stat.S_ISDIR(st.st_mode) or stat.S_ISREG(st.st_mode)):
                raise ValueError(t("La extracción produjo enlaces o archivos especiales.",
                                   "Extraction produced links or special files."))
            if stat.S_ISREG(st.st_mode):
                count += 1
                total += st.st_size
                if count > max_files or total > max_bytes:
                    raise ValueError(t("La extracción excedió los límites de recursos.",
                                       "Extraction exceeded resource limits."))
    return count, total


def _list_7z_fd(fd):
    done = _run_7z(["l", "-slt"], fd, EXTRACT_TIMEOUT)
    if done.returncode != 0:
        detail = (done.stderr or done.stdout or "").strip().splitlines()[-3:]
        raise ValueError("\n".join(detail) or t("No se pudo inspeccionar el archivo.",
                                                "Could not inspect the archive."))
    return _parse_7z_listing(done.stdout or "")


def _extract_7z_fd(fd, dest):
    done = _run_7z(["x", "-y", "-aos", "-bd", "-bso0", "-bsp0", "-o" + dest], fd, EXTRACT_TIMEOUT)
    if done.returncode != 0:
        detail = (done.stderr or done.stdout or "").strip().splitlines()[-4:]
        raise ValueError("\n".join(detail) or t("La herramienta de extracción falló.",
                                                "The extraction tool failed."))


def _create_unique_extract_dir(base):
    for n in range(1, 100000):
        dest = base if n == 1 else "%s (%d)" % (base, n)
        try:
            os.mkdir(dest, 0o700)
            return dest
        except FileExistsError:
            continue
    raise ValueError(t("No se pudo crear una carpeta nueva para extraer.",
                       "Could not create a new extraction folder."))


def extract_archive(path):
    if not is_archive(path):
        raise ValueError(t("Este archivo no es un formato de archivo compatible.",
                           "This file is not a supported archive format."))
    fd, st = _open_regular_fd(path)
    try:
        base = os.path.join(os.path.dirname(path), stem(path) or "extraido")
        preview = unique_dir(base)
        if not confirm(t("¿Extraer este archivo?", "Extract this archive?"),
                       "%s\n→ %s" % (os.path.basename(path), preview),
                       t("Extraer", "Extract")):
            return False
        dest = _create_unique_extract_dir(base)
        low = path.lower()
        try:
            if low.endswith(".zip"):
                _extract_zip_fd(fd, dest, st.st_size)
            elif low.endswith(TAR_EXTS):
                _extract_tar_fd(fd, dest, st.st_size)
            elif low.endswith((".7z", ".rar", ".gz", ".xz", ".bz2")):
                entries = _list_7z_fd(fd)
                accepted, _total = _validate_7z_entries(entries, st.st_size)
                _extract_7z_fd(fd, dest)
                _audit_extracted_tree(dest, min(MAX_ARCHIVE_FILES, len(accepted) + 1000), MAX_ARCHIVE_BYTES)
            else:
                raise ValueError(t("Este archivo no es un formato de archivo compatible.",
                                   "This file is not a supported archive format."))
            _audit_extracted_tree(dest, MAX_ARCHIVE_FILES, MAX_ARCHIVE_BYTES)
        except Exception:
            try:
                _delete_path(dest)
            except Exception:
                pass
            raise
    finally:
        os.close(fd)
    notify(t("Archivo extraído", "Archive extracted"), dest)
    return True


def _loop_delete(device):
    try:
        subprocess.run(["udisksctl", "loop-delete", "-b", device, "--no-user-interaction"],
                       stdin=subprocess.DEVNULL, capture_output=True, text=True,
                       errors="replace", timeout=10)
    except (OSError, subprocess.SubprocessError):
        pass


def mount_iso(path):
    try:
        st = os.lstat(path)
    except OSError as exc:
        raise ValueError(str(exc)) from exc
    if stat.S_ISLNK(st.st_mode) or not stat.S_ISREG(st.st_mode):
        raise ValueError(t("Selecciona un archivo de imagen regular.",
                           "Select a regular image file."))
    try:
        done = subprocess.run(
            ["udisksctl", "loop-setup", "-f", path, "-r", "--no-user-interaction"],
            stdin=subprocess.DEVNULL, capture_output=True, text=True, errors="replace",
            timeout=MOUNT_TIMEOUT)
    except (OSError, subprocess.SubprocessError) as exc:
        raise ValueError(str(exc))
    out = (done.stdout or "") + (done.stderr or "")
    match = re.search(r"(/dev/loop\d+)", out)
    if done.returncode != 0 or not match:
        raise ValueError(out.strip() or t("No se pudo configurar el dispositivo de bucle.",
                                          "Could not set up the loop device."))
    device = match.group(1)
    try:
        mounted = subprocess.run(
            ["udisksctl", "mount", "-b", device, "--no-user-interaction"],
            stdin=subprocess.DEVNULL, capture_output=True, text=True, errors="replace",
            timeout=MOUNT_TIMEOUT)
    except (OSError, subprocess.SubprocessError) as exc:
        _loop_delete(device)
        raise ValueError(str(exc))
    mout = (mounted.stdout or "") + (mounted.stderr or "")
    if mounted.returncode != 0:
        _loop_delete(device)
        raise ValueError(mout.strip() or t("No se pudo montar la imagen.", "Could not mount the image."))
    where = re.search(r"\bat\s+(.+?)\.?\s*$", mout, re.MULTILINE)
    point = where.group(1).strip() if where else device
    notify(t("Imagen montada", "Image mounted"), point)
    return True


def inspect_appimage(path):
    """Inspect an AppImage read-only as data. Never chmods or executes it."""
    fd, st = _open_regular_fd(path)
    try:
        try:
            header = os.pread(fd, 16, 0)
        except (AttributeError, OSError) as exc:
            raise ValueError(t("No se pudo leer el AppImage.", "Could not read the AppImage.")) from exc
        if len(header) < 11 or header[:4] != b"\x7fELF" or header[8:10] != b"AI" or header[10] not in (1, 2):
            raise ValueError(t("El archivo no parece un AppImage válido.",
                               "The file does not look like a valid AppImage."))
        entries = _list_7z_fd(fd)
        accepted, total = _validate_7z_entries(entries, st.st_size)
        names = sorted({entry["path"].rstrip("/") for entry in accepted})
        shown = "\n".join(names[:8]) + ("\n…" if len(names) > 8 else "")
        summary = t("Inspeccionado sin ejecutar ni conceder permisos.\n%d entradas · %.2f MiB\n%s",
                    "Inspected without executing or granting permissions.\n%d entries · %.2f MiB\n%s") % (
                        len(accepted), total / (1024.0 * 1024.0), shown)
        notify(t("Contenido del AppImage", "AppImage contents"), summary)
        return True
    finally:
        os.close(fd)

def _renameat2(src, dst, src_dir_fd=-100, dst_dir_fd=-100):
    """Atomic rename that refuses to replace an existing destination."""
    libc = ctypes.CDLL(None, use_errno=True)
    fn = libc.renameat2
    fn.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint]
    fn.restype = ctypes.c_int
    if fn(src_dir_fd, os.fsencode(src), dst_dir_fd, os.fsencode(dst), 1):
        err = ctypes.get_errno()
        raise OSError(err, os.strerror(err), src, None, dst)


def rename(path, name):
    if name in ("", ".", "..") or "/" in name or "\x00" in name:
        raise ValueError(t("Escribe un nombre válido sin barras.",
                           "Enter a valid name without slashes."))
    target = os.path.join(os.path.dirname(path), name)
    if path == target:
        return
    # RENAME_NOREPLACE impide sustituir incluso un enlace simbólico roto.
    _renameat2(path, target)
    pfd = os.open(os.path.dirname(os.path.abspath(target)), _DIR_FLAGS)
    try:
        _fsync_dir(pfd)
    finally:
        os.close(pfd)


def _home_trash_root():
    base = (os.environ.get("XDG_DATA_HOME")
            or os.path.join(os.path.expanduser("~"), ".local", "share"))
    return os.path.normpath(os.path.abspath(os.path.join(base, "Trash")))


def _is_mount(path):
    return os.path.ismount(path)


def _lstat_dir_no_symlink(path, label):
    try:
        st = os.lstat(path)
    except OSError as exc:
        raise ValueError(t("%s no está disponible." % label,
                           "%s is not available." % label)) from exc
    if stat.S_ISLNK(st.st_mode) or not stat.S_ISDIR(st.st_mode):
        raise ValueError(t("%s no es una carpeta válida." % label,
                           "%s is not a valid directory." % label))
    return st


def _real_dir_no_symlink(path, label):
    st = _lstat_dir_no_symlink(path, label)
    if os.path.realpath(path) != os.path.normpath(path):
        raise ValueError(t("%s no puede pasar por enlaces simbólicos." % label,
                           "%s must not traverse symbolic links." % label))
    return st


def _authorize_trash_root(root):
    root = os.path.normpath(root)
    home = _home_trash_root()
    if root == home:
        _real_dir_no_symlink(home, "Trash")
        return "/"
    uid = os.geteuid()
    parent = os.path.dirname(root)
    base = os.path.basename(root)
    if base == ".Trash-%d" % uid:
        st = _real_dir_no_symlink(root, "Trash")
        if st.st_uid != uid:
            raise ValueError(t("La Papelera externa pertenece a otro usuario.",
                               "The external Trash belongs to another user."))
        topdir = parent
    elif base == str(uid) and os.path.basename(parent) == ".Trash":
        shared = parent
        sst = _real_dir_no_symlink(shared, ".Trash")
        if not (sst.st_mode & stat.S_ISVTX) or not (sst.st_mode & stat.S_IWOTH):
            raise ValueError(t("La carpeta .Trash compartida no es válida.",
                               "The shared .Trash directory is not valid."))
        st = _real_dir_no_symlink(root, "Trash")
        if st.st_uid != uid:
            raise ValueError(t("La Papelera externa pertenece a otro usuario.",
                               "The external Trash belongs to another user."))
        topdir = os.path.dirname(shared)
    else:
        raise ValueError(t("La ruta no pertenece a una Papelera autorizada.",
                           "The path does not belong to an authorized Trash."))
    if os.path.realpath(topdir) != os.path.normpath(topdir) or not _is_mount(topdir):
        raise ValueError(t("La Papelera externa debe estar en un punto de montaje.",
                           "An external Trash must live at a mount point."))
    return topdir


def _trash_layout(path, allow_root=False):
    """Validate an item (or the files directory) and return its Trash context.

    Returns (files_dir, root, info_dir, topdir, item_name). item_name is empty
    only when allow_root is true and path is the Trash ``files`` directory.
    """
    if not isinstance(path, str) or "\x00" in path:
        raise ValueError(t("Ruta de Papelera no válida.", "Invalid Trash path."))
    cleaned = path.rstrip("/") or "/"
    if not os.path.isabs(cleaned) or os.path.normpath(cleaned) != cleaned:
        raise ValueError(t("La ruta de la Papelera no está normalizada.",
                           "The Trash path is not normalized."))
    if os.path.basename(cleaned) == "files":
        if not allow_root:
            raise ValueError(t("Este elemento no está en la Papelera.",
                               "This item is not in the Trash."))
        files = cleaned
        item_name = ""
    else:
        files = os.path.dirname(cleaned)
        item_name = os.path.basename(cleaned)
        if os.path.basename(files) != "files" or not item_name or item_name in (".", ".."):
            raise ValueError(t("Este elemento no está en la Papelera.",
                               "This item is not in the Trash."))
    root = os.path.dirname(files)
    topdir = _authorize_trash_root(root)
    _real_dir_no_symlink(root, "Trash")
    _real_dir_no_symlink(files, "Trash files")
    info = os.path.join(root, "info")
    _real_dir_no_symlink(info, "Trash info")
    return files, root, info, topdir, item_name


def _trash_info_path(info_dir, name):
    if not name or "/" in name or "\x00" in name or name in (".", ".."):
        raise ValueError(t("Nombre de elemento inválido en la Papelera.",
                           "Invalid trash item name."))
    return os.path.join(info_dir, name + ".trashinfo")


def _read_bounded_regular(path, limit):
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
    try:
        fd = os.open(path, flags)
    except OSError as exc:
        raise ValueError(t("El metadato de la Papelera no está disponible.",
                           "Trash metadata is not available.")) from exc
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode):
            raise ValueError(t("El metadato de la Papelera no es un archivo regular.",
                               "Trash metadata is not a regular file."))
        if st.st_size > limit:
            raise ValueError(t("El metadato de la Papelera es demasiado grande.",
                               "Trash metadata is too large."))
        out = bytearray()
        while True:
            chunk = os.read(fd, min(8192, limit + 1 - len(out)))
            if not chunk:
                break
            out.extend(chunk)
            if len(out) > limit:
                raise ValueError(t("El metadato de la Papelera es demasiado grande.",
                                   "Trash metadata is too large."))
        return bytes(out)
    finally:
        os.close(fd)


def _decode_trash_path(raw):
    if not raw:
        raise ValueError(t("El metadato de la Papelera no tiene ruta original.",
                           "The Trash metadata has no original path."))
    i = 0
    while i < len(raw):
        if raw[i] == "%":
            if i + 2 >= len(raw) or not re.match(r"^[0-9A-Fa-f]{2}$", raw[i + 1:i + 3]):
                raise ValueError(t("Ruta codificada inválida en la Papelera.",
                                   "Invalid encoded path in Trash metadata."))
            i += 3
        else:
            i += 1
    try:
        decoded = urllib.parse.unquote_to_bytes(raw).decode("utf-8")
    except (UnicodeDecodeError, ValueError) as exc:
        raise ValueError(t("Ruta original inválida en la Papelera.",
                           "Invalid original path in Trash metadata.")) from exc
    if not decoded or "\x00" in decoded:
        raise ValueError(t("Ruta original inválida en la Papelera.",
                           "Invalid original path in Trash metadata."))
    return decoded


def _is_within(path, parent):
    try:
        return os.path.commonpath([os.path.normpath(path), os.path.normpath(parent)]) == os.path.normpath(parent)
    except ValueError:
        return False


def _check_restore_destination(dest, topdir):
    home_root = _home_trash_root()
    if dest == "/" or (topdir != "/" and dest == topdir):
        raise ValueError(t("La ruta original de la Papelera no es válida.",
                           "The original Trash path is invalid."))
    if _is_within(dest, home_root):
        raise ValueError(t("No se puede restaurar dentro de la Papelera.",
                           "Refusing to restore inside a Trash directory."))
    parts = [part for part in dest.split("/") if part]
    if any(part == ".Trash" or part.startswith(".Trash-") for part in parts):
        raise ValueError(t("No se puede restaurar dentro de una Papelera.",
                           "Refusing to restore inside a Trash directory."))
    if topdir != "/" and not _is_within(dest, topdir):
        raise ValueError(t("El destino queda fuera del dispositivo original.",
                           "The destination is outside the original device."))
    parent = os.path.dirname(dest)
    ancestor = parent
    while ancestor and not os.path.lexists(ancestor):
        nxt = os.path.dirname(ancestor)
        if nxt == ancestor:
            break
        ancestor = nxt
    if ancestor:
        real = os.path.realpath(ancestor)
        if topdir != "/" and not _is_within(real, topdir):
            raise ValueError(t("El destino sale del dispositivo original.",
                               "The destination escapes the original device."))
        if _is_within(real, home_root):
            raise ValueError(t("No se puede restaurar dentro de la Papelera.",
                               "Refusing to restore inside a Trash directory."))
        if real != os.path.normpath(ancestor):
            raise ValueError(t("El destino atraviesa un enlace simbólico.",
                               "The destination traverses a symbolic link."))


def trash_original(path):
    files, _root, info_dir, topdir, name = _trash_layout(path)
    if not name:
        raise ValueError(t("Este elemento no está en la Papelera.",
                           "This item is not in the Trash."))
    data = _read_bounded_regular(_trash_info_path(info_dir, name), MAX_TRASH_INFO_BYTES)
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError(t("Metadato de la Papelera inválido.",
                           "Invalid Trash metadata.")) from exc
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    if not lines or lines[0].strip() != "[Trash Info]":
        raise ValueError(t("Metadato de la Papelera inválido.",
                           "Invalid Trash metadata."))
    raw = None
    for line in lines[1:]:
        if line.startswith("Path="):
            raw = line[5:]
            break
    if raw is None:
        raise ValueError(t("El metadato de la Papelera no tiene una ruta original.",
                           "The Trash metadata has no original path."))
    decoded = _decode_trash_path(raw)
    if decoded.startswith("/"):
        parts = decoded[1:].split("/")
    else:
        parts = decoded.split("/")
    if not parts or any(part in ("", ".", "..") for part in parts):
        raise ValueError(t("Ruta original inválida en la Papelera.",
                           "Invalid original path in Trash metadata."))
    if decoded.startswith("/"):
        dest = os.path.normpath(decoded)
    else:
        dest = os.path.normpath(os.path.join(topdir, decoded))
    _check_restore_destination(dest, topdir)
    return dest


def _delete_path(path):
    """Delete a path without following symlinks or crossing mount points."""
    norm = os.path.normpath(path)
    if _is_root_path(norm) or _is_mountpoint_path(norm):
        raise ValueError(t("No se elimina la raíz ni un punto de montaje.",
                           "Refusing to delete the root or a mount point."))
    parent = os.path.dirname(norm)
    name = os.path.basename(norm)
    pfd = os.open(parent, _DIR_FLAGS)
    try:
        _remove_entry_at(pfd, name)
        _fsync_dir(pfd)
    finally:
        os.close(pfd)


def _open_restore_parent(dest, topdir):
    _check_restore_destination(dest, topdir)
    parent = os.path.dirname(dest)
    try:
        os.makedirs(parent, exist_ok=True)
    except OSError as exc:
        raise ValueError(t("No se pudo crear la carpeta de destino.",
                           "Could not create the destination folder.")) from exc
    # Re-check after creating missing components: a symlink may have appeared.
    _check_restore_destination(dest, topdir)
    if os.path.realpath(parent) != os.path.normpath(parent):
        raise ValueError(t("El destino atraviesa un enlace simbólico.",
                           "The destination traverses a symbolic link."))
    flags = os.O_RDONLY | os.O_DIRECTORY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
    try:
        fd = os.open(parent, flags)
    except OSError as exc:
        raise ValueError(t("No se pudo abrir la carpeta de destino.",
                           "Could not open the destination folder.")) from exc
    return fd, os.path.basename(dest)


def _unlink_trash_info(info_dir, name):
    try:
        info_fd = os.open(info_dir, os.O_RDONLY | os.O_DIRECTORY | getattr(os, "O_NOFOLLOW", 0))
    except OSError:
        return
    try:
        os.unlink(name + ".trashinfo", dir_fd=info_fd)
    except OSError:
        pass
    finally:
        os.close(info_fd)


def _copy_tree_to(dir_fd, name, src_path, topdir):
    """Copy src_path to a NEW entry `name` under dir_fd without following links."""
    _check_cancel()
    norm = os.path.normpath(src_path)
    parent = os.path.dirname(norm)
    base = os.path.basename(norm)
    pfd = os.open(parent, _DIR_FLAGS)
    try:
        st = os.stat(base, dir_fd=pfd, follow_symlinks=False)
        kind = _kind_char(st.st_mode)
        if kind not in ("f", "d", "l"):
            raise ValueError(t("La Papelera contiene un tipo de archivo no soportado.",
                               "The Trash contains an unsupported file type."))
        manifest = {}
        _copy_node(pfd, base, dir_fd, name, _NullProgress(), manifest, "", st.st_dev)
        _verify_node(pfd, base, dir_fd, name, manifest)
    finally:
        os.close(pfd)


def _mountpoint_paths():
    return {os.path.normpath(mountpoint) for mountpoint, _fstype, _source in _read_mountinfo()}


def _is_mountpoint_path(path):
    norm = os.path.normpath(path)
    real = os.path.realpath(norm)
    mnts = _mountpoint_paths()
    return norm in mnts or real in mnts


def _is_mountpoint_fd(fd):
    try:
        target = os.readlink("/proc/self/fd/%d" % fd)
    except OSError:
        return False
    # For deleted entries the kernel appends " (deleted)".
    if target.endswith(" (deleted)"):
        target = target[: -len(" (deleted)")]
    return _is_mountpoint_path(target)


def _remove_entry_at(parent_fd, name):
    st = os.stat(name, dir_fd=parent_fd, follow_symlinks=False)
    if stat.S_ISDIR(st.st_mode):
        try:
            fd = os.open(name, os.O_RDONLY | os.O_DIRECTORY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0), dir_fd=parent_fd)
        except OSError as exc:
            raise ValueError(t("No se pudo abrir la carpeta para eliminarla: %s", "Could not open the folder for deletion: %s") % name) from exc
        try:
            parent_st = os.fstat(parent_fd)
            if st.st_dev != parent_st.st_dev or _is_mountpoint_fd(fd):
                raise ValueError(t("No se elimina un punto de montaje ni se atraviesa a otro sistema de archivos.",
                                   "Refusing to delete a mount point or cross into another filesystem."))
            for child in os.listdir(fd):
                _remove_entry_at(fd, child)
            os.rmdir(name, dir_fd=parent_fd)
        finally:
            os.close(fd)
    else:
        os.unlink(name, dir_fd=parent_fd)


def _restore_one(path):
    files, _root, info_dir, topdir, name = _trash_layout(path)
    if not name:
        raise ValueError(t("Este elemento no está en la Papelera.",
                           "This item is not in the Trash."))
    dest = trash_original(path)
    src_flags = os.O_RDONLY | os.O_DIRECTORY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
    src_fd = os.open(files, src_flags)
    try:
        # Ensure the item really is a direct child of the validated files dir.
        src_st = os.stat(name, dir_fd=src_fd, follow_symlinks=False)
        if not (stat.S_ISREG(src_st.st_mode) or stat.S_ISDIR(src_st.st_mode)
                or stat.S_ISLNK(src_st.st_mode)):
            raise ValueError(t("La Papelera contiene un tipo de archivo no soportado.",
                               "The Trash contains an unsupported file type."))
        dest_fd, dest_name = _open_restore_parent(dest, topdir)
        try:
            try:
                _renameat2(name, dest_name, src_fd, dest_fd)
                _fsync_dir(src_fd)
                _fsync_dir(dest_fd)
            except OSError as exc:
                if exc.errno == errno.EEXIST:
                    raise ValueError(t("Ya existe un elemento en %s", "An item already exists at %s") % dest) from exc
                if exc.errno not in (errno.EXDEV, errno.EOPNOTSUPP, errno.ENOSYS):
                    raise
                # Cross-device restore: copy to a private temp entry in the
                # destination parent, then atomically link it without replace.
                tmp = _temp_name("restore")
                while _lexists_at(dest_fd, tmp):
                    tmp = _temp_name("restore")
                try:
                    _copy_tree_to(dest_fd, tmp, os.path.join(files, name), topdir)
                    _renameat2(tmp, dest_name, dest_fd, dest_fd)
                    _fsync_dir(dest_fd)
                except Exception:
                    try:
                        _remove_entry_at(dest_fd, tmp)
                    except Exception:
                        pass
                    raise
                _remove_entry_at(src_fd, name)
                _fsync_dir(src_fd)
        finally:
            os.close(dest_fd)
    finally:
        os.close(src_fd)
    _unlink_trash_info(info_dir, name)
    return dest


def restore_item(path):
    dest = _restore_one(path)
    notify(t("Elemento recuperado", "Item restored"), dest)
    return True


def delete_item(path):
    files, _root, info_dir, _topdir, name = _trash_layout(path)
    if not name:
        raise ValueError(t("Este elemento no está en la Papelera.",
                           "This item is not in the Trash."))
    if not confirm(t("¿Eliminar definitivamente este elemento?",
                     "Delete this item permanently?"), path,
                   t("Eliminar definitivamente", "Delete permanently")):
        return False
    flags = (os.O_RDONLY | os.O_DIRECTORY | getattr(os, "O_NOFOLLOW", 0)
             | getattr(os, "O_CLOEXEC", 0))
    try:
        files_fd = os.open(files, flags)
    except OSError as exc:
        raise ValueError(t("La Papelera cambió durante la operación.",
                           "The Trash changed during the operation.")) from exc
    try:
        _remove_entry_at(files_fd, name)
        _fsync_dir(files_fd)
    finally:
        os.close(files_fd)
    _unlink_trash_info(info_dir, name)
    notify(t("Elemento eliminado", "Item deleted"), path)
    return True


def empty_trash(path):
    files, _root, info_dir, _topdir, name = _trash_layout(path, allow_root=True)
    if name:
        raise ValueError(t("La ruta no es la carpeta de la Papelera.",
                           "The path is not the Trash files folder."))
    flags = (os.O_RDONLY | os.O_DIRECTORY | getattr(os, "O_NOFOLLOW", 0)
             | getattr(os, "O_CLOEXEC", 0))
    try:
        files_fd = os.open(files, flags)
    except OSError as exc:
        raise ValueError(t("La Papelera cambió durante la operación.",
                           "The Trash changed during the operation.")) from exc
    try:
        try:
            entries = sorted(os.listdir(files_fd))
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
        for entry in entries:
            try:
                _remove_entry_at(files_fd, entry)
            except FileNotFoundError:
                pass
            _unlink_trash_info(info_dir, entry)
        _fsync_dir(files_fd)
    finally:
        os.close(files_fd)
    notify(t("Papelera vaciada", "Trash emptied"))
    return True


def restore_all(path):
    files, _root, info_dir, _topdir, name = _trash_layout(path, allow_root=True)
    if name:
        raise ValueError(t("La ruta no es la carpeta de la Papelera.",
                           "The path is not the Trash files folder."))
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
    for entry in entries:
        item = os.path.join(files, entry)
        try:
            _restore_one(item)
            restored += 1
        except (OSError, ValueError) as exc:
            errors.append("%s: %s" % (entry, exc))
    detail = "\n".join(errors[-6:])
    if errors:
        notify(t("Recuperados %d de %d elementos" % (restored, len(entries)),
                 "Restored %d of %d items" % (restored, len(entries))), detail)
    else:
        notify(t("Elementos recuperados: %d" % restored, "Items restored: %d" % restored))
    return restored > 0

# ---------------------------------------------------------------------------
# Secure file-management, search and eject operations (headless CLI helpers).
# ---------------------------------------------------------------------------
CHUNK_SIZE = 1024 * 1024
CONFLICT_POLICIES = ("overwrite", "rename", "skip", "ask")
SEARCH_DEFAULT_LIMIT = 500
NEW_OPS = ("copy", "move", "duplicate", "mkdir", "touch", "properties", "eject", "search")

_DIR_FLAGS = (os.O_RDONLY | getattr(os, "O_DIRECTORY", 0)
              | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0))
_NOFOLLOW = getattr(os, "O_NOFOLLOW", 0)
_CLOEXEC = getattr(os, "O_CLOEXEC", 0)


class ConflictError(Exception):
    """A destination already exists and the conflict policy did not allow it."""

    def __init__(self, paths):
        if isinstance(paths, str):
            paths = [paths]
        seen = []
        for item in paths:
            if item not in seen:
                seen.append(item)
        self.paths = seen
        super().__init__(", ".join(seen))


class CancelledError(Exception):
    """The operation was cancelled through VEIN_CANCEL_FILE."""


class SourceChangedError(ValueError):
    """Raised when the source changed or cannot be verified safely."""


class _CrossDevice(Exception):
    """Internal signal: rename failed with EXDEV/EOPNOTSUPP/ENOSYS."""


def _emit(out, line):
    stream = out if out is not None else sys.stdout
    print(line, file=stream, flush=True)


def _cancel_file():
    value = os.environ.get("VEIN_CANCEL_FILE") or ""
    return value or None


def _check_cancel():
    path = _cancel_file()
    if path and os.path.lexists(path):
        raise CancelledError(t("Operación cancelada.", "Operation cancelled."))


def _arg_path(value, label):
    if not isinstance(value, str) or not value or "\x00" in value:
        raise ValueError(t("La ruta de %s no es válida.", "The %s path is invalid.") % label)
    return os.path.abspath(value)


def _is_root_path(path):
    return path.strip("/") == ""


def _valid_name(name):
    if (not isinstance(name, str) or not name or name in (".", "..")
            or "/" in name or "\x00" in name):
        raise ValueError(t("Escribe un nombre válido sin barras.",
                           "Enter a valid name without slashes."))
    return name


def _lexists_at(dir_fd, name):
    try:
        os.stat(name, dir_fd=dir_fd, follow_symlinks=False)
        return True
    except FileNotFoundError:
        return False


def _remove_temp(dir_fd, name):
    try:
        _remove_entry_at(dir_fd, name)
    except OSError:
        pass


def _stat_source(raw):
    abs_src = _arg_path(raw, "origen")
    if _is_root_path(abs_src):
        raise ValueError(t("No se puede operar sobre la raíz del sistema.",
                           "Refusing to operate on the filesystem root."))
    parent = os.path.dirname(abs_src)
    name = os.path.basename(abs_src)
    if not name:
        raise ValueError(t("La ruta de origen no es válida.", "The source path is invalid."))
    try:
        st = os.lstat(abs_src)
    except OSError as exc:
        raise ValueError(t("El origen ya no está disponible: %s", "The source is no longer available: %s") % raw) from exc
    return abs_src, st, parent, os.path.realpath(parent), name


def _open_source(abs_src):
    parent = os.path.dirname(abs_src)
    name = os.path.basename(abs_src)
    try:
        parent_fd = os.open(parent, os.O_RDONLY | os.O_DIRECTORY | _CLOEXEC)
    except OSError as exc:
        raise ValueError(t("El origen ya no está disponible.", "The source is no longer available.")) from exc
    try:
        st = os.stat(name, dir_fd=parent_fd, follow_symlinks=False)
    except OSError as exc:
        os.close(parent_fd)
        raise ValueError(t("El origen ya no está disponible.", "The source is no longer available.")) from exc
    return parent_fd, name, st, os.path.realpath(parent)


def _resolve_dest_dir(path):
    abs_dst = _arg_path(path, "destino")
    try:
        st = os.stat(abs_dst)
    except OSError as exc:
        raise ValueError(t("La carpeta de destino no está disponible.", "The destination folder is not available.")) from exc
    if not stat.S_ISDIR(st.st_mode):
        raise ValueError(t("El destino no es una carpeta.", "The destination is not a folder."))
    real = os.path.realpath(abs_dst)
    try:
        fd = os.open(real, _DIR_FLAGS)
    except OSError as exc:
        raise ValueError(t("No se pudo abrir la carpeta de destino.", "Could not open the destination folder.")) from exc
    return real, fd


def _open_parent_dir(parent):
    abs_parent = _arg_path(parent, "carpeta")
    real = os.path.realpath(abs_parent)
    try:
        fd = os.open(real, _DIR_FLAGS)
    except OSError as exc:
        raise ValueError(t("La carpeta no está disponible.", "The folder is not available.")) from exc
    return real, fd


def _same_or_within(path, parent):
    a = os.path.normpath(path)
    b = os.path.normpath(parent)
    return a == b or _is_within(a, b)


def _ancestor_paths(path):
    cur = os.path.dirname(os.path.normpath(path))
    seen = set()
    while cur and cur not in seen:
        seen.add(cur)
        yield cur
        nxt = os.path.dirname(cur)
        if nxt == cur:
            break
        cur = nxt


def _check_tree_target(src_st, src_parent_real, src_name, dst_dir_real, dest_name):
    src_entry = os.path.normpath(os.path.join(src_parent_real, src_name))
    dst_entry = os.path.normpath(os.path.join(dst_dir_real, dest_name))
    if src_entry == dst_entry:
        raise ValueError(t("El origen y el destino son la misma ruta.",
                           "The source and destination are the same path."))
    if _is_within(src_entry, dst_entry):
        raise ValueError(t("No se puede copiar o mover sobre una carpeta antecesora del origen.",
                           "Refusing to copy or move onto an ancestor folder of the source."))
    if stat.S_ISDIR(src_st.st_mode):
        if _same_or_within(dst_dir_real, src_entry) or _same_or_within(dst_entry, src_entry):
            raise ValueError(t("No se puede copiar o mover una carpeta dentro de sí misma.",
                               "Refusing to copy or move a folder inside itself."))


def _validate_target_relations(dst_fd, dst_real, raw_items):
    src_entries = [os.path.normpath(it["entry"]) for it in raw_items]
    src_dirs = [os.path.normpath(it["entry"]) for it in raw_items
                if stat.S_ISDIR(it["st"].st_mode)]
    src_ids = set()
    for entry in src_entries:
        for candidate in [entry] + list(_ancestor_paths(entry)):
            try:
                ast = os.lstat(candidate)
            except OSError:
                continue
            if stat.S_ISDIR(ast.st_mode):
                src_ids.add((ast.st_dev, ast.st_ino))
    for it in raw_items:
        target = os.path.normpath(it["target"])
        for sp in src_entries:
            if _same_or_within(sp, target):
                raise ValueError(t("El destino es el origen o una carpeta antecesora del origen; se rechaza para no borrar datos ajenos.",
                                   "The destination is the source or an ancestor of a source; refusing to avoid deleting unrelated data."))
        for sd in src_dirs:
            if _same_or_within(target, sd):
                raise ValueError(t("El destino queda dentro de un origen que se está copiando o moviendo.",
                                   "The destination is inside a source being copied or moved."))
        if not _lexists_at(dst_fd, it["name"]):
            continue
        try:
            tst = os.stat(it["name"], dir_fd=dst_fd, follow_symlinks=False)
        except FileNotFoundError:
            continue
        if stat.S_ISLNK(tst.st_mode):
            resolved = os.path.realpath(target)
            for sp in src_entries:
                if _same_or_within(sp, resolved):
                    raise ValueError(t("El destino es un enlace simbólico a un antecesor del origen; se rechaza.",
                                       "The destination is a symlink to an ancestor of the source; refusing."))
            for sd in src_dirs:
                if _same_or_within(resolved, sd):
                    raise ValueError(t("El destino es un enlace simbólico dentro del origen; se rechaza.",
                                       "The destination is a symlink inside the source; refusing."))
        elif stat.S_ISDIR(tst.st_mode):
            if (tst.st_dev, tst.st_ino) in src_ids:
                raise ValueError(t("El destino es la misma carpeta que el origen o un alias de montaje/enlace; se rechaza.",
                                   "The destination is the same folder as the source or a mount/symlink alias; refusing."))
            for sp in src_entries:
                if _same_or_within(sp, os.path.realpath(target)):
                    raise ValueError(t("El destino es un alias de una carpeta antecesora del origen; se rechaza.",
                                       "The destination aliases an ancestor of the source; refusing."))


def _check_source_deletable(parent_fd, name):
    st = os.stat(name, dir_fd=parent_fd, follow_symlinks=False)
    if stat.S_ISDIR(st.st_mode) and _tree_has_mount(parent_fd, name):
        raise ValueError(t("El origen contiene un punto de montaje; no se copia ni se mueve.",
                           "The source contains a mount point; refusing to copy or move it."))
    if _is_mountpoint_path(os.path.join(os.readlink("/proc/self/fd/%d" % parent_fd), name)):
        raise ValueError(t("No se copia ni se mueve un punto de montaje.",
                           "Refusing to copy or move a mount point."))


def _candidate_name(name, index, style):
    base, ext = os.path.splitext(name)
    if style == "copy":
        suffix = " (copy)" if index == 1 else " (copy %d)" % index
    else:
        suffix = " (%d)" % index
    if base:
        return base + suffix + ext
    return name + suffix


def _unique_name_at(dir_fd, name, style):
    index = 1 if style == "copy" else 2
    for _ in range(100000):
        candidate = _candidate_name(name, index, style)
        if not _lexists_at(dir_fd, candidate):
            return candidate
        index += 1
    raise ValueError(t("No se pudo encontrar un nombre libre.", "Could not find a free name."))


def _temp_name(kind):
    return ".vein-%s-%d-%s" % (kind, os.getpid(), secrets.token_hex(8))


def _stale_temp_pid(name):
    for prefix in (".vein-copy-", ".vein-move-", ".vein-restore-"):
        if name.startswith(prefix):
            rest = name[len(prefix):]
            head = rest.split("-", 1)[0]
            if head.isdigit():
                return int(head)
            return None
    return None


def _cleanup_stale_temps(parent_fd):
    """Remove hidden temporary entries left by dead Vein helper processes.

    Backups (`.vein-backup-*`) are intentionally kept: they may contain the
    only remaining copy of an overwritten user file after an interruption.
    """
    try:
        names = os.listdir(parent_fd)
    except OSError:
        return
    for name in names:
        pid = _stale_temp_pid(name)
        if pid is None or pid == os.getpid():
            continue
        alive = True
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            alive = False
        except PermissionError:
            alive = True
        except OSError:
            alive = True
        if alive:
            continue
        try:
            _remove_entry_at(parent_fd, name)
        except (OSError, ValueError):
            pass


def _fsync_dir(fd):
    try:
        os.fsync(fd)
    except OSError as exc:
        if exc.errno in (errno.EINVAL, errno.ENOTSUP, errno.EOPNOTSUPP, errno.EROFS):
            return
        raise ValueError(t("No se pudo sincronizar el directorio en disco.",
                           "Could not synchronize the directory to disk.")) from exc


def _fsync_file(fd):
    try:
        os.fsync(fd)
    except OSError as exc:
        raise ValueError(t("No se pudieron sincronizar los datos en disco.",
                           "Could not synchronize the data to disk.")) from exc


def _tree_has_mount(parent_fd, name):
    try:
        st = os.stat(name, dir_fd=parent_fd, follow_symlinks=False)
    except OSError:
        return True
    if not stat.S_ISDIR(st.st_mode):
        return False
    try:
        fd = os.open(name, os.O_RDONLY | os.O_DIRECTORY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0), dir_fd=parent_fd)
    except OSError:
        return True
    try:
        if st.st_dev != os.fstat(parent_fd).st_dev or _is_mountpoint_fd(fd):
            return True
        for child in os.listdir(fd):
            if _tree_has_mount(fd, child):
                return True
        return False
    finally:
        os.close(fd)


def _kind_char(mode):
    if stat.S_ISREG(mode):
        return "f"
    if stat.S_ISDIR(mode):
        return "d"
    if stat.S_ISLNK(mode):
        return "l"
    raise ValueError(t("Tipo de archivo no soportado.", "Unsupported file type."))


def _identity_sig(st):
    return (stat.S_IFMT(st.st_mode), st.st_dev, st.st_ino, st.st_size,
            st.st_mtime_ns, st.st_ctime_ns, st.st_nlink, st.st_mode,
            st.st_uid, st.st_gid)


def _entry_record(st, kind):
    return {
        "kind": kind,
        "mode": stat.S_IMODE(st.st_mode),
        "size": st.st_size,
        "mtime_ns": st.st_mtime_ns,
        "atime_ns": st.st_atime_ns,
        "uid": st.st_uid,
        "gid": st.st_gid,
        "dev": st.st_dev,
        "ino": st.st_ino,
        "ctime_ns": st.st_ctime_ns,
        "nlink": st.st_nlink,
    }


def _record_identity(rec):
    ftype = {"f": stat.S_IFREG, "d": stat.S_IFDIR, "l": stat.S_IFLNK}[rec["kind"]]
    return (ftype, rec["dev"], rec["ino"], rec["size"], rec["mtime_ns"],
            rec["ctime_ns"], rec["nlink"], rec["mode"] | ftype,
            rec["uid"], rec["gid"])


def _apply_fd_metadata(fd, st):
    mode = stat.S_IMODE(st.st_mode)
    try:
        os.fchown(fd, st.st_uid, st.st_gid)
    except OSError as exc:
        if exc.errno not in (errno.EPERM, errno.EACCES, errno.EINVAL, errno.ENOTSUP, errno.EOPNOTSUPP):
            raise
    os.fchmod(fd, mode)
    try:
        os.utime(fd, ns=(st.st_atime_ns, st.st_mtime_ns))
    except (OSError, NotImplementedError):
        pass


def _apply_symlink_metadata(dst_fd, dst_name, st):
    try:
        os.chown(dst_name, st.st_uid, st.st_gid, dir_fd=dst_fd, follow_symlinks=False)
    except (OSError, NotImplementedError):
        pass
    try:
        os.utime(dst_name, ns=(st.st_atime_ns, st.st_mtime_ns), dir_fd=dst_fd, follow_symlinks=False)
    except (OSError, NotImplementedError):
        pass


def _read_xattrs_fd(fd):
    try:
        names = os.listxattr(fd)
    except (OSError, TypeError):
        return {}
    out = {}
    for name in names:
        if not (name.startswith("user.") or name.startswith("system.posix_acl_")):
            continue
        try:
            out[name] = os.getxattr(fd, name)
        except OSError:
            pass
    return out


def _apply_xattrs_fd(src_fd, dst_fd, xattrs):
    copied = {}
    for name, value in xattrs.items():
        try:
            os.setxattr(dst_fd, name, value)
        except OSError as exc:
            if exc.errno in (errno.EPERM, errno.EACCES, errno.ENOTSUP,
                             errno.EOPNOTSUPP, errno.EINVAL, errno.ENODATA):
                continue
            raise
        copied[name] = value
    return copied


class _NullProgress:
    def add(self, _amount):
        pass
    def finish(self):
        pass


def _copy_node(src_fd, src_name, dst_fd, dst_name, progress, manifest, rel, root_dev):
    _check_cancel()
    st = os.stat(src_name, dir_fd=src_fd, follow_symlinks=False)
    kind = _kind_char(st.st_mode)
    if root_dev is None:
        root_dev = st.st_dev
    if kind == "d" and st.st_dev != root_dev:
        raise ValueError(t("El origen contiene un punto de montaje; no se copia ni se mueve.",
                           "The source contains a mount point; refusing to copy or move it."))
    rec = _entry_record(st, kind)
    manifest[rel] = rec
    if kind == "f":
        in_fd = os.open(src_name, os.O_RDONLY | _NOFOLLOW | _CLOEXEC, dir_fd=src_fd)
        try:
            fst = os.fstat(in_fd)
            if _identity_sig(fst) != _identity_sig(st):
                raise SourceChangedError(t("El origen cambió durante la copia.", "The source changed during the copy."))
            rec["xattrs"] = _read_xattrs_fd(in_fd)
            out_fd = os.open(dst_name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | _NOFOLLOW | _CLOEXEC,
                             0o600, dir_fd=dst_fd)
            try:
                digest = hashlib.sha256()
                total = 0
                while True:
                    _check_cancel()
                    chunk = os.read(in_fd, CHUNK_SIZE)
                    if not chunk:
                        break
                    digest.update(chunk)
                    _write_all(out_fd, chunk)
                    total += len(chunk)
                    progress.add(len(chunk))
                fst2 = os.fstat(in_fd)
                if _identity_sig(fst2) != _identity_sig(fst):
                    raise SourceChangedError(t("El origen cambió durante la copia.", "The source changed during the copy."))
                if total != fst.st_size:
                    raise SourceChangedError(t("El origen cambió de tamaño durante la copia.", "The source size changed during the copy."))
                rec["size"] = total
                rec["hash"] = digest.hexdigest()
                _apply_fd_metadata(out_fd, fst)
                rec["copied_xattrs"] = _apply_xattrs_fd(in_fd, out_fd, rec["xattrs"])
                _fsync_file(out_fd)
            finally:
                os.close(out_fd)
        finally:
            os.close(in_fd)
    elif kind == "l":
        target = os.readlink(src_name, dir_fd=src_fd)
        os.symlink(target, dst_name, dir_fd=dst_fd)
        rec["target"] = target
        rec["size"] = len(os.fsencode(target))
        _apply_symlink_metadata(dst_fd, dst_name, st)
    else:
        os.mkdir(dst_name, 0o700, dir_fd=dst_fd)
        src_child_fd = os.open(src_name, _DIR_FLAGS, dir_fd=src_fd)
        try:
            if _identity_sig(os.fstat(src_child_fd)) != _identity_sig(st):
                raise SourceChangedError(t("El origen cambió durante la copia.", "The source changed during the copy."))
            if _is_mountpoint_fd(src_child_fd):
                raise ValueError(t("El origen contiene un punto de montaje; no se copia ni se mueve.",
                                   "The source contains a mount point; refusing to copy or move it."))
            rec["xattrs"] = _read_xattrs_fd(src_child_fd)
            dst_child_fd = os.open(dst_name, _DIR_FLAGS, dir_fd=dst_fd)
            try:
                for child in sorted(os.listdir(src_child_fd)):
                    _check_cancel()
                    child_rel = child if rel == "" else rel + "/" + child
                    _copy_node(src_child_fd, child, dst_child_fd, child, progress, manifest, child_rel, root_dev)
                st_after = os.fstat(src_child_fd)
                if _identity_sig(st_after) != _identity_sig(st):
                    raise SourceChangedError(t("El origen cambió durante la copia.", "The source changed during the copy."))
                _apply_fd_metadata(dst_child_fd, st)
                rec["copied_xattrs"] = _apply_xattrs_fd(src_child_fd, dst_child_fd, rec["xattrs"])
                _fsync_dir(dst_child_fd)
            finally:
                os.close(dst_child_fd)
        finally:
            os.close(src_child_fd)


def _scan_into(fd, name, rel, manifest, root_dev):
    _check_cancel()
    st = os.stat(name, dir_fd=fd, follow_symlinks=False)
    kind = _kind_char(st.st_mode)
    if root_dev is None:
        root_dev = st.st_dev
    if kind == "d" and st.st_dev != root_dev:
        raise ValueError(t("El árbol contiene un punto de montaje.",
                           "The tree contains a mount point."))
    rec = _entry_record(st, kind)
    manifest[rel] = rec
    if kind == "f":
        in_fd = os.open(name, os.O_RDONLY | _NOFOLLOW | _CLOEXEC, dir_fd=fd)
        try:
            fst = os.fstat(in_fd)
            if _identity_sig(fst) != _identity_sig(st):
                raise SourceChangedError(t("El origen cambió durante la verificación.", "The source changed during verification."))
            digest = hashlib.sha256()
            total = 0
            while True:
                _check_cancel()
                chunk = os.read(in_fd, CHUNK_SIZE)
                if not chunk:
                    break
                digest.update(chunk)
                total += len(chunk)
            if _identity_sig(os.fstat(in_fd)) != _identity_sig(fst) or total != fst.st_size:
                raise SourceChangedError(t("El origen cambió durante la verificación.", "The source changed during verification."))
            rec["hash"] = digest.hexdigest()
            rec["size"] = total
            rec["xattrs"] = _read_xattrs_fd(in_fd)
        finally:
            os.close(in_fd)
    elif kind == "l":
        rec["target"] = os.readlink(name, dir_fd=fd)
        rec["size"] = len(os.fsencode(rec["target"]))
    else:
        child_fd = os.open(name, _DIR_FLAGS, dir_fd=fd)
        try:
            if _identity_sig(os.fstat(child_fd)) != _identity_sig(st):
                raise SourceChangedError(t("El origen cambió durante la verificación.", "The source changed during verification."))
            if _is_mountpoint_fd(child_fd):
                raise ValueError(t("El árbol contiene un punto de montaje.",
                                   "The tree contains a mount point."))
            rec["xattrs"] = _read_xattrs_fd(child_fd)
            for child in sorted(os.listdir(child_fd)):
                child_rel = child if rel == "" else rel + "/" + child
                _scan_into(child_fd, child, child_rel, manifest, root_dev)
            if _identity_sig(os.fstat(child_fd)) != _identity_sig(st):
                raise SourceChangedError(t("El origen cambió durante la verificación.", "The source changed during verification."))
        finally:
            os.close(child_fd)


def _expected_children(manifest, rel):
    prefix = "" if rel == "" else rel + "/"
    out = []
    for key in manifest:
        if key == rel or not key.startswith(prefix):
            continue
        tail = key[len(prefix):]
        if "/" not in tail:
            out.append(tail)
    return sorted(out)


def _verify_into(fd, name, manifest, rel, check_identity, check_hash=True, rename_root=False):
    _check_cancel()
    if rel not in manifest:
        raise SourceChangedError(t("La verificación encontró un elemento inesperado.", "Verification found an unexpected entry."))
    rec = manifest[rel]
    try:
        st = os.stat(name, dir_fd=fd, follow_symlinks=False)
    except OSError as exc:
        raise SourceChangedError(t("Falta un elemento durante la verificación.", "An entry is missing during verification.")) from exc
    kind = _kind_char(st.st_mode)
    if kind != rec["kind"]:
        raise SourceChangedError(t("El tipo de un elemento no coincide.", "An entry type does not match."))
    if check_identity:
        ident = _identity_sig(st)
        exp_ident = _record_identity(rec)
        if rename_root and rel == "":
            # A same-directory rename updates ctime on the moved inode; all
            # other identity fields and the content hash are still enforced.
            ident = ident[:5] + ident[6:]
            exp_ident = exp_ident[:5] + exp_ident[6:]
        if ident != exp_ident:
            raise SourceChangedError(t("El origen cambió o fue reemplazado durante la operación.",
                                       "The source changed or was replaced during the operation."))
    else:
        if stat.S_IMODE(st.st_mode) != rec["mode"] or st.st_mtime_ns != rec["mtime_ns"]:
            raise SourceChangedError(t("Los permisos o la fecha copiados no coinciden.",
                                       "Copied permissions or timestamps do not match."))
        if os.geteuid() == 0 or rec["uid"] == os.geteuid():
            if st.st_uid != rec["uid"]:
                raise SourceChangedError(t("El propietario copiado no coincide.",
                                           "Copied ownership does not match."))
    if kind == "f":
        if st.st_size != rec["size"]:
            raise SourceChangedError(t("El tamaño de la copia no coincide con el origen.",
                                       "Copied size does not match the source."))
        in_fd = os.open(name, os.O_RDONLY | _NOFOLLOW | _CLOEXEC, dir_fd=fd)
        try:
            fst = os.fstat(in_fd)
            if check_identity and _identity_sig(fst) != _identity_sig(st):
                raise SourceChangedError(t("El origen cambió durante la verificación.",
                                           "The source changed during verification."))
            if not check_identity and (fst.st_size != rec["size"] or fst.st_mtime_ns != rec["mtime_ns"]):
                raise SourceChangedError(t("El archivo copiado cambió durante la verificación.",
                                           "The copied file changed during verification."))
            if check_hash:
                digest = hashlib.sha256()
                total = 0
                while True:
                    _check_cancel()
                    chunk = os.read(in_fd, CHUNK_SIZE)
                    if not chunk:
                        break
                    digest.update(chunk)
                    total += len(chunk)
                if total != rec["size"] or digest.hexdigest() != rec["hash"]:
                    raise SourceChangedError(t("El contenido no coincide con el original.",
                                               "Content does not match the original."))
                if _identity_sig(os.fstat(in_fd)) != _identity_sig(fst):
                    raise SourceChangedError(t("El origen cambió durante la verificación.",
                                               "The source changed during verification."))
            if check_identity and "xattrs" in rec:
                if _read_xattrs_fd(in_fd) != rec["xattrs"]:
                    raise SourceChangedError(t("Los atributos extendidos del origen cambiaron.",
                                               "The source extended attributes changed."))
            elif not check_identity:
                expected_x = rec.get("copied_xattrs", rec.get("xattrs", {}))
                if _read_xattrs_fd(in_fd) != expected_x:
                    raise SourceChangedError(t("Los atributos extendidos copiados no coinciden.",
                                               "Copied extended attributes do not match."))
        finally:
            os.close(in_fd)
    elif kind == "l":
        if os.readlink(name, dir_fd=fd) != rec["target"]:
            raise SourceChangedError(t("El enlace copiado no coincide con el origen.",
                                       "Copied symlink does not match the source."))
    else:
        child_fd = os.open(name, _DIR_FLAGS, dir_fd=fd)
        try:
            if _identity_sig(os.fstat(child_fd)) != _identity_sig(st):
                raise SourceChangedError(t("El origen cambió durante la verificación.",
                                           "The source changed during verification."))
            if check_identity and _is_mountpoint_fd(child_fd):
                raise ValueError(t("El árbol contiene un punto de montaje.",
                                   "The tree contains a mount point."))
            names = sorted(os.listdir(child_fd))
            if names != _expected_children(manifest, rel):
                raise SourceChangedError(t("El contenido copiado no coincide con el origen.",
                                           "The copied tree does not match the source."))
            for child in names:
                child_rel = child if rel == "" else rel + "/" + child
                _verify_into(child_fd, child, manifest, child_rel, check_identity, check_hash)
            if check_identity and "xattrs" in rec:
                if _read_xattrs_fd(child_fd) != rec["xattrs"]:
                    raise SourceChangedError(t("Los atributos extendidos del origen cambiaron.",
                                               "The source extended attributes changed."))
            elif not check_identity:
                expected_x = rec.get("copied_xattrs", rec.get("xattrs", {}))
                if _read_xattrs_fd(child_fd) != expected_x:
                    raise SourceChangedError(t("Los atributos extendidos copiados no coinciden.",
                                               "Copied extended attributes do not match."))
            if check_identity and _identity_sig(os.fstat(child_fd)) != _identity_sig(st):
                raise SourceChangedError(t("El origen cambió durante la verificación.",
                                           "The source changed during verification."))
        finally:
            os.close(child_fd)


def _verify_node(src_fd, src_name, dst_fd, dst_name, expected=None):
    st = os.stat(src_name, dir_fd=src_fd, follow_symlinks=False)
    root_dev = st.st_dev
    if expected is None:
        expected = {}
        _scan_into(src_fd, src_name, "", expected, root_dev)
        for rec in expected.values():
            rec.setdefault("copied_xattrs", rec.get("xattrs", {}))
    else:
        _verify_into(src_fd, src_name, expected, "", True, True)
    _verify_into(dst_fd, dst_name, expected, "", False, True)
    return expected


def _copy_to_temp(src_fd, src_name, dst_fd, kind, progress, manifest=None):
    if manifest is None:
        manifest = {}
    root_dev = os.stat(src_name, dir_fd=src_fd, follow_symlinks=False).st_dev
    for _ in range(16):
        tmp = _temp_name(kind)
        if _lexists_at(dst_fd, tmp):
            continue
        try:
            _copy_node(src_fd, src_name, dst_fd, tmp, progress, manifest, "", root_dev)
        except FileExistsError:
            manifest.clear()
            continue
        except Exception:
            _remove_temp(dst_fd, tmp)
            raise
        return tmp, manifest
    raise ValueError(t("No se pudo crear un archivo temporal seguro.",
                       "Could not create a secure temporary file."))


def _measure_at(parent_fd, name):
    _check_cancel()
    st = os.stat(name, dir_fd=parent_fd, follow_symlinks=False)
    if stat.S_ISREG(st.st_mode):
        return st.st_size
    if stat.S_ISDIR(st.st_mode):
        fd = os.open(name, _DIR_FLAGS, dir_fd=parent_fd)
        try:
            total = 0
            for child in sorted(os.listdir(fd)):
                total += _measure_at(fd, child)
            return total
        finally:
            os.close(fd)
    return 0


class _Progress:
    def __init__(self, total, path, out):
        self.total = total
        self.done = 0
        self.path = path
        self.stream = out if out is not None else sys.stdout
        self.last_emit = time.monotonic()
        self.last_done = None
        self.started = time.monotonic()
        self.progress_file = os.environ.get("VEIN_PROGRESS_FILE") or ""
        if total > 0:
            self._emit()

    def _write_status(self):
        if not self.progress_file:
            return
        elapsed = max(0.001, time.monotonic() - self.started)
        speed = int(self.done / elapsed)
        remaining = max(0, self.total - self.done)
        eta = int(remaining / speed) if speed > 0 else 0
        payload = "%d\n%d\n%d\n%d\n%s\n" % (self.done, self.total, speed, eta, self.path)
        tmp = self.progress_file + ".tmp"
        try:
            with open(tmp, "w", encoding="utf-8") as handle:
                handle.write(payload)
            os.replace(tmp, self.progress_file)
        except OSError:
            try:
                os.unlink(tmp)
            except OSError:
                pass

    def _emit(self):
        _emit(self.stream, "PROGRESS %d %d %s" % (self.done, self.total, self.path))
        self._write_status()
        self.last_emit = time.monotonic()
        self.last_done = self.done

    def add(self, amount):
        if amount <= 0:
            return
        self.done += amount
        if self.done >= self.total or time.monotonic() - self.last_emit >= 0.15:
            self._emit()

    def finish(self):
        if self.last_done != self.done:
            self._emit()


def _commit_overwrite(tmp, target, dst_fd):
    try:
        dst_st = os.stat(target, dir_fd=dst_fd, follow_symlinks=False)
    except FileNotFoundError:
        try:
            _renameat2(tmp, target, dst_fd, dst_fd)
            _fsync_dir(dst_fd)
            return
        except OSError as exc:
            if exc.errno != errno.EEXIST:
                raise
            dst_st = os.stat(target, dir_fd=dst_fd, follow_symlinks=False)
    tmp_st = os.stat(tmp, dir_fd=dst_fd, follow_symlinks=False)
    if not stat.S_ISDIR(dst_st.st_mode) and not stat.S_ISDIR(tmp_st.st_mode):
        os.replace(tmp, target, src_dir_fd=dst_fd, dst_dir_fd=dst_fd)
        _fsync_dir(dst_fd)
        return
    backup = _temp_name("backup")
    while _lexists_at(dst_fd, backup):
        backup = _temp_name("backup")
    os.rename(target, backup, src_dir_fd=dst_fd, dst_dir_fd=dst_fd)
    try:
        os.rename(tmp, target, src_dir_fd=dst_fd, dst_dir_fd=dst_fd)
    except Exception:
        try:
            os.rename(backup, target, src_dir_fd=dst_fd, dst_dir_fd=dst_fd)
            _fsync_dir(dst_fd)
        except OSError:
            pass
        raise
    _fsync_dir(dst_fd)
    try:
        _remove_entry_at(dst_fd, backup)
    except Exception as exc:
        raise ValueError(t("El destino se escribió, pero no se pudo eliminar la copia de seguridad anterior (%s); se conserva para recuperación.",
                           "The new destination was written, but the previous backup (%s) could not be removed; it is kept for recovery.") % backup) from exc
    _fsync_dir(dst_fd)


def _commit_temp(dst_fd, dst_real, tmp, name, effective):
    """Commit a copied temp entry under dst_fd. Returns final basename or None
    when a `skip` race found an existing destination (temp is left in place)."""
    if effective == "overwrite":
        _commit_overwrite(tmp, name, dst_fd)
        return name
    if effective == "rename":
        while True:
            candidate = _unique_name_at(dst_fd, name, "rename")
            try:
                _renameat2(tmp, candidate, dst_fd, dst_fd)
                _fsync_dir(dst_fd)
                return candidate
            except OSError as exc:
                if exc.errno == errno.EEXIST:
                    continue
                raise
    if effective == "skip":
        try:
            _renameat2(tmp, name, dst_fd, dst_fd)
            _fsync_dir(dst_fd)
            return name
        except OSError as exc:
            if exc.errno == errno.EEXIST:
                return None
            raise
    try:
        _renameat2(tmp, name, dst_fd, dst_fd)
        _fsync_dir(dst_fd)
        return name
    except OSError as exc:
        if exc.errno == errno.EEXIST:
            raise ConflictError([os.path.join(dst_real, name)]) from None
        raise


def _ask_replace(path, out):
    try:
        return bool(confirm(
            t("El destino ya existe", "Destination already exists"),
            t("¿Reemplazar %s?", "Replace %s?") % path,
            t("Reemplazar", "Replace")))
    except CancelledError:
        raise
    except Exception as exc:
        raise CancelledError(t("No se pudo mostrar el diálogo de conflicto.",
                               "Could not show the conflict dialog.")) from exc


def _same_device(src_st, dst_fd):
    return src_st.st_dev == os.fstat(dst_fd).st_dev


def _preflight(sources, dst_real, dst_fd, conflict, kind, out):
    if not sources:
        raise ValueError(t("Indica al menos un origen.", "Provide at least one source."))
    if conflict is not None and conflict not in CONFLICT_POLICIES:
        raise ValueError(t("Política de conflicto no válida.", "Invalid conflict policy."))
    raw_items = []
    for raw in sources:
        abs_src, st, _parent, parent_real, name = _stat_source(raw)
        if kind in ("copy", "duplicate") and not (
                stat.S_ISREG(st.st_mode) or stat.S_ISDIR(st.st_mode) or stat.S_ISLNK(st.st_mode)):
            raise ValueError(t("Tipo de archivo no soportado: %s", "Unsupported file type: %s") % raw)
        if kind in ("copy", "move"):
            pfd = os.open(parent_real, _DIR_FLAGS)
            try:
                _check_source_deletable(pfd, name)
            finally:
                os.close(pfd)
        if _is_mountpoint_path(abs_src):
            raise ValueError(t("No se copia ni se mueve un punto de montaje: %s", "Refusing to copy or move a mount point: %s") % raw)
        _check_tree_target(st, parent_real, name, dst_real, name)
        raw_items.append({"path": abs_src, "name": name, "parent_real": parent_real,
                          "st": st, "entry": os.path.normpath(os.path.join(parent_real, name)),
                          "target": os.path.normpath(os.path.join(dst_real, name))})
    _validate_target_relations(dst_fd, dst_real, raw_items)
    items = []
    conflicts = []
    planned = set()
    for it in raw_items:
        name = it["name"]
        target = it["target"]
        exists = _lexists_at(dst_fd, name)
        if kind == "move" and conflict == "overwrite" and exists:
            target_st = os.stat(name, dir_fd=dst_fd, follow_symlinks=False)
            if (it["st"].st_dev, it["st"].st_ino) == (target_st.st_dev, target_st.st_ino):
                raise ValueError(t("El origen y el destino son el mismo archivo.",
                                   "The source and destination are the same file."))
        if conflict is None:
            effective = "noreplace"
            if exists:
                conflicts.append(target)
        elif conflict == "skip":
            effective = "skip"
        elif conflict == "overwrite":
            effective = "overwrite"
        elif conflict == "rename":
            effective = "rename"
        else:  # ask
            if exists:
                effective = "overwrite" if _ask_replace(target, out) else "skip"
            else:
                effective = "noreplace"
        if effective == "overwrite" and exists:
            target_st = os.stat(name, dir_fd=dst_fd, follow_symlinks=False)
            if stat.S_ISDIR(target_st.st_mode) and _tree_has_mount(dst_fd, name):
                raise ValueError(t("El destino contiene un punto de montaje; no se sobrescribe.",
                                   "The destination contains a mount point; refusing to overwrite it."))
            if stat.S_ISLNK(target_st.st_mode) or stat.S_ISDIR(target_st.st_mode):
                tst_real = os.path.realpath(target)
                if any(_same_or_within(it["entry"], tst_real) for it in raw_items):
                    raise ValueError(t("El destino es un enlace o alias de un origen o antecesor; se rechaza.",
                                       "The destination is a symlink/alias of a source or ancestor; refusing."))
        if effective == "noreplace":
            if name in planned:
                conflicts.append(target)
            planned.add(name)
        items.append({"path": it["path"], "name": name, "parent_real": it["parent_real"],
                      "effective": effective, "target": target})
    if conflicts:
        raise ConflictError(conflicts)
    return items


def copy_paths(sources, dest_dir, conflict=None, out=None):
    stream = out if out is not None else sys.stdout
    _check_cancel()
    dst_real, dst_fd = _resolve_dest_dir(dest_dir)
    try:
        _cleanup_stale_temps(dst_fd)
        items = _preflight(sources, dst_real, dst_fd, conflict, "copy", stream)
        results = []
        result_lines = []
        for item in items:
            _check_cancel()
            name = item["name"]
            target = item["target"]
            effective = item["effective"]
            if effective == "skip" and _lexists_at(dst_fd, name):
                result_lines.append("SKIPPED " + target)
                results.append(("skipped", target))
                continue
            src_fd, src_name, src_st, src_parent_real = _open_source(item["path"])
            try:
                _check_tree_target(src_st, src_parent_real, src_name, dst_real, name)
                total = _measure_at(src_fd, src_name)
                progress = _Progress(total, target, stream)
                manifest = {}
                tmp, manifest = _copy_to_temp(src_fd, src_name, dst_fd, "copy", progress, manifest)
                moved = False
                try:
                    _verify_node(src_fd, src_name, dst_fd, tmp, manifest)
                    _check_cancel()
                    progress.finish()
                    final_name = _commit_temp(dst_fd, dst_real, tmp, name, effective)
                    if final_name is None:
                        _remove_temp(dst_fd, tmp)
                        tmp = None
                        result_lines.append("SKIPPED " + target)
                        results.append(("skipped", target))
                        continue
                    tmp = None
                    moved = True
                    final_target = os.path.join(dst_real, final_name)
                    result_lines.append("COPIED " + final_target)
                    results.append(("copied", final_target))
                finally:
                    if not moved and tmp is not None:
                        _remove_temp(dst_fd, tmp)
            finally:
                os.close(src_fd)
        for line in result_lines:
            _emit(stream, line)
        return results
    finally:
        os.close(dst_fd)


def _move_same_fs(src_fd, src_name, dst_fd, dst_real, name, effective):
    """Rename within one filesystem. Returns final basename, None for a skip
    race, or raises _CrossDevice so the caller can copy+verify+remove."""
    target = os.path.join(dst_real, name)
    if effective == "rename":
        while True:
            candidate = _unique_name_at(dst_fd, name, "rename")
            try:
                _renameat2(src_name, candidate, src_fd, dst_fd)
                _fsync_dir(src_fd)
                _fsync_dir(dst_fd)
                return candidate
            except OSError as exc:
                if exc.errno == errno.EEXIST:
                    continue
                if exc.errno in (errno.EXDEV, errno.EOPNOTSUPP, errno.ENOSYS):
                    raise _CrossDevice() from None
                raise
    if effective == "skip":
        if _lexists_at(dst_fd, name):
            return None
        try:
            _renameat2(src_name, name, src_fd, dst_fd)
            _fsync_dir(src_fd)
            _fsync_dir(dst_fd)
            return name
        except OSError as exc:
            if exc.errno == errno.EEXIST:
                return None
            if exc.errno in (errno.EXDEV, errno.EOPNOTSUPP, errno.ENOSYS):
                raise _CrossDevice() from None
            raise
    if effective == "overwrite":
        try:
            dst_st = os.stat(name, dir_fd=dst_fd, follow_symlinks=False)
        except FileNotFoundError:
            try:
                _renameat2(src_name, name, src_fd, dst_fd)
                _fsync_dir(src_fd)
                _fsync_dir(dst_fd)
                return name
            except OSError as exc:
                if exc.errno == errno.EEXIST:
                    dst_st = os.stat(name, dir_fd=dst_fd, follow_symlinks=False)
                elif exc.errno in (errno.EXDEV, errno.EOPNOTSUPP, errno.ENOSYS):
                    raise _CrossDevice() from None
                else:
                    raise
        src_st = os.stat(src_name, dir_fd=src_fd, follow_symlinks=False)
        try:
            if not stat.S_ISDIR(dst_st.st_mode) and not stat.S_ISDIR(src_st.st_mode):
                os.replace(src_name, name, src_dir_fd=src_fd, dst_dir_fd=dst_fd)
                _fsync_dir(src_fd)
                _fsync_dir(dst_fd)
                return name
            backup = _temp_name("backup")
            while _lexists_at(dst_fd, backup):
                backup = _temp_name("backup")
            os.rename(name, backup, src_dir_fd=dst_fd, dst_dir_fd=dst_fd)
            try:
                os.rename(src_name, name, src_dir_fd=src_fd, dst_dir_fd=dst_fd)
            except Exception:
                try:
                    os.rename(backup, name, src_dir_fd=dst_fd, dst_dir_fd=dst_fd)
                    _fsync_dir(dst_fd)
                except OSError:
                    pass
                raise
            _fsync_dir(src_fd)
            _fsync_dir(dst_fd)
            try:
                _remove_entry_at(dst_fd, backup)
            except Exception as exc:
                raise ValueError(t("El origen se movió, pero no se pudo eliminar la copia de seguridad anterior (%s); se conserva para recuperación.",
                                   "The source was moved, but the previous backup (%s) could not be removed; it is kept for recovery.") % backup) from exc
            _fsync_dir(dst_fd)
            return name
        except OSError as exc:
            if exc.errno == errno.EXDEV:
                raise _CrossDevice() from None
            raise
    try:
        _renameat2(src_name, name, src_fd, dst_fd)
        _fsync_dir(src_fd)
        _fsync_dir(dst_fd)
        return name
    except OSError as exc:
        if exc.errno == errno.EEXIST:
            raise ConflictError([target]) from None
        if exc.errno in (errno.EXDEV, errno.EOPNOTSUPP, errno.ENOSYS):
            raise _CrossDevice() from None
        raise


def _delete_source_verified(src_fd, src_name, manifest):
    """Verify source identity/content once more, quarantine by atomic rename,
    verify the quarantine again, then delete. On any uncertainty the original
    bytes are kept (at the original name or at the quarantine name)."""
    _check_cancel()
    _verify_node(src_fd, src_name, src_fd, src_name, manifest)
    tomb = _temp_name("moved")
    while _lexists_at(src_fd, tomb):
        tomb = _temp_name("moved")
    _renameat2(src_name, tomb, src_fd, src_fd)
    _fsync_dir(src_fd)
    try:
        _verify_into(src_fd, tomb, manifest, "", True, True, True)
    except Exception as exc:
        restored = False
        if not _lexists_at(src_fd, src_name):
            try:
                _renameat2(tomb, src_name, src_fd, src_fd)
                _fsync_dir(src_fd)
                restored = True
            except OSError:
                restored = False
        where = os.path.join(os.path.realpath("/proc/self/fd/%d" % src_fd), src_name if restored else tomb)
        raise SourceChangedError(t("El origen cambió durante la verificación final; no se eliminó. Se conserva en %s. %s",
                                   "The source changed during final verification; it was not deleted. It is kept at %s. %s") % (where, exc)) from exc
    try:
        _remove_entry_at(src_fd, tomb)
    except Exception as exc:
        where = os.path.join(os.path.realpath("/proc/self/fd/%d" % src_fd), tomb)
        raise ValueError(t("El destino se completó, pero no se pudo eliminar el origen de forma segura; los datos restantes se conservan en %s.",
                           "The destination completed, but the source could not be safely removed; remaining data is kept at %s.") % where) from exc
    _fsync_dir(src_fd)


def _move_cross_fs(src_fd, src_name, dst_fd, dst_real, name, effective, target, stream):
    if effective == "skip" and _lexists_at(dst_fd, name):
        return None
    total = _measure_at(src_fd, src_name)
    progress = _Progress(total, target, stream)
    manifest = {}
    tmp, manifest = _copy_to_temp(src_fd, src_name, dst_fd, "move", progress, manifest)
    try:
        _verify_node(src_fd, src_name, dst_fd, tmp, manifest)
        _check_cancel()
        progress.finish()
        final_name = _commit_temp(dst_fd, dst_real, tmp, name, effective)
        if final_name is None:
            _remove_temp(dst_fd, tmp)
            tmp = None
            return None
        tmp = None
        try:
            _delete_source_verified(src_fd, src_name, manifest)
        except Exception as exc:
            raise ValueError(t("Destino completado en %s, pero la operación quedó incompleta: no se eliminó el origen con seguridad y se conserva. %s",
                               "Destination completed at %s, but the operation is incomplete: the source was not deleted safely and is kept. %s") % (os.path.join(dst_real, final_name), exc)) from exc
        return final_name
    finally:
        if tmp is not None:
            _remove_temp(dst_fd, tmp)


def move_paths(sources, dest_dir, conflict=None, out=None):
    stream = out if out is not None else sys.stdout
    _check_cancel()
    dst_real, dst_fd = _resolve_dest_dir(dest_dir)
    try:
        _cleanup_stale_temps(dst_fd)
        items = _preflight(sources, dst_real, dst_fd, conflict, "move", stream)
        results = []
        result_lines = []
        for item in items:
            _check_cancel()
            name = item["name"]
            target = item["target"]
            effective = item["effective"]
            if effective == "skip" and _lexists_at(dst_fd, name):
                result_lines.append("SKIPPED " + target)
                results.append(("skipped", target))
                continue
            src_fd, src_name, src_st, src_parent_real = _open_source(item["path"])
            try:
                _check_tree_target(src_st, src_parent_real, src_name, dst_real, name)
                if effective == "overwrite" and _lexists_at(dst_fd, name):
                    tst = os.stat(name, dir_fd=dst_fd, follow_symlinks=False)
                    if (src_st.st_dev, src_st.st_ino) == (tst.st_dev, tst.st_ino):
                        raise ValueError(t("El origen y el destino son el mismo archivo.",
                                           "The source and destination are the same file."))
                final_name = None
                if _same_device(src_st, dst_fd):
                    try:
                        final_name = _move_same_fs(src_fd, src_name, dst_fd, dst_real,
                                                   name, effective)
                    except _CrossDevice:
                        final_name = _move_cross_fs(src_fd, src_name, dst_fd, dst_real,
                                                    name, effective, target, stream)
                else:
                    final_name = _move_cross_fs(src_fd, src_name, dst_fd, dst_real,
                                                name, effective, target, stream)
                if final_name is None:
                    result_lines.append("SKIPPED " + target)
                    results.append(("skipped", target))
                    continue
                final_target = os.path.join(dst_real, final_name)
                result_lines.append("MOVED " + final_target)
                results.append(("moved", final_target))
            finally:
                os.close(src_fd)
        for line in result_lines:
            _emit(stream, line)
        return results
    finally:
        os.close(dst_fd)


def duplicate_path(path, out=None):
    stream = out if out is not None else sys.stdout
    _check_cancel()
    abs_src = _arg_path(path, "origen")
    if _is_root_path(abs_src):
        raise ValueError(t("No se puede duplicar la raíz del sistema.",
                           "Refusing to duplicate the filesystem root."))
    parent_fd, name, st, parent_real = _open_source(abs_src)
    try:
        if not (stat.S_ISREG(st.st_mode) or stat.S_ISDIR(st.st_mode) or stat.S_ISLNK(st.st_mode)):
            raise ValueError(t("Tipo de archivo no soportado.", "Unsupported file type."))
        if _is_mountpoint_path(abs_src) or (stat.S_ISDIR(st.st_mode) and _tree_has_mount(parent_fd, name)):
            raise ValueError(t("No se duplica un punto de montaje.", "Refusing to duplicate a mount point."))
        _cleanup_stale_temps(parent_fd)
        target_name = _unique_name_at(parent_fd, name, "copy")
        target = os.path.join(parent_real, target_name)
        total = _measure_at(parent_fd, name)
        progress = _Progress(total, target, stream)
        manifest = {}
        tmp, manifest = _copy_to_temp(parent_fd, name, parent_fd, "copy", progress, manifest)
        moved = False
        try:
            _verify_node(parent_fd, name, parent_fd, tmp, manifest)
            progress.finish()
            _check_cancel()
            while True:
                try:
                    _renameat2(tmp, target_name, parent_fd, parent_fd)
                    _fsync_dir(parent_fd)
                    moved = True
                    tmp = None
                    break
                except OSError as exc:
                    if exc.errno != errno.EEXIST:
                        raise
                    target_name = _unique_name_at(parent_fd, name, "copy")
                    target = os.path.join(parent_real, target_name)
                    progress.path = target
        finally:
            if not moved and tmp is not None:
                _remove_temp(parent_fd, tmp)
        _emit(stream, "DUPLICATED " + target)
        return target
    finally:
        os.close(parent_fd)


def make_dir(parent, name, out=None):
    _check_cancel()
    name = _valid_name(name)
    parent_real, parent_fd = _open_parent_dir(parent)
    try:
        path = os.path.join(parent_real, name)
        try:
            os.mkdir(name, 0o777, dir_fd=parent_fd)
        except FileExistsError:
            raise ConflictError([path]) from None
        _fsync_dir(parent_fd)
        return path
    finally:
        os.close(parent_fd)


def touch_file(parent, name, out=None):
    _check_cancel()
    name = _valid_name(name)
    parent_real, parent_fd = _open_parent_dir(parent)
    try:
        path = os.path.join(parent_real, name)
        created = False
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | _NOFOLLOW | _CLOEXEC
        try:
            fd = os.open(name, flags, 0o666, dir_fd=parent_fd)
            try:
                os.fsync(fd)
            finally:
                os.close(fd)
            _fsync_dir(parent_fd)
            created = True
        except FileExistsError:
            try:
                os.utime(name, None, dir_fd=parent_fd, follow_symlinks=False)
            except NotImplementedError:
                os.utime(path, None)
            _fsync_dir(parent_fd)
        return path, created
    finally:
        os.close(parent_fd)


def _unescape_mountinfo(field):
    return re.sub(r"\\([0-7]{3})", lambda m: chr(int(m.group(1), 8)), field)


def _read_mountinfo():
    entries = []
    try:
        with open("/proc/self/mountinfo", "r", encoding="utf-8", errors="replace") as fh:
            for line in fh:
                parts = line.split()
                try:
                    sep = parts.index("-")
                except ValueError:
                    continue
                if sep < 5 or len(parts) < sep + 2:
                    continue
                mountpoint = os.path.normpath(_unescape_mountinfo(parts[4]))
                fstype = parts[sep + 1]
                source = _unescape_mountinfo(parts[sep + 2]) if len(parts) > sep + 2 else ""
                entries.append((mountpoint, fstype, source))
    except OSError:
        pass
    return entries


def _mount_for_path(path):
    real = os.path.realpath(path)
    best = None
    for mountpoint, fstype, source in _read_mountinfo():
        if real == mountpoint or _is_within(real, mountpoint):
            if best is None or len(mountpoint) > len(best[0]):
                best = (mountpoint, fstype, source)
    return best


def _mount_entry(path):
    norm = os.path.normpath(path)
    candidates = {norm, os.path.realpath(norm)}
    found = None
    for mountpoint, fstype, source in _read_mountinfo():
        if mountpoint in candidates:
            found = (mountpoint, source, fstype)
    return found


def _type_name(mode):
    if stat.S_ISREG(mode):
        return "file"
    if stat.S_ISDIR(mode):
        return "directory"
    if stat.S_ISLNK(mode):
        return "symlink"
    if stat.S_ISFIFO(mode):
        return "fifo"
    if stat.S_ISSOCK(mode):
        return "socket"
    if stat.S_ISCHR(mode):
        return "char"
    if stat.S_ISBLK(mode):
        return "block"
    return "other"


def properties(path):
    _check_cancel()
    abs_path = _arg_path(path, "elemento")
    try:
        st = os.lstat(abs_path)
    except OSError as exc:
        raise ValueError(t("El elemento ya no está disponible.", "This item is no longer available.")) from exc
    try:
        owner = pwd.getpwuid(st.st_uid).pw_name
    except KeyError:
        owner = str(st.st_uid)
    try:
        group = grp.getgrgid(st.st_gid).gr_name
    except KeyError:
        group = str(st.st_gid)
    modified = datetime.datetime.fromtimestamp(
        st.st_mtime, datetime.timezone.utc).replace(microsecond=0).isoformat()
    data = {
        "type": _type_name(st.st_mode),
        "size": str(st.st_size),
        "mode": format(stat.S_IMODE(st.st_mode), "04o"),
        "owner": owner,
        "group": group,
        "modified": modified,
        "inode": str(st.st_ino),
        "nlink": str(st.st_nlink),
    }
    if stat.S_ISLNK(st.st_mode):
        try:
            data["target"] = os.readlink(abs_path)
        except OSError:
            data["target"] = ""
    if stat.S_ISDIR(st.st_mode):
        try:
            data["entries"] = str(len(os.listdir(abs_path)))
        except OSError:
            pass
    probe = os.path.realpath(os.path.dirname(abs_path)) if stat.S_ISLNK(st.st_mode) else os.path.realpath(abs_path)
    mount = _mount_for_path(probe)
    data["filesystem"] = mount[1] if mount else "unknown"
    return data


def _block_disk_and_removable(device):
    base = os.path.basename(device)
    sysdir = os.path.join("/sys/class/block", base)
    if not os.path.exists(sysdir):
        raise ValueError(t("El dispositivo no es un dispositivo de bloque.",
                           "The device is not a block device."))
    disk_base = base
    real = os.path.realpath(sysdir)
    if os.path.exists(os.path.join(sysdir, "partition")):
        disk_base = os.path.basename(os.path.dirname(real))
    disk = "/dev/" + disk_base
    removable = False
    try:
        with open(os.path.join("/sys/class/block", disk_base, "removable"),
                  "r", encoding="utf-8") as fh:
            removable = fh.read().strip() == "1"
    except OSError:
        pass
    if not removable:
        info = _run_quiet(["lsblk", "-dn", "-o", "RM,TRAN", disk], 3).lower().split()
        if "1" in info or "usb" in info:
            removable = True
    return disk, removable


def eject_mount(mount, out=None):
    stream = out if out is not None else sys.stdout
    _check_cancel()
    if not isinstance(mount, str) or not mount or "\x00" in mount:
        raise ValueError(t("El punto de montaje no es válido.", "The mount point is invalid."))
    abs_mount = os.path.abspath(mount)
    if _is_root_path(abs_mount):
        raise ValueError(t("No se puede expulsar la raíz del sistema.",
                           "Refusing to eject the filesystem root."))
    entry = _mount_entry(abs_mount)
    if entry is None:
        raise ValueError(t("La ruta no es un punto de montaje.", "The path is not a mount point."))
    mountpoint, source, _fstype = entry
    if not source.startswith("/dev/"):
        raise ValueError(t("Este punto de montaje no corresponde a un dispositivo expulsable.",
                           "This mount point is not backed by an ejectable device."))
    is_loop = source.startswith("/dev/loop")
    disk = None
    if is_loop:
        pass
    else:
        disk, removable = _block_disk_and_removable(source)
        if not removable:
            raise ValueError(t("Se rechaza expulsar un dispositivo no extraíble.",
                               "Refusing to eject a non-removable device."))
    try:
        done = subprocess.run(
            ["udisksctl", "unmount", "-b", source, "--no-user-interaction"],
            stdin=subprocess.DEVNULL, capture_output=True, text=True, errors="replace",
            timeout=MOUNT_TIMEOUT)
    except (OSError, subprocess.SubprocessError) as exc:
        raise ValueError(str(exc)) from exc
    detail = ((done.stdout or "") + (done.stderr or "")).strip()
    if done.returncode != 0:
        raise ValueError(detail or t("No se pudo desmontar el dispositivo.",
                                     "Could not unmount the device."))
    if is_loop:
        cmd = ["udisksctl", "loop-delete", "-b", source, "--no-user-interaction"]
    else:
        cmd = ["udisksctl", "power-off", "-b", disk, "--no-user-interaction"]
    try:
        done = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                              errors="replace", timeout=MOUNT_TIMEOUT)
    except (OSError, subprocess.SubprocessError) as exc:
        raise ValueError(str(exc)) from exc
    detail = ((done.stdout or "") + (done.stderr or "")).strip()
    if done.returncode != 0:
        raise ValueError(detail or t("El dispositivo se desmontó, pero no se pudo expulsar.",
                                     "The device was unmounted, but could not be ejected."))
    _emit(stream, "EJECTED " + mountpoint)
    return mountpoint


def search(root, query, limit=SEARCH_DEFAULT_LIMIT, max_depth=None, out=None):
    stream = out if out is not None else sys.stdout
    if not isinstance(root, str) or not root or "\x00" in root:
        raise ValueError(t("La carpeta de búsqueda no es válida.", "The search folder is invalid."))
    if not isinstance(query, str) or not query or "\x00" in query:
        raise ValueError(t("La consulta de búsqueda no es válida.", "The search query is invalid."))
    if isinstance(limit, bool) or not isinstance(limit, int) or limit < 1:
        raise ValueError(t("El límite de resultados no es válido.", "The result limit is invalid."))
    if max_depth is not None and (isinstance(max_depth, bool) or not isinstance(max_depth, int)
                                  or max_depth < 1):
        raise ValueError(t("La profundidad máxima no es válida.", "The maximum depth is invalid."))
    _check_cancel()
    root_abs = os.path.realpath(os.path.abspath(root))
    try:
        st = os.stat(root_abs)
    except OSError as exc:
        raise ValueError(t("La carpeta de búsqueda no está disponible.",
                           "The search folder is not available.")) from exc
    if not stat.S_ISDIR(st.st_mode):
        raise ValueError(t("La búsqueda necesita una carpeta.", "Search needs a folder."))
    needle = query.casefold()
    seen_dirs = {(st.st_dev, st.st_ino)}
    stack = [(root_abs, 1)]
    count = 0
    checked = 0
    while stack:
        _check_cancel()
        directory, depth = stack.pop()
        try:
            with os.scandir(directory) as it:
                entries = sorted(it, key=lambda entry: entry.name)
        except OSError:
            continue
        subdirs = []
        for entry in entries:
            checked += 1
            if checked % 64 == 0:
                _check_cancel()
            if needle in entry.name.casefold():
                count += 1
                _emit(stream, "RESULT " + os.path.join(directory, entry.name))
                if count >= limit:
                    return count
            try:
                if entry.is_dir(follow_symlinks=False):
                    if max_depth is not None and depth >= max_depth:
                        continue
                    est = entry.stat(follow_symlinks=False)
                    key = (est.st_dev, est.st_ino)
                    if key in seen_dirs:
                        continue
                    seen_dirs.add(key)
                    subdirs.append((os.path.join(directory, entry.name), depth + 1))
            except OSError:
                continue
        _check_cancel()
        for sub in reversed(subdirs):
            stack.append(sub)
    return count


def _parse_new_args(op, args):
    conflict = None
    limit = SEARCH_DEFAULT_LIMIT
    max_depth = None
    positional = []
    index = 0
    while index < len(args):
        arg = args[index]
        if arg == "--":
            positional.extend(args[index + 1:])
            break
        if arg == "--conflict" or arg.startswith("--conflict="):
            if op not in ("copy", "move"):
                raise ValueError(t("--conflict solo se usa con copy o move.",
                                   "--conflict is only valid for copy or move."))
            if conflict is not None:
                raise ValueError(t("--conflict se indicó más de una vez.",
                                   "--conflict was given more than once."))
            if arg == "--conflict":
                index += 1
                if index >= len(args):
                    raise ValueError(t("Falta el valor de --conflict.", "--conflict needs a value."))
                value = args[index]
            else:
                value = arg.split("=", 1)[1]
            value = value.strip().lower()
            if value not in CONFLICT_POLICIES:
                raise ValueError(t("Política de conflicto no válida: %s", "Invalid conflict policy: %s") % value)
            conflict = value
            index += 1
            continue
        if arg in ("--limit", "--depth") or arg.startswith("--limit=") or arg.startswith("--depth="):
            if op != "search":
                raise ValueError(t("Opción no válida para esta operación.", "Option not valid for this operation."))
            key = arg.split("=", 1)[0]
            if arg in ("--limit", "--depth"):
                index += 1
                if index >= len(args):
                    raise ValueError(t("Falta el valor de %s.", "%s needs a value.") % key)
                value = args[index]
            else:
                value = arg.split("=", 1)[1]
            if not re.match(r"^[0-9]+$", value or ""):
                raise ValueError(t("Valor numérico no válido para %s.", "Invalid numeric value for %s.") % key)
            number = int(value)
            if key == "--limit":
                if number < 1:
                    raise ValueError(t("Límite de resultados fuera de rango.", "Result limit out of range."))
                limit = number
            else:
                if number < 1:
                    raise ValueError(t("La profundidad debe ser al menos 1.", "Depth must be at least 1."))
                max_depth = number
            index += 1
            continue
        if arg.startswith("--"):
            raise ValueError(t("Opción desconocida: %s", "Unknown option: %s") % arg)
        positional.append(arg)
        index += 1
    return conflict, limit, max_depth, positional


def _run_cli(op, args):
    try:
        conflict, limit, max_depth, pos = _parse_new_args(op, args)
        if op == "copy":
            if len(pos) < 2:
                raise ValueError(t("Uso: copy [--conflict=MODO] ORIGEN... DESTINO",
                                   "Usage: copy [--conflict=MODE] SOURCE... DESTDIR"))
            copy_paths(pos[:-1], pos[-1], conflict=conflict)
        elif op == "move":
            if len(pos) < 2:
                raise ValueError(t("Uso: move [--conflict=MODO] ORIGEN... DESTINO",
                                   "Usage: move [--conflict=MODE] SOURCE... DESTDIR"))
            move_paths(pos[:-1], pos[-1], conflict=conflict)
        elif op == "duplicate":
            if len(pos) != 1:
                raise ValueError(t("Uso: duplicate RUTA", "Usage: duplicate PATH"))
            duplicate_path(pos[0])
        elif op == "mkdir":
            if len(pos) != 2:
                raise ValueError(t("Uso: mkdir CARPETA NOMBRE", "Usage: mkdir PARENT NAME"))
            _emit(None, "CREATED " + make_dir(pos[0], pos[1]))
        elif op == "touch":
            if len(pos) != 2:
                raise ValueError(t("Uso: touch CARPETA NOMBRE", "Usage: touch PARENT NAME"))
            path, created = touch_file(pos[0], pos[1])
            _emit(None, ("CREATED " if created else "TOUCHED ") + path)
        elif op == "properties":
            if len(pos) != 1:
                raise ValueError(t("Uso: properties RUTA", "Usage: properties PATH"))
            for key, value in properties(pos[0]).items():
                _emit(None, "%s=%s" % (key, value))
        elif op == "eject":
            if len(pos) != 1:
                raise ValueError(t("Uso: eject MONTAJE", "Usage: eject MOUNT"))
            eject_mount(pos[0])
        elif op == "search":
            if len(pos) != 2:
                raise ValueError(t("Uso: search CARPETA CONSULTA [--limit N] [--depth N]",
                                   "Usage: search ROOT QUERY [--limit N] [--depth N]"))
            search(pos[0], pos[1], limit=limit, max_depth=max_depth)
        else:
            raise ValueError(t("Acción desconocida.", "Unknown action."))
        return 0
    except ConflictError as exc:
        for path in exc.paths:
            _emit(None, "CONFLICT " + path)
        return 4
    except CancelledError as exc:
        message = str(exc)
        print("CANCELLED" + (" " + message if message else ""), file=sys.stderr, flush=True)
        return 2
    except (ValueError, OSError) as exc:
        print("ERROR " + str(exc), file=sys.stderr, flush=True)
        return 1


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
            return inspect_appimage(path)
        if is_iso(path):
            return mount_iso(path)
        raise ValueError(t("Solo se pueden montar imágenes ISO; los AppImage se inspeccionan sin ejecutarse.",
                           "Only ISO images can be mounted; AppImages are inspected without being executed."))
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
    if len(sys.argv) > 1 and sys.argv[1] in NEW_OPS:
        sys.exit(_run_cli(sys.argv[1], sys.argv[2:]))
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
