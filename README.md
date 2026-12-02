# PhotoText

Captura una zona de la pantalla y obtén su texto, ya copiado al portapapeles. Para Windows 10 y 11.

El reconocimiento usa el motor de OCR **nativo de Windows** (`Windows.Media.Ocr`): funciona
sin conexión y las capturas nunca salen del equipo.

## Descargar

1. Ve a **[Releases](../../releases/latest)** y descarga `PhotoText-portable-<versión>.zip`.
2. Clic derecho → **Extraer todo** (no lo ejecutes desde dentro del ZIP).
3. Doble clic en `PhotoText.bat`.

No hay que instalar nada ni hace falta ser administrador. La carpeta trae su propio Python
(el paquete embebido oficial de python.org), así que no incluye ningún `.exe` propio sin
firmar: el único ejecutable es el `pythonw.exe` firmado por la Python Software Foundation.
El `LEEME.txt` del ZIP explica el uso paso a paso.

## Uso

| Acción | Atajo global | Botón |
|---|---|---|
| Capturar una zona (arrastrando) | `Ctrl+Shift+S` | Capturar zona |
| Capturar toda la pantalla | `Ctrl+Shift+F` | Pantalla completa |
| Capturar la ventana activa | `Ctrl+Shift+W` | Ventana activa |

Los atajos funcionan con la ventana minimizada y **se cambian con el botón "Atajos..."**.
Mientras PhotoText está abierto, Windows le entrega esas combinaciones solo a ella, así que
si alguna choca con otro programa (`Ctrl+Shift+S` es "Guardar como" en muchos), cámbiala.

El texto aparece a la derecha, es editable y, con la opción activada, ya está en el
portapapeles. También acepta **Abrir imagen** (`Ctrl+O`) y **Pegar imagen** (`Ctrl+V`).
Otros atajos de la ventana: `Ctrl+Shift+C` copiar, `Ctrl+S` guardar texto, `F5` repetir el OCR.

### Sumar números

La casilla **Sumar números** abre un panel con todos los números del texto y su total,
pensado para facturas y listados:

- Un clic en un número lo excluye de la suma (o lo vuelve a incluir).
- Formato automático (`1.234,56` o `1,234.56`) o forzado.
- Ignora fechas, horas, códigos con guiones (`001-002-000123456`) y números con cero
  inicial (RUC, teléfonos). Corrige la confusión típica del OCR entre `o` y `0`.
- Se recalcula si editas el texto.

### Historial

El botón **Historial** guarda las últimas 20 capturas (imagen y texto) para volver a
abrirlas, por ejemplo para sumar de nuevo. Se pueden borrar todas o desactivar el guardado.

### Versiones nuevas

Al abrirse, la app consulta la última release de este repositorio y, si hay una más nueva,
muestra un enlace para descargarla.

## Privacidad

- Las capturas y el texto se procesan y guardan **solo en el equipo**.
- La única conexión a internet es la consulta de versión a `api.github.com` al arrancar.
- Datos locales en `%APPDATA%\PhotoText`: preferencias (`config.json`), historial
  (`historial\`) y registro de errores (`phototext.log`).

## Requisitos de Windows

Necesita el paquete de OCR del idioma, que casi siempre viene instalado. Si falta:
Configuración › Hora e idioma › Idioma y región › (idioma) › Opciones de idioma ›
**Reconocimiento óptico de caracteres**.

## Alternativas

Para copiar texto de vez en cuando, la herramienta **Recortes** de Windows 11 ya lo hace
(Acciones de texto). [Text Grab](https://github.com/TheJoeFin/Text-Grab) es más completo
(historial, calculadora). PhotoText existe para equipos donde no se pueden ejecutar `.exe`
sin firmar, y añade el copiado en un paso y la suma pensada para facturas.

## Desarrollo

Requiere Python 3.13 en Windows.

```bat
instalar.bat           :: instala las dependencias (versiones fijadas en requirements.txt)
PhotoText.bat          :: abre la app desde el código
python -m unittest     :: pruebas
construir_portable.bat :: genera paquete\PhotoText-portable-<versión>.zip
```

`construir_portable.bat` descarga el Python embebido de **la misma versión** que el Python
que lo ejecuta, le añade Tcl/Tk (el paquete embebido no lo trae), instala las dependencias
con `pip --target` y lo comprime.

### Publicar una versión

1. Sube `VERSION` en `version.py` (por ejemplo `1.1.0`).
2. `python -m unittest` y `construir_portable.bat`.
3. Prueba el ZIP en una carpeta nueva.
4. `gh release create v1.1.0 paquete\PhotoText-portable-1.1.0.zip --title "PhotoText 1.1.0" --notes "..."`

La etiqueta debe ser `v` + `VERSION`: es lo que compara el aviso de versión nueva.

### Archivos

| Archivo | Contenido |
|---|---|
| `app.py` | Ventana principal, atajos, historial y aviso de versión |
| `screen_capture.py` | Captura multimonitor y selector de zona |
| `ocr_engine.py` | Motor de OCR de Windows en un hilo aparte |
| `hotkeys.py` | Atajos globales (`RegisterHotKey`) y su formato |
| `number_sum.py` | Detección y suma de números |
| `history.py` | Historial de capturas |
| `updates.py` | Consulta de la última release en GitHub |
| `version.py` | Versión y repositorio |
| `tools/build_portable.py` | Construye el ZIP portable |
| `tools/make_icon.py` | Genera `assets/phototext.ico` |
| `LEEME_portable.txt` | Instrucciones que van dentro del ZIP |

## Licencia

[MIT](LICENSE)
