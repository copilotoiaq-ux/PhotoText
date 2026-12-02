"""Comprueba en GitHub Releases si hay una version mas nueva de PhotoText."""

from __future__ import annotations

import json
import urllib.request

from version import REPO, VERSION

API_URL = f"https://api.github.com/repos/{REPO}/releases/latest"


def _as_tuple(version: str) -> tuple[int, ...]:
    return tuple(int(part) for part in version.strip().lstrip("vV").split("."))


def is_newer(candidate: str, current: str = VERSION) -> bool:
    try:
        return _as_tuple(candidate) > _as_tuple(current)
    except ValueError:
        return False


def latest_release(timeout: float = 5.0) -> tuple[str, str] | None:
    """(version, url de la pagina de descarga) si hay una mas nueva; None si no o si falla."""
    request = urllib.request.Request(
        API_URL, headers={"Accept": "application/vnd.github+json", "User-Agent": "PhotoText"}
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            data = json.load(response)
    except Exception:
        return None
    tag = str(data.get("tag_name", ""))
    if not is_newer(tag):
        return None
    return tag.lstrip("vV"), str(data.get("html_url", f"https://github.com/{REPO}/releases"))
