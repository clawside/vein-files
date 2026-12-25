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


if __name__ == "__main__":
    main()
