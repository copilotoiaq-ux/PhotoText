"""Motor de OCR basado en Windows.Media.Ocr (nativo de Windows, sin conexión).

El reconocimiento se ejecuta en un hilo propio que mantiene inicializado el
apartamento COM y un bucle asyncio, de modo que la interfaz nunca se bloquea.
"""

from __future__ import annotations

import asyncio
import threading
import time
from concurrent.futures import Future
from dataclasses import dataclass, field

from PIL import Image

# Límites del motor de Windows.
MAX_DIMENSION = 10000
# Los recortes pequeños se amplían antes del OCR: mejora mucho la precisión.
MIN_TARGET_HEIGHT = 520
MAX_UPSCALE = 4.0


class OcrError(RuntimeError):
    """Error al inicializar o ejecutar el motor de OCR."""


@dataclass
class OcrResult:
    lines: list[str] = field(default_factory=list)
    language: str = ""
    elapsed: float = 0.0

    @property
    def text(self) -> str:
        return "\n".join(self.lines)

    @property
    def joined_text(self) -> str:
        """Todas las líneas unidas en un solo párrafo."""
        return " ".join(line.strip() for line in self.lines if line.strip())


class OcrService:
    """Servicio de OCR asíncrono. Un único hilo trabajador atiende las peticiones."""

    def __init__(self) -> None:
        self._loop: asyncio.AbstractEventLoop | None = None
        self._engines: dict[str, object] = {}
        self._startup_error: str | None = None
        self._ready = threading.Event()
        self._thread = threading.Thread(target=self._run, name="ocr-worker", daemon=True)
        self._thread.start()
        self._ready.wait(20)
        if self._startup_error:
            raise OcrError(self._startup_error)
        if self._loop is None:
            raise OcrError("No se pudo iniciar el hilo de OCR.")

    # ------------------------------------------------------------------ hilo
    def _run(self) -> None:
        try:
            import winrt.runtime as winrt_runtime

            try:
                winrt_runtime.init_apartment(winrt_runtime.ApartmentType.MULTI_THREADED)
            except TypeError:  # versiones antiguas de winrt-runtime
                winrt_runtime.init_apartment()
        except Exception as exc:  # pragma: no cover - depende del entorno
            self._startup_error = (
                "No se pudieron cargar los componentes de Windows Runtime.\n"
                f"Detalle: {exc}\n\n"
                "Instala las dependencias con: pip install -r requirements.txt"
            )
            self._ready.set()
            return

        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        self._loop = loop
        self._ready.set()
        try:
            loop.run_forever()
        finally:
            loop.close()

    def shutdown(self) -> None:
        if self._loop is not None:
            self._loop.call_soon_threadsafe(self._loop.stop)

    # ------------------------------------------------------------------- API
    def available_languages(self) -> list[str]:
        """Etiquetas de idioma reconocibles instaladas en Windows (p. ej. 'es-ES')."""
        return self._call(self._available_languages).result(15)

    def default_language(self) -> str:
        return self._call(self._default_language).result(15)

    def recognize_async(self, image: Image.Image, language: str | None = None) -> Future:
        """Devuelve un Future con un OcrResult."""
        return self._call(self._recognize, image, language)

    # -------------------------------------------------------------- internos
    def _call(self, fn, *args) -> Future:
        if self._loop is None:
            raise OcrError("El servicio de OCR no está disponible.")

        async def runner():
            return await fn(*args)

        return asyncio.run_coroutine_threadsafe(runner(), self._loop)

    async def _available_languages(self) -> list[str]:
        from winrt.windows.media.ocr import OcrEngine

        return [lang.language_tag for lang in OcrEngine.available_recognizer_languages]

    async def _default_language(self) -> str:
        from winrt.windows.media.ocr import OcrEngine

        engine = OcrEngine.try_create_from_user_profile_languages()
        if engine is not None:
            return engine.recognizer_language.language_tag
        langs = await self._available_languages()
        return langs[0] if langs else ""

    def _engine(self, language: str | None):
        from winrt.windows.globalization import Language
        from winrt.windows.media.ocr import OcrEngine

        key = language or ""
        engine = self._engines.get(key)
        if engine is not None:
            return engine

        engine = None
        if language:
            try:
                engine = OcrEngine.try_create_from_language(Language(language))
            except Exception:
                engine = None
        if engine is None:
            engine = OcrEngine.try_create_from_user_profile_languages()
        if engine is None:
            raise OcrError(
                "Windows no tiene ningún paquete de OCR instalado.\n\n"
                "Instálalo en: Configuración › Hora e idioma › Idioma y región › "
                "(tu idioma) › Opciones de idioma › Reconocimiento óptico de caracteres."
            )
        self._engines[key] = engine
        return engine

    async def _recognize(self, image: Image.Image, language: str | None) -> OcrResult:
        started = time.perf_counter()
        engine = self._engine(language)
        bitmap = _to_software_bitmap(_prepare(image))
        result = await engine.recognize_async(bitmap)
        lines = [line.text for line in result.lines]
        return OcrResult(
            lines=lines,
            language=engine.recognizer_language.language_tag,
            elapsed=time.perf_counter() - started,
        )


# ----------------------------------------------------------------- utilidades
def _prepare(image: Image.Image) -> Image.Image:
    """Normaliza y reescala la imagen para obtener el mejor reconocimiento."""
    if image.mode != "RGB":
        image = image.convert("RGB")

    width, height = image.size
    if width == 0 or height == 0:
        raise OcrError("La imagen está vacía.")

    factor = 1.0
    if height < MIN_TARGET_HEIGHT:
        factor = min(MAX_UPSCALE, MIN_TARGET_HEIGHT / height)
    largest = max(width, height) * factor
    if largest > MAX_DIMENSION:
        factor *= MAX_DIMENSION / largest

    if abs(factor - 1.0) > 0.05:
        image = image.resize(
            (max(1, round(width * factor)), max(1, round(height * factor))),
            Image.LANCZOS,
        )
    return image


def _to_software_bitmap(image: Image.Image):
    from winrt.windows.graphics.imaging import BitmapPixelFormat, SoftwareBitmap
    from winrt.windows.security.cryptography import CryptographicBuffer

    rgba = image.convert("RGBA")
    data = bytearray(rgba.tobytes())
    data[0::4], data[2::4] = data[2::4], data[0::4]  # RGBA -> BGRA
    buffer = CryptographicBuffer.create_from_byte_array(bytes(data))
    return SoftwareBitmap.create_copy_from_buffer(
        buffer, BitmapPixelFormat.BGRA8, rgba.width, rgba.height
    )
