"""Atajos de teclado globales (funcionan aunque la app esté en segundo plano)."""

from __future__ import annotations

import ctypes
import queue
import threading
from ctypes import wintypes

MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_WIN = 0x0008
MOD_NOREPEAT = 0x4000

WM_HOTKEY = 0x0312
WM_QUIT = 0x0012

DEFAULT_HOTKEYS = {"region": "Ctrl+Shift+S", "full": "Ctrl+Shift+F", "window": "Ctrl+Shift+W"}

_MODIFIERS = {"CTRL": MOD_CONTROL, "ALT": MOD_ALT, "SHIFT": MOD_SHIFT, "WIN": MOD_WIN}
_MODIFIER_ORDER = ["Win", "Ctrl", "Alt", "Shift"]  # orden habitual en Windows: Win+Shift+S


def key_name(vk: int) -> str | None:
    """Nombre de una tecla admitida en un atajo (letra, numero o F1-F12)."""
    if 0x41 <= vk <= 0x5A or 0x30 <= vk <= 0x39:
        return chr(vk)
    if 0x70 <= vk <= 0x7B:
        return f"F{vk - 0x6F}"
    return None


def format_hotkey(modifiers: int, vk: int) -> str:
    parts = [name for name in _MODIFIER_ORDER if modifiers & _MODIFIERS[name.upper()]]
    return "+".join(parts + [key_name(vk) or "?"])


def parse_hotkey(text: str) -> tuple[int, int]:
    """'Ctrl+Shift+S' -> (modificadores, codigo de tecla). Lanza ValueError si no es valido."""
    *mods, key = [part.strip() for part in text.split("+")]
    modifiers = 0
    for mod in mods:
        if mod.upper() not in _MODIFIERS:
            raise ValueError(f"Modificador desconocido: {mod}")
        modifiers |= _MODIFIERS[mod.upper()]
    key = key.upper()
    if len(key) == 1 and (key.isascii() and key.isalnum()):
        vk = ord(key)
    elif key.startswith("F") and key[1:].isdigit() and 1 <= int(key[1:]) <= 12:
        vk = 0x6F + int(key[1:])
    else:
        raise ValueError(f"Tecla no admitida: {key}")
    if not modifiers & (MOD_CONTROL | MOD_ALT | MOD_WIN):
        raise ValueError("El atajo debe incluir Ctrl, Alt o Win")
    return modifiers, vk


class HotkeyManager:
    """Registra atajos globales en un hilo propio y encola los eventos disparados.

    La cola se consulta desde el hilo de la interfaz, que es quien ejecuta las acciones.
    """

    def __init__(self) -> None:
        self._bindings: dict[int, tuple[int, int, str]] = {}
        self._events: queue.Queue[str] = queue.Queue()
        self._failed: list[str] = []
        self._thread: threading.Thread | None = None
        self._thread_id: int | None = None
        self._started = threading.Event()
        self._next_id = 1

    def add(self, name: str, modifiers: int, vk: int) -> None:
        self._bindings[self._next_id] = (modifiers, vk, name)
        self._next_id += 1

    def start(self) -> None:
        if self._thread is not None:
            return
        self._thread = threading.Thread(target=self._run, name="hotkeys", daemon=True)
        self._thread.start()
        self._started.wait(5)

    def stop(self) -> None:
        """Libera los atajos. Espera al hilo para que puedan volver a registrarse enseguida."""
        if self._thread_id:
            try:
                ctypes.windll.user32.PostThreadMessageW(self._thread_id, WM_QUIT, 0, 0)
            except Exception:
                pass
        if self._thread is not None:
            self._thread.join(2)

    def poll(self) -> str | None:
        """Devuelve el nombre del atajo pulsado, o None si no hay ninguno pendiente."""
        try:
            return self._events.get_nowait()
        except queue.Empty:
            return None

    @property
    def failed(self) -> list[str]:
        """Atajos que Windows rechazó porque otra aplicación ya los usa."""
        return list(self._failed)

    # ----------------------------------------------------------------- hilo
    def _run(self) -> None:
        user32 = ctypes.windll.user32
        user32.RegisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT]
        user32.RegisterHotKey.restype = wintypes.BOOL
        self._thread_id = ctypes.windll.kernel32.GetCurrentThreadId()

        registered = []
        for hotkey_id, (modifiers, vk, name) in self._bindings.items():
            if user32.RegisterHotKey(None, hotkey_id, modifiers | MOD_NOREPEAT, vk):
                registered.append(hotkey_id)
            else:
                self._failed.append(name)
        self._started.set()

        msg = wintypes.MSG()
        try:
            while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                if msg.message == WM_HOTKEY:
                    binding = self._bindings.get(int(msg.wParam))
                    if binding:
                        self._events.put(binding[2])
        finally:
            for hotkey_id in registered:
                try:
                    user32.UnregisterHotKey(None, hotkey_id)
                except Exception:
                    pass
