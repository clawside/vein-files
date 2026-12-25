"""Diálogos de escritorio para Vein Files en Linux."""
import ctypes
import os
import sys
from gi.repository import Gio, GLib


def rename(path, name):
    if name in ("", ".", "..") or "/" in name or "\x00" in name:
        raise ValueError("Escribe un nombre válido sin barras.")
    target = os.path.join(os.path.dirname(path), name)
    if path == target:
        return
    # RENAME_NOREPLACE impide sustituir incluso un enlace simbólico roto.
    fn = ctypes.CDLL(None, use_errno=True).renameat2
    fn.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint]
    if fn(-100, os.fsencode(path), -100, os.fsencode(target), 1):
        err = ctypes.get_errno()
        raise OSError(err, os.strerror(err), target)


def perform(op, path):
    if not os.path.isabs(path) or not os.path.basename(path) or not os.path.lexists(path):
        raise ValueError("El elemento ya no está disponible.")
    item = Gio.File.new_for_path(path)
    if op == "open":
        return Gio.AppInfo.launch_default_for_uri(item.get_uri(), None)
    if op == "edit":
        if not os.path.isfile(path):
            raise ValueError("Selecciona un archivo de texto.")
        mime = item.query_info("standard::content-type", Gio.FileQueryInfoFlags.NONE, None).get_content_type()
        if not Gio.content_type_is_a(mime, "text/plain"):
            raise ValueError("Para editar este formato, elige Abrir con…")
        editor = Gio.AppInfo.get_default_for_type("text/plain", False)
        if not editor:
            raise ValueError("No hay editor predeterminado. Usa Abrir con…")
        return editor.launch([item], None)
    if op == "choose":
        dlg = Gtk.AppChooserDialog.new(None, Gtk.DialogFlags.MODAL, item)
        dlg.get_widget().set_show_all(True)
        if dlg.run() != Gtk.ResponseType.OK:
            return False
        app = dlg.get_app_info()
        return app is not None and app.launch([item], None)
    if op == "rename":
        dlg = Gtk.Dialog(title="Renombrar · Vein Files")
        dlg.add_button("Cancelar", Gtk.ResponseType.CANCEL)
        dlg.add_button("Renombrar", Gtk.ResponseType.OK)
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
        dlg = Gtk.MessageDialog(message_type=Gtk.MessageType.QUESTION,
                                text="¿Enviar este elemento a la Papelera?")
        dlg.format_secondary_text(path)
        dlg.add_button("Cancelar", Gtk.ResponseType.CANCEL)
        dlg.add_button("Enviar a la Papelera", Gtk.ResponseType.OK)
        dlg.set_default_response(Gtk.ResponseType.CANCEL)
        if dlg.run() != Gtk.ResponseType.OK:
            return False
        return item.trash(None)
    raise ValueError("Acción desconocida.")


if __name__ == "__main__":
    import gi
    gi.require_version("Gtk", "3.0")
    from gi.repository import Gtk
    if not Gtk.init_check()[0]:
        sys.exit(1)
    try:
        sys.exit(0 if perform(*sys.argv[1:]) else 2)
    except (GLib.Error, OSError, ValueError) as exc:
        dlg = Gtk.MessageDialog(message_type=Gtk.MessageType.ERROR, buttons=Gtk.ButtonsType.CLOSE,
                                text="No se completó la acción")
        dlg.format_secondary_text(str(exc))
        dlg.run()
        sys.exit(2)
