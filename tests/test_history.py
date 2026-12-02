import tempfile
import unittest
from pathlib import Path

from PIL import Image

from history import MAX_ENTRIES, History


class HistoryTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.history = History(Path(self.tmp.name) / "historial")

    def tearDown(self):
        self.tmp.cleanup()

    def test_vacio_si_no_existe_la_carpeta(self):
        self.assertEqual(self.history.entries(), [])

    def test_guarda_y_lee(self):
        self.history.add(Image.new("RGB", (40, 20), "white"), "hola\nmundo")
        [entry] = self.history.entries()
        self.assertEqual(entry.text(), "hola\nmundo")
        self.assertEqual(entry.image().size, (40, 20))

    def test_conserva_solo_las_ultimas(self):
        for i in range(MAX_ENTRIES + 3):
            self.history.add(Image.new("RGB", (4, 4)), f"captura {i}")
        entries = self.history.entries()
        self.assertEqual(len(entries), MAX_ENTRIES)
        self.assertEqual(entries[0].text(), f"captura {MAX_ENTRIES + 2}")  # la mas reciente primero

    def test_borrar_todo(self):
        self.history.add(Image.new("RGB", (4, 4)), "x")
        self.history.clear()
        self.assertEqual(self.history.entries(), [])
        self.assertEqual(list(self.history.folder.iterdir()), [])


if __name__ == "__main__":
    unittest.main()
