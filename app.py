"""PhotoText - captura una zona de la pantalla y extrae su texto para copiarlo.

Usa el motor de OCR nativo de Windows (Windows.Media.Ocr): funciona sin conexión
y sin instalar programas adicionales.
"""

from __future__ import annotations

import ctypes
import json
import logging
import os
import sys
import threading
import time
import tkinter as tk
import webbrowser
from logging.handlers import RotatingFileHandler
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from PIL import Image, ImageGrab, ImageTk

import number_sum as ns
import screen_capture as sc
import updates
from history import History
from hotkeys import (
    DEFAULT_HOTKEYS, MOD_ALT, MOD_CONTROL, MOD_SHIFT, MOD_WIN,
    HotkeyManager, format_hotkey, key_name, parse_hotkey,
)
from ocr_engine import OcrError, OcrResult, OcrService
from version import VERSION

APP_NAME = "PhotoText"
BASE_DIR = Path(__file__).resolve().parent
ICON_PATH = BASE_DIR / "assets" / "phototext.ico"
APP_DIR = Path(os.environ.get("APPDATA") or Path.home()) / APP_NAME
CONFIG_PATH = APP_DIR / "config.json"
LOG_PATH = APP_DIR / "phototext.log"
HISTORY_DIR = APP_DIR / "historial"

HOTKEY_LABELS = {"region": "Capturar zona", "full": "Pantalla completa", "window": "Ventana activa"}

log = logging.getLogger("phototext")

AUTO_LANG_LABEL = "Automatico (perfil de Windows)"
SUM_FORMATS = {"Automatico": ns.FORMAT_AUTO, "1.234,56": ns.FORMAT_ES, "1,234.56": ns.FORMAT_US}

# Paleta
BG = "#1b1f24"
PANEL = "#252b33"
BORDER = "#333b45"
FG = "#e8eaed"
MUTED = "#9aa4b2"
ACCENT = "#4da3ff"
OK = "#7ddc8f"
ERR = "#ff8080"


class PhotoTextApp:
    def __init__(self, root: tk.Tk, ocr: OcrService) -> None:
        self.root = root
        self.ocr = ocr
        self.image: Image.Image | None = None
        self.result: OcrResult | None = None
        self._preview_photo: ImageTk.PhotoImage | None = None
        self._preview_job: str | None = None
        self._status_job: str | None = None
        self._capturing = False

        self.config = self._load_config()
        self.scale = sc.system_dpi() / 96.0

        self.lang_var = tk.StringVar(value=self.config.get("language", AUTO_LANG_LABEL))
        self.autocopy_var = tk.BooleanVar(value=self.config.get("autocopy", True))
        self.hide_var = tk.BooleanVar(value=self.config.get("hide_window", True))
        self.join_var = tk.BooleanVar(value=self.config.get("join_lines", False))
        self.sum_var = tk.BooleanVar(value=self.config.get("sum_numbers", False))
        self.sum_format_var = tk.StringVar(value=self.config.get("sum_format", "Automatico"))
        if self.sum_format_var.get() not in SUM_FORMATS:
            self.sum_format_var.set("Automatico")
        self.sum_numbers: list[ns.FoundNumber] = []
        self.sum_fmt = ns.FORMAT_ES
        self._sum_job: str | None = None

        self.hotkey_texts = dict(DEFAULT_HOTKEYS)
        for name, text in (self.config.get("hotkeys") or {}).items():
            if name in self.hotkey_texts:
                try:
                    parse_hotkey(text)
                    self.hotkey_texts[name] = text
                except ValueError:
                    log.warning("Atajo invalido en la configuracion: %s=%s", name, text)
        self.history = History(HISTORY_DIR)
        self.history_var = tk.BooleanVar(value=self.config.get("history_enabled", True))
        self._image_in_history = False

        self._build_window()
        self._build_ui()
        # Antes de idiomas y atajos, para no tapar los avisos de error que puedan dar.
        self.set_status(self._ready_message())
        self._load_languages()
        self._setup_hotkeys()
        self._bind_shortcuts()
        self._toggle_sum_panel()
        self._start_update_check()

        self.root.protocol("WM_DELETE_WINDOW", self.quit)

    # ------------------------------------------------------------- ventana
    def _build_window(self) -> None:
        self.root.title(f"{APP_NAME} {VERSION}")
        self.root.configure(bg=BG)
        self.root.tk.call("tk", "scaling", sc.system_dpi() / 72.0)
        width, height = int(1060 * self.scale), int(660 * self.scale)
        self.root.geometry(self.config.get("geometry") or f"{width}x{height}")
        self.root.minsize(int(760 * self.scale), int(480 * self.scale))
        try:
            if ICON_PATH.exists():
                self.root.iconbitmap(default=str(ICON_PATH))
        except Exception:
            pass

        style = ttk.Style(self.root)
        style.theme_use("clam")
        style.configure(".", background=BG, foreground=FG, fieldbackground=PANEL, borderwidth=0)
        style.configure("TFrame", background=BG)
        style.configure("Panel.TFrame", background=PANEL)
        style.configure("TLabel", background=BG, foreground=FG)
        style.configure("Muted.TLabel", background=BG, foreground=MUTED)
        style.configure("Status.TLabel", background=PANEL, foreground=MUTED, padding=(10, 6))
        style.configure("Title.TLabel", background=BG, foreground=FG, font=("Segoe UI", 10, "bold"))
        style.configure(
            "PanelTitle.TLabel", background=PANEL, foreground=FG, font=("Segoe UI", 10, "bold")
        )
        style.configure("PanelMuted.TLabel", background=PANEL, foreground=MUTED)
        style.configure("Panel.TCheckbutton", background=PANEL)
        style.configure("Panel.TButton", background="#31394a")
        style.configure(
            "TButton", background=PANEL, foreground=FG, padding=(12, 8), font=("Segoe UI", 9),
            bordercolor=BORDER, lightcolor=PANEL, darkcolor=PANEL, focuscolor=BG,
        )
        style.map(
            "TButton",
            background=[("active", "#31394a"), ("disabled", "#22262c")],
            foreground=[("disabled", "#5c6673")],
        )
        style.configure(
            "Accent.TButton", background=ACCENT, foreground="#0d1117", font=("Segoe UI", 9, "bold")
        )
        style.map(
            "Accent.TButton",
            background=[("active", "#6fb6ff"), ("disabled", "#2c3a4a")],
            foreground=[("disabled", "#5c6673")],
        )
        style.configure(
            "TCheckbutton", background=BG, foreground=MUTED, focuscolor=BG,
            indicatorbackground=PANEL, indicatorforeground=ACCENT,
            bordercolor=BORDER, lightcolor=PANEL, darkcolor=PANEL,
        )
        style.map(
            "TCheckbutton",
            background=[("active", BG)],
            foreground=[("active", FG)],
            indicatorbackground=[("selected", ACCENT), ("active", "#31394a")],
            indicatorforeground=[("selected", "#0d1117")],
        )
        style.configure(
            "TCombobox", fieldbackground=PANEL, background=PANEL, foreground=FG,
            arrowcolor=FG, bordercolor=BORDER, lightcolor=PANEL, darkcolor=PANEL,
            selectbackground=PANEL, selectforeground=FG, padding=(6, 5),
        )
        style.map(
            "TCombobox",
            fieldbackground=[("readonly", PANEL)],
            background=[("readonly", PANEL), ("active", "#31394a")],
            foreground=[("readonly", FG)],
            selectbackground=[("readonly", PANEL)],
            selectforeground=[("readonly", FG)],
        )
        style.configure(
            "Vertical.TScrollbar", background=PANEL, troughcolor=BG, bordercolor=BG,
            arrowcolor=MUTED, lightcolor=PANEL, darkcolor=PANEL,
        )
        style.map("Vertical.TScrollbar", background=[("active", "#3a434f")])
        self.root.option_add("*TCombobox*Listbox.background", PANEL)
        self.root.option_add("*TCombobox*Listbox.foreground", FG)
        self.root.option_add("*TCombobox*Listbox.selectBackground", ACCENT)
        self.root.option_add("*TCombobox*Listbox.selectForeground", "#0d1117")

    def _build_ui(self) -> None:
        pad = int(10 * self.scale)

        toolbar = ttk.Frame(self.root, padding=(pad, pad, pad, 0))
        toolbar.pack(fill="x")

        self.btn_region = ttk.Button(
            toolbar, text="", style="Accent.TButton", command=self.capture_region,
        )
        self.btn_region.pack(side="left")
        ttk.Button(toolbar, text="Atajos...", command=self.edit_hotkeys).pack(side="right")
        ttk.Button(toolbar, text="Historial", command=self.show_history).pack(
            side="right", padx=(0, int(6 * self.scale))
        )
        ttk.Button(toolbar, text="Pantalla completa", command=self.capture_fullscreen).pack(
            side="left", padx=(int(6 * self.scale), 0)
        )
        ttk.Button(toolbar, text="Ventana activa", command=self.capture_active_window).pack(
            side="left", padx=(int(6 * self.scale), 0)
        )
        ttk.Button(toolbar, text="Abrir imagen...", command=self.open_image).pack(
            side="left", padx=(int(6 * self.scale), 0)
        )
        ttk.Button(toolbar, text="Pegar imagen", command=self.paste_image).pack(
            side="left", padx=(int(6 * self.scale), 0)
        )

        options = ttk.Frame(self.root, padding=(pad, int(8 * self.scale), pad, 0))
        options.pack(fill="x")
        ttk.Label(options, text="Idioma:", style="Muted.TLabel").pack(side="left")
        self.lang_combo = ttk.Combobox(
            options, textvariable=self.lang_var, state="readonly", width=30
        )
        self.lang_combo.pack(side="left", padx=(int(6 * self.scale), int(16 * self.scale)))
        self.lang_combo.bind("<<ComboboxSelected>>", lambda _e: self.rerun_ocr())

        ttk.Checkbutton(
            options, text="Copiar al portapapeles automaticamente", variable=self.autocopy_var
        ).pack(side="left", padx=(0, int(14 * self.scale)))
        ttk.Checkbutton(
            options, text="Ocultar esta ventana al capturar", variable=self.hide_var
        ).pack(side="left", padx=(0, int(14 * self.scale)))
        ttk.Checkbutton(
            options, text="Unir lineas en un parrafo", variable=self.join_var,
            command=self._render_text,
        ).pack(side="left", padx=(0, int(14 * self.scale)))
        ttk.Checkbutton(
            options, text="Sumar numeros", variable=self.sum_var,
            command=self._toggle_sum_panel,
        ).pack(side="left")

        body = ttk.Frame(self.root, padding=(pad, pad, pad, 0))
        body.pack(fill="both", expand=True)

        paned = tk.PanedWindow(
            body, orient="horizontal", bg=BG, sashwidth=int(6 * self.scale),
            sashrelief="flat", bd=0, showhandle=False,
        )
        paned.pack(fill="both", expand=True)

        left = ttk.Frame(paned, style="Panel.TFrame")
        self.preview = tk.Canvas(left, bg=PANEL, highlightthickness=1, highlightbackground=BORDER, bd=0)
        self.preview.pack(fill="both", expand=True)
        self.preview.bind("<Configure>", self._on_preview_resize)
        paned.add(left, minsize=int(220 * self.scale), width=int(420 * self.scale))

        right = ttk.Frame(paned)
        text_wrap = tk.Frame(right, bg=BORDER, bd=0)
        text_wrap.pack(fill="both", expand=True)
        self.text = tk.Text(
            text_wrap, bg=PANEL, fg=FG, insertbackground=FG, selectbackground=ACCENT,
            selectforeground="#0d1117", relief="flat", wrap="word", undo=True,
            font=("Consolas", 11), padx=int(10 * self.scale), pady=int(8 * self.scale),
            height=6, width=40,  # tamano minimo: el resto lo ocupa por expansion
        )
        scroll = ttk.Scrollbar(text_wrap, orient="vertical", command=self.text.yview)
        self.text.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.text.pack(side="left", fill="both", expand=True, padx=1, pady=1)
        self.text.bind("<<Modified>>", self._on_text_modified)
        self._build_sum_panel(right)
        paned.add(right, minsize=int(320 * self.scale))

        footer = ttk.Frame(self.root, padding=(pad, int(8 * self.scale), pad, pad))
        footer.pack(fill="x")
        self.btn_copy = ttk.Button(
            footer, text="Copiar texto  (Ctrl+Shift+C)", style="Accent.TButton",
            command=self.copy_text, state="disabled",
        )
        self.btn_copy.pack(side="left")
        self.btn_save_text = ttk.Button(
            footer, text="Guardar texto...", command=self.save_text, state="disabled"
        )
        self.btn_save_text.pack(side="left", padx=(int(6 * self.scale), 0))
        self.btn_save_img = ttk.Button(
            footer, text="Guardar imagen...", command=self.save_image, state="disabled"
        )
        self.btn_save_img.pack(side="left", padx=(int(6 * self.scale), 0))
        self.btn_rerun = ttk.Button(
            footer, text="Repetir OCR  (F5)", command=self.rerun_ocr, state="disabled"
        )
        self.btn_rerun.pack(side="left", padx=(int(6 * self.scale), 0))
        ttk.Button(footer, text="Limpiar", command=self.clear).pack(
            side="left", padx=(int(6 * self.scale), 0)
        )

        status_bar = tk.Frame(self.root, bg=PANEL)
        status_bar.pack(fill="x", side="bottom")
        # Aviso de version nueva: oculto hasta que la comprobacion encuentre una.
        self.update_label = tk.Label(
            status_bar, text="", bg=PANEL, fg=ACCENT, cursor="hand2",
            font=("Segoe UI", 9, "bold", "underline"), padx=int(10 * self.scale),
        )
        self.status = ttk.Label(status_bar, text="", style="Status.TLabel", anchor="w")
        self.status.pack(side="left", fill="x", expand=True)

        self._refresh_hotkey_labels()

    # ------------------------------------------------------- suma de numeros
    def _build_sum_panel(self, parent: tk.Misc) -> None:
        """Panel opcional: lista los numeros del texto y muestra su total."""
        pad = int(10 * self.scale)
        self.sum_frame = ttk.Frame(parent, style="Panel.TFrame", padding=(pad, int(8 * self.scale)))

        head = ttk.Frame(self.sum_frame, style="Panel.TFrame")
        head.pack(fill="x")
        ttk.Label(head, text="Suma de numeros", style="PanelTitle.TLabel").pack(side="left")
        ttk.Label(head, text="Formato:", style="PanelMuted.TLabel").pack(
            side="left", padx=(int(16 * self.scale), int(4 * self.scale))
        )
        combo = ttk.Combobox(
            head, textvariable=self.sum_format_var, state="readonly", width=11,
            values=list(SUM_FORMATS),
        )
        combo.pack(side="left")
        combo.bind("<<ComboboxSelected>>", lambda _e: self._update_sum(keep_exclusions=True))
        ttk.Button(head, text="Copiar total", style="Panel.TButton", command=self.copy_total).pack(
            side="right"
        )

        self.sum_total = tk.Label(
            self.sum_frame, text="0", bg=PANEL, fg=ACCENT, anchor="w",
            font=("Segoe UI", 18, "bold"),
        )
        self.sum_total.pack(fill="x", pady=(int(4 * self.scale), 0))
        self.sum_info = ttk.Label(self.sum_frame, text="", style="PanelMuted.TLabel")
        self.sum_info.pack(fill="x")

        list_wrap = tk.Frame(self.sum_frame, bg=BORDER)
        list_wrap.pack(fill="x", pady=(int(6 * self.scale), 0))
        self.sum_list = tk.Listbox(
            list_wrap, height=5, selectmode="multiple", exportselection=False,
            bg=PANEL, fg=FG, selectbackground=ACCENT, selectforeground="#0d1117",
            relief="flat", highlightthickness=0, activestyle="none", font=("Consolas", 10),
        )
        list_scroll = ttk.Scrollbar(list_wrap, orient="vertical", command=self.sum_list.yview)
        self.sum_list.configure(yscrollcommand=list_scroll.set)
        list_scroll.pack(side="right", fill="y")
        self.sum_list.pack(side="left", fill="both", expand=True, padx=1, pady=1)
        self.sum_list.bind("<<ListboxSelect>>", lambda _e: self._refresh_total())

    def _toggle_sum_panel(self) -> None:
        if self.sum_var.get():
            self.sum_frame.pack(fill="x", pady=(int(8 * self.scale), 0))
            self._update_sum()
        else:
            self.sum_frame.pack_forget()

    def _on_text_modified(self, _event: tk.Event) -> None:
        if not self.text.edit_modified():
            return
        self.text.edit_modified(False)
        if self._sum_job is not None:
            self.root.after_cancel(self._sum_job)
        self._sum_job = self.root.after(400, lambda: self._update_sum(keep_exclusions=True))

    def _update_sum(self, keep_exclusions: bool = False) -> None:
        """Vuelve a buscar los numeros en el texto actual y rellena la lista."""
        self._sum_job = None
        if not self.sum_var.get():
            return
        excluded: set[str] = set()
        if keep_exclusions:
            selected = set(self.sum_list.curselection())
            excluded = {
                self.sum_list.get(i) for i in range(self.sum_list.size()) if i not in selected
            }

        fmt, numbers = ns.extract_numbers(
            self._current_text(), SUM_FORMATS[self.sum_format_var.get()]
        )
        self.sum_fmt, self.sum_numbers = fmt, numbers
        self.sum_list.delete(0, "end")
        for index, number in enumerate(numbers):
            label = f"{number.text:>16}    linea {number.line}"
            self.sum_list.insert("end", label)
            if label not in excluded:
                self.sum_list.selection_set(index)
        self._refresh_total()

    def _included_numbers(self) -> list[ns.FoundNumber]:
        return [self.sum_numbers[i] for i in self.sum_list.curselection()]

    def _refresh_total(self) -> None:
        included = self._included_numbers()
        decimals = max((n.decimals for n in included), default=0)
        self.sum_total.configure(text=ns.format_number(ns.total(included), self.sum_fmt, decimals))
        if not self.sum_numbers:
            self.sum_info.configure(text="No se encontraron numeros en el texto.")
            return
        fmt_name = "1.234,56" if self.sum_fmt == ns.FORMAT_ES else "1,234.56"
        self.sum_info.configure(
            text=f"{len(included)} de {len(self.sum_numbers)} numeros incluidos  -  "
                 f"formato {fmt_name}  -  clic en un numero para excluirlo o incluirlo"
        )

    def copy_total(self) -> None:
        if not self.sum_var.get() or not self._included_numbers():
            self.set_status("No hay numeros que sumar.", kind="error")
            return
        if self._copy_to_clipboard(self.sum_total.cget("text")):
            self.set_status(f"Total copiado: {self.sum_total.cget('text')}", kind="ok")

    def _bind_shortcuts(self) -> None:
        self.root.bind("<Control-Shift-C>", lambda _e: self.copy_text())
        self.root.bind("<Control-o>", lambda _e: self.open_image())
        self.root.bind("<Control-v>", lambda _e: self.paste_image())
        self.root.bind("<F5>", lambda _e: self.rerun_ocr())
        self.root.bind("<Control-s>", lambda _e: self.save_text())

    def _setup_hotkeys(self) -> None:
        self._register_hotkeys()
        self.root.after(150, self._poll_hotkeys)

    def _register_hotkeys(self) -> None:
        self.hotkeys = HotkeyManager()
        for name, text in self.hotkey_texts.items():
            modifiers, vk = parse_hotkey(text)
            self.hotkeys.add(name, modifiers, vk)
        self.hotkeys.start()
        if self.hotkeys.failed:
            taken = ", ".join(self.hotkey_texts[name] for name in self.hotkeys.failed)
            log.warning("Atajos ocupados por otro programa: %s", taken)
            self.set_status(
                f"Otro programa ya usa: {taken}. Cambialos en 'Atajos...'.", kind="error"
            )

    def _ready_message(self) -> str:
        return (
            f"Listo. Pulsa {self.hotkey_texts['region']} para capturar una zona de la pantalla."
        )

    def _refresh_hotkey_labels(self) -> None:
        self.btn_region.configure(text=f"Capturar zona  ({self.hotkey_texts['region']})")
        if self.image is None:
            self._show_placeholder()

    def edit_hotkeys(self) -> None:
        """Dialogo para cambiar los atajos globales pulsando la combinacion deseada."""
        # Mientras el dialogo esta abierto se liberan los atajos: si no, Windows se
        # quedaria con la combinacion pulsada y el dialogo nunca la recibiria.
        self.hotkeys.stop()
        values = dict(self.hotkey_texts)

        dialog = tk.Toplevel(self.root)
        dialog.title("Atajos de teclado")
        dialog.configure(bg=BG)
        dialog.transient(self.root)
        dialog.resizable(False, False)
        frame = ttk.Frame(dialog, padding=int(16 * self.scale))
        frame.pack(fill="both", expand=True)
        ttk.Label(
            frame, style="Muted.TLabel",
            text="Haz clic en un atajo y pulsa la nueva combinacion.\n"
                 "Debe incluir Ctrl, Alt o Win, mas una letra, un numero o F1-F12.",
        ).grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, int(10 * self.scale)))

        fields: dict[str, tk.Entry] = {}

        def show(name: str) -> None:
            entry = fields[name]
            entry.configure(state="normal")
            entry.delete(0, "end")
            entry.insert(0, values[name])
            entry.configure(state="readonly")

        def on_key(event: tk.Event, name: str) -> str:
            pressed = lambda vk: bool(ctypes.windll.user32.GetKeyState(vk) & 0x8000)  # noqa: E731
            # Teclas virtuales de Windows: Ctrl 0x11, Alt 0x12, Shift 0x10, Win 0x5B/0x5C.
            modifiers = (
                (MOD_CONTROL if pressed(0x11) else 0) | (MOD_ALT if pressed(0x12) else 0)
                | (MOD_SHIFT if pressed(0x10) else 0)
                | (MOD_WIN if pressed(0x5B) or pressed(0x5C) else 0)
            )
            # En Tk para Windows, keycode es el codigo de tecla virtual de Windows.
            if key_name(event.keycode) is None:
                return "break"  # modificador solo u otra tecla: se espera la combinacion completa
            text = format_hotkey(modifiers, event.keycode)
            try:
                parse_hotkey(text)
            except ValueError as exc:
                error.configure(text=str(exc))
                return "break"
            error.configure(text="")
            values[name] = text
            show(name)
            return "break"

        for row, (name, label) in enumerate(HOTKEY_LABELS.items(), start=1):
            ttk.Label(frame, text=label).grid(row=row, column=0, sticky="w", pady=int(3 * self.scale))
            entry = tk.Entry(
                frame, width=18, readonlybackground=PANEL, fg=FG, relief="flat",
                font=("Consolas", 11), justify="center", highlightthickness=1,
                highlightcolor=ACCENT, highlightbackground=BORDER,
            )
            entry.grid(row=row, column=1, sticky="e", padx=(int(16 * self.scale), 0))
            entry.bind("<KeyPress>", lambda e, n=name: on_key(e, n))
            fields[name] = entry
            show(name)

        error = ttk.Label(frame, text="", foreground=ERR)
        error.grid(row=4, column=0, columnspan=2, sticky="w", pady=(int(8 * self.scale), 0))

        def close(save: bool) -> None:
            if save:
                if len(set(values.values())) != len(values):
                    error.configure(text="Hay dos acciones con el mismo atajo.")
                    return
                self.hotkey_texts = dict(values)
                self._save_config()
            dialog.destroy()
            self._register_hotkeys()
            self._refresh_hotkey_labels()
            if save and not self.hotkeys.failed:
                self.set_status("Atajos guardados.", kind="ok")

        def restore() -> None:
            values.update(DEFAULT_HOTKEYS)
            for name in fields:
                show(name)
            error.configure(text="")

        buttons = ttk.Frame(frame)
        buttons.grid(row=5, column=0, columnspan=2, sticky="e", pady=(int(12 * self.scale), 0))
        ttk.Button(buttons, text="Predeterminados", command=restore).pack(side="left")
        ttk.Button(buttons, text="Cancelar", command=lambda: close(False)).pack(
            side="left", padx=(int(6 * self.scale), 0)
        )
        ttk.Button(buttons, text="Guardar", style="Accent.TButton", command=lambda: close(True)).pack(
            side="left", padx=(int(6 * self.scale), 0)
        )
        dialog.protocol("WM_DELETE_WINDOW", lambda: close(False))
        dialog.grab_set()
        fields["region"].focus_set()

    def _poll_hotkeys(self) -> None:
        name = self.hotkeys.poll()
        if name and not self._capturing:
            if name == "region":
                self.capture_region()
            elif name == "full":
                self.capture_fullscreen()
            elif name == "window":
                self.capture_bbox(sc.active_window_bbox())
        self.root.after(150, self._poll_hotkeys)

    # -------------------------------------------------------------- idiomas
    def _load_languages(self) -> None:
        try:
            langs = self.ocr.available_languages()
        except Exception:
            langs = []
        values = [AUTO_LANG_LABEL] + langs
        self.lang_combo.configure(values=values)
        if self.lang_var.get() not in values:
            self.lang_var.set(AUTO_LANG_LABEL)
        if not langs:
            self.set_status(
                "Windows no tiene paquetes de OCR instalados. Ve a Configuracion > "
                "Hora e idioma > Idioma y region > Opciones de idioma.",
                kind="error",
            )

    def _selected_language(self) -> str | None:
        value = self.lang_var.get()
        return None if value == AUTO_LANG_LABEL else value

    # ------------------------------------------------------------- capturas
    def capture_region(self) -> None:
        if self._capturing:
            return
        self._capturing = True
        try:
            self._hide_window()
            origin = sc.virtual_screen_bbox()[:2]
            shot = sc.grab()
            selector = sc.RegionSelector(self.root, shot, origin)
            bbox = selector.select()
            self._show_window()
            if bbox is None:
                self.set_status("Captura cancelada.")
                return
            crop = shot.crop(
                (bbox[0] - origin[0], bbox[1] - origin[1], bbox[2] - origin[0], bbox[3] - origin[1])
            )
            self._use_image(crop)
        except Exception as exc:
            self._show_window()
            log.exception("Fallo en la captura")
            self.set_status(f"No se pudo capturar: {exc}", kind="error")
        finally:
            self._capturing = False

    def capture_fullscreen(self) -> None:
        self.capture_bbox(sc.virtual_screen_bbox())

    def capture_bbox(self, bbox) -> None:
        if self._capturing:
            return
        if bbox is None:
            self.set_status("No se encontro una ventana activa que capturar.", kind="error")
            return
        self._capturing = True
        try:
            self._hide_window()
            image = sc.grab(bbox)
            self._show_window()
            self._use_image(image)
        except Exception as exc:
            self._show_window()
            log.exception("Fallo en la captura")
            self.set_status(f"No se pudo capturar: {exc}", kind="error")
        finally:
            self._capturing = False

    def capture_active_window(self) -> None:
        """Cuenta atras para que el usuario active la ventana que quiere capturar."""
        if self._capturing:
            return
        self._capturing = True
        self._hide_window(delay=0.05)
        banner = tk.Toplevel(self.root)
        banner.overrideredirect(True)
        banner.attributes("-topmost", True)
        banner.configure(bg=ACCENT)
        label = tk.Label(
            banner, bg=ACCENT, fg="#0d1117", font=("Segoe UI", 13, "bold"),
            padx=int(22 * self.scale), pady=int(12 * self.scale), text="",
        )
        label.pack()

        left, top, right, _bottom = sc.virtual_screen_bbox()
        try:
            for remaining in (3, 2, 1):
                label.configure(
                    text=f"Haz clic en la ventana que quieres capturar...  {remaining}"
                )
                banner.update_idletasks()
                banner.geometry(
                    f"+{(left + right - banner.winfo_reqwidth()) // 2}+{top + int(60 * self.scale)}"
                )
                banner.update()
                time.sleep(1.0)
            banner.destroy()
            self.root.update()
            time.sleep(0.15)
            bbox = sc.active_window_bbox()
            if bbox is None:
                self._show_window()
                self.set_status("No se encontro una ventana activa que capturar.", kind="error")
                return
            image = sc.grab(bbox)
            self._show_window()
            self._use_image(image)
        except Exception as exc:
            try:
                banner.destroy()
            except Exception:
                pass
            self._show_window()
            log.exception("Fallo en la captura")
            self.set_status(f"No se pudo capturar: {exc}", kind="error")
        finally:
            self._capturing = False

    def _hide_window(self, delay: float = 0.18) -> None:
        if self.hide_var.get():
            self.root.withdraw()
            self.root.update()
            time.sleep(delay)

    def _show_window(self) -> None:
        if self.hide_var.get():
            self.root.deiconify()
        self.root.lift()
        self.root.focus_force()

    # ------------------------------------------------------------- imagenes
    def open_image(self) -> None:
        path = filedialog.askopenfilename(
            title="Abrir imagen",
            filetypes=[
                ("Imagenes", "*.png *.jpg *.jpeg *.bmp *.gif *.tif *.tiff *.webp"),
                ("Todos los archivos", "*.*"),
            ],
        )
        if not path:
            return
        try:
            image = Image.open(path)
            image.load()
        except Exception as exc:
            self.set_status(f"No se pudo abrir la imagen: {exc}", kind="error")
            return
        self._use_image(image.convert("RGB"))

    def paste_image(self) -> None:
        try:
            data = ImageGrab.grabclipboard()
        except Exception as exc:
            self.set_status(f"No se pudo leer el portapapeles: {exc}", kind="error")
            return
        if isinstance(data, list) and data:
            try:
                image = Image.open(data[0])
                image.load()
                data = image
            except Exception as exc:
                self.set_status(f"No se pudo abrir el archivo pegado: {exc}", kind="error")
                return
        if not isinstance(data, Image.Image):
            self.set_status("El portapapeles no contiene ninguna imagen.", kind="error")
            return
        self._use_image(data.convert("RGB"))

    def _use_image(self, image: Image.Image) -> None:
        self.image = image
        self._image_in_history = False
        self.btn_save_img.configure(state="normal")
        self.btn_rerun.configure(state="normal")
        self._render_preview()
        self.run_ocr()

    # ------------------------------------------------------------------ OCR
    def run_ocr(self) -> None:
        if self.image is None:
            return
        self._set_busy(True)
        self.set_status("Reconociendo texto...")
        try:
            future = self.ocr.recognize_async(self.image, self._selected_language())
        except Exception as exc:
            self._set_busy(False)
            self.set_status(f"Error de OCR: {exc}", kind="error")
            return
        self._poll_ocr(future)

    def rerun_ocr(self) -> None:
        if self.image is not None:
            self.run_ocr()

    def _poll_ocr(self, future) -> None:
        if not future.done():
            self.root.after(60, lambda: self._poll_ocr(future))
            return
        self._set_busy(False)
        try:
            result = future.result()
        except OcrError as exc:
            log.error("OCR no disponible: %s", exc)
            self.set_status(str(exc).splitlines()[0], kind="error")
            messagebox.showerror(APP_NAME, str(exc), parent=self.root)
            return
        except Exception as exc:
            log.exception("Error al reconocer el texto")
            self.set_status(f"Error al reconocer el texto: {exc}", kind="error")
            return

        self.result = result
        self._render_text()
        self._save_to_history(result)
        if not result.lines:
            self.set_status(
                "No se detecto texto en la imagen. Prueba a capturar una zona mas grande "
                "o con mas contraste.",
                kind="error",
            )
            return

        summary = (
            f"{len(result.lines)} lineas - {len(result.text)} caracteres - "
            f"{result.language} - {result.elapsed:.1f} s"
        )
        if self.sum_var.get() and self.sum_numbers:
            summary += f" - Suma: {self.sum_total.cget('text')}"
        if self.autocopy_var.get():
            if self._copy_to_clipboard(self._current_text()):
                self.set_status(f"Texto copiado al portapapeles. {summary}", kind="ok")
                return
        self.set_status(summary)

    def _current_text(self) -> str:
        return self.text.get("1.0", "end-1c")

    def _render_text(self) -> None:
        if self.result is None:
            return
        content = self.result.joined_text if self.join_var.get() else self.result.text
        self.text.delete("1.0", "end")
        self.text.insert("1.0", content)
        self.text.edit_reset()
        has_text = bool(content.strip())
        state = "normal" if has_text else "disabled"
        self.btn_copy.configure(state=state)
        self.btn_save_text.configure(state=state)
        self._update_sum()

    # ------------------------------------------------------------- historial
    def _save_to_history(self, result: OcrResult) -> None:
        """Guarda la captura y su texto en segundo plano (codificar el PNG tarda)."""
        if self._image_in_history or not result.lines or not self.history_var.get():
            return
        self._image_in_history = True
        image, text = self.image, result.text

        def work() -> None:
            try:
                self.history.add(image, text)
            except Exception:
                log.exception("No se pudo guardar en el historial")

        threading.Thread(target=work, name="historial", daemon=True).start()

    def show_history(self) -> None:
        win = tk.Toplevel(self.root)
        win.title("Historial de capturas")
        win.configure(bg=BG)
        win.transient(self.root)
        win.geometry(f"{int(820 * self.scale)}x{int(480 * self.scale)}")
        pad = int(10 * self.scale)

        top = ttk.Frame(win, padding=(pad, pad, pad, 0))
        top.pack(fill="x")
        ttk.Label(
            top, style="Muted.TLabel",
            text=f"Ultimas capturas (maximo 20). Se guardan solo en este equipo: {HISTORY_DIR}",
        ).pack(side="left")

        body = ttk.Frame(win, padding=pad)
        body.pack(fill="both", expand=True)
        list_wrap = tk.Frame(body, bg=BORDER)
        list_wrap.pack(side="left", fill="y")
        listbox = tk.Listbox(
            list_wrap, width=38, bg=PANEL, fg=FG, selectbackground=ACCENT,
            selectforeground="#0d1117", relief="flat", highlightthickness=0,
            activestyle="none", font=("Segoe UI", 9), exportselection=False,
        )
        listbox.pack(fill="both", expand=True, padx=1, pady=1)
        preview = tk.Canvas(body, bg=PANEL, highlightthickness=1, highlightbackground=BORDER)
        preview.pack(side="left", fill="both", expand=True, padx=(pad, 0))

        entries = self.history.entries()
        photo: list[ImageTk.PhotoImage] = []

        def fill() -> None:
            listbox.delete(0, "end")
            for entry in entries:
                first = next((l.strip() for l in entry.text().splitlines() if l.strip()), "(sin texto)")
                listbox.insert("end", f"{entry.taken_at:%d/%m %H:%M}   {first[:40]}")
            if not entries:
                preview.delete("all")
                preview.create_text(
                    int(220 * self.scale), int(150 * self.scale), fill=MUTED,
                    text="Todavia no hay capturas en el historial.", font=("Segoe UI", 10),
                )

        def selected():
            sel = listbox.curselection()
            return entries[sel[0]] if sel else None

        def on_select(_event=None) -> None:
            entry = selected()
            if entry is None:
                return
            preview.update_idletasks()
            width, height = max(1, preview.winfo_width()), max(1, preview.winfo_height())
            try:
                image = entry.image()
            except Exception:
                log.exception("No se pudo leer %s", entry.image_path)
                return
            factor = min(width / image.width, height / image.height, 1.0)
            thumb = image.resize(
                (max(1, int(image.width * factor)), max(1, int(image.height * factor))), Image.LANCZOS
            )
            photo[:] = [ImageTk.PhotoImage(thumb)]
            preview.delete("all")
            preview.create_image(width // 2, height // 2, image=photo[0])

        def open_entry(_event=None) -> None:
            entry = selected()
            if entry is None:
                return
            try:
                image = entry.image()
            except Exception as exc:
                log.exception("No se pudo abrir %s", entry.image_path)
                self.set_status(f"No se pudo abrir la captura: {exc}", kind="error")
                return
            win.destroy()
            self.image = image
            self._image_in_history = True
            self.result = OcrResult(lines=entry.text().splitlines(), language="historial")
            for button in (self.btn_save_img, self.btn_rerun):
                button.configure(state="normal")
            self._render_preview()
            self._render_text()
            self.set_status(f"Captura del {entry.taken_at:%d/%m/%Y %H:%M} abierta desde el historial.")

        def clear_all() -> None:
            if not entries:
                return
            if not messagebox.askyesno(
                "Borrar historial", f"Se borraran {len(entries)} capturas de este equipo.\n"
                "No se puede deshacer. Continuar?", parent=win,
            ):
                return
            self.history.clear()
            entries.clear()
            fill()

        listbox.bind("<<ListboxSelect>>", on_select)
        listbox.bind("<Double-Button-1>", open_entry)
        listbox.bind("<Return>", open_entry)

        bottom = ttk.Frame(win, padding=(pad, 0, pad, pad))
        bottom.pack(fill="x")
        ttk.Button(bottom, text="Abrir", style="Accent.TButton", command=open_entry).pack(side="left")
        ttk.Button(bottom, text="Borrar todo", command=clear_all).pack(
            side="left", padx=(int(6 * self.scale), 0)
        )
        ttk.Checkbutton(
            bottom, text="Guardar las capturas en el historial", variable=self.history_var,
        ).pack(side="right")

        fill()
        if entries:
            listbox.selection_set(0)
            win.after(50, on_select)
        listbox.focus_set()

    # ---------------------------------------------------- actualizaciones
    def _start_update_check(self) -> None:
        found: list = []
        thread = threading.Thread(
            target=lambda: found.append(updates.latest_release()), name="actualizacion", daemon=True
        )
        thread.start()

        def poll() -> None:
            if thread.is_alive():
                self.root.after(500, poll)
                return
            if found and found[0]:
                version, url = found[0]
                log.info("Hay una version nueva: %s", version)
                self.update_label.configure(text=f"Nueva version {version} disponible: descargar")
                self.update_label.bind("<Button-1>", lambda _e: webbrowser.open(url))
                self.update_label.pack(side="right")

        self.root.after(500, poll)

    # ---------------------------------------------------------- portapapeles
    def _copy_to_clipboard(self, text: str) -> bool:
        if not text.strip():
            return False
        try:
            import pyperclip

            # Otro programa puede tener el portapapeles bloqueado un instante.
            for intento in range(3):
                try:
                    pyperclip.copy(text)
                    return True
                except Exception:
                    if intento == 2:
                        raise
                    time.sleep(0.15)
        except Exception:
            pass
        try:
            self.root.clipboard_clear()
            self.root.clipboard_append(text)
            self.root.update()
            return True
        except Exception:
            return False

    def copy_text(self) -> None:
        if self._copy_to_clipboard(self._current_text()):
            self.set_status("Texto copiado al portapapeles.", kind="ok")
        else:
            self.set_status("No hay texto que copiar.", kind="error")

    # ----------------------------------------------------------- guardar
    def save_text(self) -> None:
        text = self._current_text()
        if not text.strip():
            self.set_status("No hay texto que guardar.", kind="error")
            return
        path = filedialog.asksaveasfilename(
            title="Guardar texto", defaultextension=".txt",
            filetypes=[("Texto", "*.txt"), ("Todos los archivos", "*.*")],
            initialfile="texto.txt",
        )
        if not path:
            return
        try:
            Path(path).write_text(text, encoding="utf-8")
        except Exception as exc:
            self.set_status(f"No se pudo guardar: {exc}", kind="error")
            return
        self.set_status(f"Texto guardado en {path}", kind="ok")

    def save_image(self) -> None:
        if self.image is None:
            return
        path = filedialog.asksaveasfilename(
            title="Guardar imagen", defaultextension=".png",
            filetypes=[("PNG", "*.png"), ("JPEG", "*.jpg")],
            initialfile="captura.png",
        )
        if not path:
            return
        try:
            self.image.save(path)
        except Exception as exc:
            self.set_status(f"No se pudo guardar: {exc}", kind="error")
            return
        self.set_status(f"Imagen guardada en {path}", kind="ok")

    def clear(self) -> None:
        self.image = None
        self.result = None
        self.text.delete("1.0", "end")
        for button in (self.btn_copy, self.btn_save_text, self.btn_save_img, self.btn_rerun):
            button.configure(state="disabled")
        self._update_sum()
        self._show_placeholder()
        self.set_status(self._ready_message())

    # ------------------------------------------------------------ vista previa
    def _on_preview_resize(self, _event: tk.Event) -> None:
        if self._preview_job is not None:
            self.root.after_cancel(self._preview_job)
        self._preview_job = self.root.after(120, self._render_preview)

    def _render_preview(self) -> None:
        self._preview_job = None
        if self.image is None:
            self._show_placeholder()
            return
        canvas_w = max(1, self.preview.winfo_width())
        canvas_h = max(1, self.preview.winfo_height())
        img_w, img_h = self.image.size
        factor = min(canvas_w / img_w, canvas_h / img_h, 1.0)
        size = (max(1, int(img_w * factor)), max(1, int(img_h * factor)))
        thumb = self.image.resize(size, Image.LANCZOS)
        self._preview_photo = ImageTk.PhotoImage(thumb)
        self.preview.delete("all")
        self.preview.create_image(canvas_w // 2, canvas_h // 2, image=self._preview_photo)
        self.preview.create_text(
            canvas_w // 2, canvas_h - int(14 * self.scale),
            text=f"{img_w} x {img_h} px", fill=MUTED, font=("Segoe UI", 8),
        )

    def _show_placeholder(self) -> None:
        self.preview.delete("all")
        canvas_w = max(1, self.preview.winfo_width())
        canvas_h = max(1, self.preview.winfo_height())
        shortcuts = "\n".join(
            f"{self.hotkey_texts[name]}  {label.lower()}" for name, label in HOTKEY_LABELS.items()
        )
        self.preview.create_text(
            canvas_w // 2, canvas_h // 2, text=f"Sin captura\n\n{shortcuts}",
            fill=MUTED, font=("Segoe UI", 10), justify="center",
        )

    # ---------------------------------------------------------------- estado
    def set_status(self, message: str, kind: str = "info") -> None:
        colors = {"info": MUTED, "ok": OK, "error": ERR}
        self.status.configure(text=message, foreground=colors.get(kind, MUTED))
        if self._status_job is not None:
            self.root.after_cancel(self._status_job)
            self._status_job = None
        if kind != "info":
            self._status_job = self.root.after(6000, lambda: self.set_status(message))

    def _set_busy(self, busy: bool) -> None:
        state = "disabled" if busy else "normal"
        self.btn_region.configure(state=state)
        self.root.configure(cursor="watch" if busy else "")
        self.root.update_idletasks()

    # ----------------------------------------------------------- configuracion
    def _load_config(self) -> dict:
        try:
            return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        except Exception:
            return {}

    def _save_config(self) -> None:
        data = {
            "language": self.lang_var.get(),
            "autocopy": self.autocopy_var.get(),
            "hide_window": self.hide_var.get(),
            "join_lines": self.join_var.get(),
            "sum_numbers": self.sum_var.get(),
            "sum_format": self.sum_format_var.get(),
            "hotkeys": self.hotkey_texts,
            "history_enabled": self.history_var.get(),
            "geometry": self.root.geometry(),
        }
        try:
            CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
            CONFIG_PATH.write_text(json.dumps(data, indent=2), encoding="utf-8")
        except Exception:
            log.exception("No se pudo guardar la configuracion")

    def quit(self) -> None:
        self._save_config()
        try:
            self.hotkeys.stop()
        except Exception:
            pass
        self.ocr.shutdown()
        self.root.destroy()


def _setup_logging() -> None:
    """Registra los errores en %APPDATA%\\PhotoText\\phototext.log (con pythonw no hay consola)."""
    try:
        APP_DIR.mkdir(parents=True, exist_ok=True)
        handler = RotatingFileHandler(LOG_PATH, maxBytes=512_000, backupCount=1, encoding="utf-8")
    except OSError:
        return
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    log.addHandler(handler)
    log.setLevel(logging.INFO)
    sys.excepthook = lambda *exc: log.critical("Error no controlado", exc_info=exc)


def _already_running() -> bool:
    """True si ya hay otra copia abierta; en ese caso la trae al frente."""
    kernel32 = ctypes.windll.kernel32
    kernel32.CreateMutexW.restype = ctypes.c_void_p
    # El identificador se guarda para que el mutex viva mientras dure el proceso.
    _already_running.mutex = kernel32.CreateMutexW(None, False, "Local\\PhotoText-instancia-unica")
    if kernel32.GetLastError() != 183:  # ERROR_ALREADY_EXISTS
        return False
    hwnd = ctypes.windll.user32.FindWindowW(None, f"{APP_NAME} {VERSION}")
    if hwnd:
        ctypes.windll.user32.ShowWindow(hwnd, 9)  # SW_RESTORE
        ctypes.windll.user32.SetForegroundWindow(hwnd)
    else:  # la otra copia es de otra version, con otro titulo
        root = tk.Tk()
        root.withdraw()
        messagebox.showinfo(APP_NAME, "PhotoText ya esta abierto.", parent=root)
        root.destroy()
    return True


def main() -> int:
    _setup_logging()
    if _already_running():
        return 0
    log.info("Inicio de PhotoText %s", VERSION)
    sc.enable_dpi_awareness()
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("PhotoText.App")
    except Exception:
        pass

    root = tk.Tk()
    root.withdraw()
    try:
        ocr = OcrService()
    except OcrError as exc:
        log.error("No se pudo iniciar el OCR: %s", exc)
        messagebox.showerror(APP_NAME, str(exc))
        return 1

    app = PhotoTextApp(root, ocr)

    def on_tk_error(*exc) -> None:
        log.error("Error en la interfaz", exc_info=exc)
        app.set_status(f"Error inesperado. Detalles en {LOG_PATH}", kind="error")

    root.report_callback_exception = on_tk_error
    root.deiconify()
    root.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
