"""Genera la version PORTABLE de PhotoText: una carpeta con Python incluido.

No crea ningun ejecutable propio: se arranca con PhotoText.bat, que llama al
pythonw.exe oficial de python.org (firmado por la Python Software Foundation).

Uso:  python tools\\build_portable.py
Salida:  paquete\\PhotoText-portable-<version>.zip
"""

from __future__ import annotations

import platform
import shutil
import subprocess
import sys
import sysconfig
import tempfile
import urllib.request
import zipfile
from pathlib import Path

# El Python embebido debe ser la misma version que el que ejecuta este script,
# porque de este se copian tkinter y las librerias compiladas.
PY_VERSION = platform.python_version()
PY_TAG = "python{}{}".format(*sys.version_info[:2])
EMBED_URL = f"https://www.python.org/ftp/python/{PY_VERSION}/python-{PY_VERSION}-embed-amd64.zip"

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from version import VERSION  # noqa: E402
# Carpeta de trabajo nueva en cada compilacion: reutilizar una fija choca con el
# antivirus, que mantiene abiertos los archivos recien escritos.
BUILD = Path(tempfile.mkdtemp(prefix="phototext_portable_"))
CACHE = Path(tempfile.gettempdir()) / "phototext_cache"
STAGE = BUILD / "PhotoText"
PACKAGE = ROOT / "paquete"

APP_FILES = [
    "app.py", "ocr_engine.py", "screen_capture.py", "hotkeys.py", "number_sum.py",
    "history.py", "updates.py", "version.py",
]
# Piezas de Tk que el paquete embebido de Python no trae.
TK_DLLS = ["_tkinter.pyd", "tcl86t.dll", "tk86t.dll", "zlib1.dll"]
TCL_DIRS = ["tcl8", "tcl8.6", "tk8.6"]

LAUNCHER = """@echo off
rem Abre PhotoText usando el Python que viene en esta misma carpeta.
cd /d "%~dp0"
start "PhotoText" "%~dp0python\\pythonw.exe" "%~dp0app\\app.py"
"""

SHORTCUT = """@echo off
rem Crea un acceso directo a PhotoText en el Escritorio.
cd /d "%~dp0"
powershell -NoProfile -Command "$s=(New-Object -ComObject WScript.Shell).CreateShortcut([Environment]::GetFolderPath('Desktop')+'\\PhotoText.lnk'); $s.TargetPath='%~dp0python\\pythonw.exe'; $s.Arguments='\\"%~dp0app\\app.py\\"'; $s.WorkingDirectory='%~dp0'; $s.IconLocation='%~dp0app\\assets\\phototext.ico'; $s.Description='Capturar pantalla y extraer texto'; $s.Save()"
echo Acceso directo creado en el Escritorio.
pause
"""


def clean_old_builds() -> None:
    """Borra (si puede) las carpetas de compilaciones anteriores."""
    for old in Path(tempfile.gettempdir()).glob("phototext_portable*"):
        if old != BUILD:
            shutil.rmtree(old, ignore_errors=True)


def download_embed() -> Path:
    CACHE.mkdir(parents=True, exist_ok=True)
    target = CACHE / f"python-{PY_VERSION}-embed-amd64.zip"
    if not target.exists():
        print(f"Descargando Python embebido ({EMBED_URL})...")
        urllib.request.urlretrieve(EMBED_URL, target)
    print(f"Python embebido: {target} ({target.stat().st_size / 1048576:.1f} MB)")
    return target


def prepare_python(embed_zip: Path) -> None:
    python_dir = STAGE / "python"
    python_dir.mkdir(parents=True)
    with zipfile.ZipFile(embed_zip) as zf:
        zf.extractall(python_dir)

    # tkinter no viene en el paquete embebido: se copia de esta instalacion de Python.
    base = Path(sys.base_prefix)
    dlls = base / "DLLs"
    for name in TK_DLLS:
        shutil.copy2(dlls / name, python_dir / name)
    for name in TCL_DIRS:
        shutil.copytree(base / "tcl" / name, python_dir / "tcl" / name)
    shutil.copytree(
        Path(sysconfig.get_paths()["stdlib"]) / "tkinter",
        STAGE / "lib" / "tkinter",
        ignore=shutil.ignore_patterns("__pycache__", "test"),
    )

    # Rutas que vera el interprete embebido.
    (python_dir / f"{PY_TAG}._pth").write_text(
        f"{PY_TAG}.zip\n.\n..\\lib\n..\\app\nimport site\n", encoding="ascii"
    )


def install_dependencies() -> None:
    print("Instalando dependencias...")
    subprocess.run(
        [
            sys.executable, "-m", "pip", "install",
            "--disable-pip-version-check", "--no-compile", "--upgrade",
            "--target", str(STAGE / "lib"),
            "-r", str(ROOT / "requirements.txt"),
        ],
        check=True,
    )
    for cache in (STAGE / "lib").rglob("__pycache__"):
        shutil.rmtree(cache, ignore_errors=True)


def copy_app() -> None:
    app_dir = STAGE / "app"
    app_dir.mkdir()
    for name in APP_FILES:
        shutil.copy2(ROOT / name, app_dir / name)
    shutil.copytree(ROOT / "assets", app_dir / "assets")
    (STAGE / "PhotoText.bat").write_text(LAUNCHER, encoding="ascii")
    (STAGE / "crear_acceso_directo.bat").write_text(SHORTCUT, encoding="ascii")
    shutil.copy2(ROOT / "LEEME_portable.txt", STAGE / "LEEME.txt")


def make_zip() -> Path:
    PACKAGE.mkdir(exist_ok=True)
    zip_path = PACKAGE / f"PhotoText-portable-{VERSION}.zip"
    if zip_path.exists():
        zip_path.unlink()
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for item in sorted(STAGE.rglob("*")):
            if item.is_file():
                zf.write(item, str(Path("PhotoText") / item.relative_to(STAGE)))
    return zip_path


def main() -> None:
    clean_old_builds()
    STAGE.mkdir(parents=True)

    prepare_python(download_embed())
    install_dependencies()
    copy_app()
    zip_path = make_zip()

    total = sum(f.stat().st_size for f in STAGE.rglob("*") if f.is_file())
    print(f"\nCarpeta lista: {STAGE}  ({total / 1048576:.1f} MB)")
    print(f"ZIP para compartir: {zip_path}  ({zip_path.stat().st_size / 1048576:.1f} MB)")


if __name__ == "__main__":
    main()
