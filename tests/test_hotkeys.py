import unittest

from hotkeys import (
    DEFAULT_HOTKEYS, MOD_ALT, MOD_CONTROL, MOD_SHIFT, format_hotkey, key_name, parse_hotkey,
)


class HotkeyTest(unittest.TestCase):
    def test_parse(self):
        self.assertEqual(parse_hotkey("Ctrl+Shift+S"), (MOD_CONTROL | MOD_SHIFT, ord("S")))
        self.assertEqual(parse_hotkey("alt+f2"), (MOD_ALT, 0x71))

    def test_ida_y_vuelta(self):
        for text in list(DEFAULT_HOTKEYS.values()) + ["Ctrl+Alt+1", "Alt+Shift+F12", "Win+Shift+Q"]:
            self.assertEqual(format_hotkey(*parse_hotkey(text)), text)

    def test_rechaza_invalidos(self):
        for text in ["S", "Shift+S", "Ctrl+Enter", "Ctrl+F13", "Hyper+S"]:
            with self.assertRaises(ValueError, msg=text):
                parse_hotkey(text)

    def test_key_name(self):
        self.assertEqual(key_name(0x41), "A")
        self.assertEqual(key_name(0x7B), "F12")
        self.assertIsNone(key_name(0x11))  # Ctrl solo


if __name__ == "__main__":
    unittest.main()
