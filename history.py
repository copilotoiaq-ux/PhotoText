"""Historial de capturas: guarda las ultimas imagenes con su texto en una carpeta local."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from PIL import Image

MAX_ENTRIES = 20


@dataclass
class Entry:
    image_path: Path

    @property
    def text_path(self) -> Path:
        return self.image_path.with_suffix(".txt")

    @property
    def taken_at(self) -> datetime:
        return datetime.strptime(self.image_path.stem, "%Y%m%d-%H%M%S-%f")

    def text(self) -> str:
        try:
            return self.text_path.read_text(encoding="utf-8")
        except OSError:
            return ""

    def image(self) -> Image.Image:
        with Image.open(self.image_path) as img:
            return img.convert("RGB")


class History:
    def __init__(self, folder: Path) -> None:
        self.folder = folder

    def entries(self) -> list[Entry]:
        """Capturas guardadas, la mas reciente primero."""
        if not self.folder.exists():
            return []
        return [Entry(p) for p in sorted(self.folder.glob("*.png"), reverse=True)]

    def add(self, image: Image.Image, text: str) -> Entry:
        self.folder.mkdir(parents=True, exist_ok=True)
        entry = Entry(self.folder / f"{datetime.now():%Y%m%d-%H%M%S-%f}.png")
        image.save(entry.image_path)
        entry.text_path.write_text(text, encoding="utf-8")
        for old in self.entries()[MAX_ENTRIES:]:
            self.delete(old)
        return entry

    def delete(self, entry: Entry) -> None:
        entry.image_path.unlink(missing_ok=True)
        entry.text_path.unlink(missing_ok=True)

    def clear(self) -> None:
        for entry in self.entries():
            self.delete(entry)
