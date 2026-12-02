"""Captura de pantalla y selector visual de región (compatible con varios monitores)."""

from __future__ import annotations

import ctypes
import os
import tkinter as tk
from ctypes import wintypes

import mss
from PIL import Image, ImageTk

# (izquierda, arriba, derecha, abajo) en coordenadas del escritorio virtual
Bbox = tuple[int, int, int, int]


# --------------------------------------------------------------------- DPI
def enable_dpi_awareness() -> None:
    """Evita que Windows escale la ventana: las coordenadas coinciden con los píxeles reales."""
    try:
        ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))  # Per-Monitor v2
        return
    except Exception:
        pass
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
        return
    except Exception:
        pass
    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass


def system_dpi() -> int:
    try:
        return int(ctypes.windll.user32.GetDpiForSystem())
    except Exception:
        return 96


# ------------------------------------------------------------------ capturas
def virtual_screen_bbox() -> Bbox:
    with mss.mss() as sct:
        mon = sct.monitors[0]
    return (mon["left"], mon["top"], mon["left"] + mon["width"], mon["top"] + mon["height"])


def grab(bbox: Bbox | None = None) -> Image.Image:
    """Captura el escritorio virtual completo o el rectángulo indicado."""
    if bbox is None:
        bbox = virtual_screen_bbox()
    left, top, right, bottom = bbox
    region = {
        "left": left,
        "top": top,
        "width": max(1, right - left),
        "height": max(1, bottom - top),
    }
    with mss.mss() as sct:
        shot = sct.grab(region)
    return Image.frombytes("RGB", shot.size, shot.bgra, "raw", "BGRX")


def active_window_bbox() -> Bbox | None:
    """Rectángulo de la ventana en primer plano (ignora las ventanas de esta app)."""
    user32 = ctypes.windll.user32
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return None

    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(wintypes.HWND(hwnd), ctypes.byref(pid))
    if pid.value == os.getpid():
        return None

    rect = wintypes.RECT()
    ok = False
    try:
        # DWMWA_EXTENDED_FRAME_BOUNDS = 9: bordes reales, sin la sombra invisible.
        ok = ctypes.windll.dwmapi.DwmGetWindowAttribute(
            wintypes.HWND(hwnd), 9, ctypes.byref(rect), ctypes.sizeof(rect)
        ) == 0
    except Exception:
        ok = False
    if not ok:
        ok = bool(user32.GetWindowRect(wintypes.HWND(hwnd), ctypes.byref(rect)))
    if not ok:
        return None

    vleft, vtop, vright, vbottom = virtual_screen_bbox()
    left = max(vleft, rect.left)
    top = max(vtop, rect.top)
    right = min(vright, rect.right)
    bottom = min(vbottom, rect.bottom)
    if right - left < 8 or bottom - top < 8:
        return None
    return (left, top, right, bottom)


# ------------------------------------------------------- selector de región
class RegionSelector:
    """Superpone la captura congelada y permite arrastrar un rectángulo sobre ella."""

    MIN_SIZE = 6

    def __init__(self, master: tk.Misc, screenshot: Image.Image, origin: tuple[int, int]) -> None:
        self.origin = origin
        self.result: Bbox | None = None
        self._start: tuple[int, int] | None = None

        width, height = screenshot.size
        self.win = tk.Toplevel(master)
        self.win.withdraw()
        self.win.overrideredirect(True)
        self.win.attributes("-topmost", True)
        self.win.configure(bg="black")

        self.canvas = tk.Canvas(
            self.win,
            width=width,
            height=height,
            highlightthickness=0,
            bd=0,
            cursor="crosshair",
            bg="black",
        )
        self.canvas.pack(fill="both", expand=True)

        self.photo = ImageTk.PhotoImage(screenshot)
        self.canvas.create_image(0, 0, anchor="nw", image=self.photo)

        # Cuatro bandas oscuras que dejan iluminada solo la selección.
        self.bands = [
            self.canvas.create_rectangle(
                -1, -1, -1, -1, fill="#000000", stipple="gray50", outline=""
            )
            for _ in range(4)
        ]
        self.rect = self.canvas.create_rectangle(
            0, 0, 0, 0, outline="#4da3ff", width=2, state="hidden"
        )
        self.vline = self.canvas.create_line(0, 0, 0, height, fill="#4da3ff", dash=(4, 4))
        self.hline = self.canvas.create_line(0, 0, width, 0, fill="#4da3ff", dash=(4, 4))
        self.size_bg = self.canvas.create_rectangle(
            0, 0, 0, 0, fill="#1b1f24", outline="", state="hidden"
        )
        self.size_text = self.canvas.create_text(
            0, 0, text="", fill="#ffffff", anchor="nw",
            font=("Segoe UI", 10, "bold"), state="hidden",
        )

        self._draw_hint(width)
        self._cover_all(width, height)
        self._place(origin, width, height)

        self.canvas.bind("<Motion>", self._on_motion)
        self.canvas.bind("<ButtonPress-1>", self._on_press)
        self.canvas.bind("<B1-Motion>", self._on_drag)
        self.canvas.bind("<ButtonRelease-1>", self._on_release)
        self.win.bind("<Escape>", lambda _e: self._cancel())
        self.win.bind("<Button-3>", lambda _e: self._cancel())

    # ---------------------------------------------------------------- ayuda
    def _draw_hint(self, width: int) -> None:
        text = "Arrastra para seleccionar el area   -   Esc o clic derecho para cancelar"
        item = self.canvas.create_text(
            width // 2, 46, text=text, fill="#ffffff",
            font=("Segoe UI", 12, "bold"), anchor="c",
        )
        x1, y1, x2, y2 = self.canvas.bbox(item)
        bg = self.canvas.create_rectangle(
            x1 - 16, y1 - 10, x2 + 16, y2 + 10, fill="#1b1f24", outline="#4da3ff"
        )
        self.canvas.tag_lower(bg, item)

    def _cover_all(self, width: int, height: int) -> None:
        self.canvas.coords(self.bands[0], 0, 0, width, height)
        for band in self.bands[1:]:
            self.canvas.coords(band, -1, -1, -1, -1)

    def _place(self, origin: tuple[int, int], width: int, height: int) -> None:
        left, top = origin
        self.win.geometry(f"{width}x{height}+{left}+{top}")
        self.win.deiconify()
        self.win.update_idletasks()
        # Si Tk no acepto coordenadas negativas (monitor a la izquierda), lo forzamos con la API de Windows.
        if self.win.winfo_rootx() != left or self.win.winfo_rooty() != top:
            self._move_native(left, top, width, height)
        self.win.lift()
        self.win.focus_force()
        try:
            hwnd = ctypes.windll.user32.GetAncestor(self.win.winfo_id(), 2)  # GA_ROOT
            ctypes.windll.user32.SetForegroundWindow(hwnd)
        except Exception:
            pass
        self.win.grab_set()

    def _move_native(self, left: int, top: int, width: int, height: int) -> None:
        try:
            hwnd = ctypes.windll.user32.GetAncestor(self.win.winfo_id(), 2)
            ctypes.windll.user32.SetWindowPos(hwnd, 0, left, top, width, height, 0x0004)
        except Exception:
            pass

    # -------------------------------------------------------------- eventos
    def _on_motion(self, event: tk.Event) -> None:
        self.canvas.coords(self.vline, event.x, 0, event.x, self.photo.height())
        self.canvas.coords(self.hline, 0, event.y, self.photo.width(), event.y)

    def _on_press(self, event: tk.Event) -> None:
        self._start = (event.x, event.y)
        for item in (self.rect, self.size_bg, self.size_text):
            self.canvas.itemconfigure(item, state="normal")
        for item in (self.vline, self.hline):
            self.canvas.itemconfigure(item, state="hidden")
        self._update_selection(event.x, event.y)

    def _on_drag(self, event: tk.Event) -> None:
        if self._start is not None:
            self._update_selection(event.x, event.y)

    def _on_release(self, event: tk.Event) -> None:
        if self._start is None:
            return
        x1, y1, x2, y2 = self._normalized(event.x, event.y)
        if (x2 - x1) < self.MIN_SIZE or (y2 - y1) < self.MIN_SIZE:
            self._cancel()
            return
        ox, oy = self.origin
        self.result = (x1 + ox, y1 + oy, x2 + ox, y2 + oy)
        self._close()

    def _normalized(self, x: int, y: int) -> tuple[int, int, int, int]:
        sx, sy = self._start
        width, height = self.photo.width(), self.photo.height()
        x = max(0, min(width, x))
        y = max(0, min(height, y))
        return (min(sx, x), min(sy, y), max(sx, x), max(sy, y))

    def _update_selection(self, x: int, y: int) -> None:
        x1, y1, x2, y2 = self._normalized(x, y)
        width, height = self.photo.width(), self.photo.height()
        self.canvas.coords(self.rect, x1, y1, x2, y2)
        self.canvas.coords(self.bands[0], 0, 0, width, y1)
        self.canvas.coords(self.bands[1], 0, y2, width, height)
        self.canvas.coords(self.bands[2], 0, y1, x1, y2)
        self.canvas.coords(self.bands[3], x2, y1, width, y2)

        ty = y1 - 26 if y1 > 30 else y2 + 8
        tx = min(x1, max(0, width - 120))
        self.canvas.coords(self.size_text, tx + 6, ty + 3)
        self.canvas.itemconfigure(self.size_text, text=f"{x2 - x1} x {y2 - y1} px")
        bbox = self.canvas.bbox(self.size_text)
        if bbox:
            self.canvas.coords(self.size_bg, bbox[0] - 6, bbox[1] - 3, bbox[2] + 6, bbox[3] + 3)
        self.canvas.tag_raise(self.size_bg)
        self.canvas.tag_raise(self.size_text)

    def _cancel(self) -> None:
        self.result = None
        self._close()

    def _close(self) -> None:
        try:
            self.win.grab_release()
        except Exception:
            pass
        self.win.destroy()

    # ----------------------------------------------------------------- API
    def select(self) -> Bbox | None:
        self.win.wait_window()
        return self.result
