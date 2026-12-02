import unittest

from updates import is_newer


class IsNewerTest(unittest.TestCase):
    def test_compara_versiones(self):
        self.assertTrue(is_newer("v1.0.1", "1.0.0"))
        self.assertTrue(is_newer("1.10.0", "1.9.0"))  # numerico, no alfabetico
        self.assertFalse(is_newer("v1.0.0", "1.0.0"))
        self.assertFalse(is_newer("0.9.0", "1.0.0"))

    def test_etiqueta_invalida(self):
        self.assertFalse(is_newer("ultima", "1.0.0"))
        self.assertFalse(is_newer("", "1.0.0"))


if __name__ == "__main__":
    unittest.main()
