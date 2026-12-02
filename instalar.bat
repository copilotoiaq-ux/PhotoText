@echo off
title PhotoText - instalacion de dependencias
cd /d "%~dp0"
echo Instalando dependencias de PhotoText...
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
if errorlevel 1 (
  echo.
  echo Hubo un problema instalando las dependencias.
  pause
  exit /b 1
)
python tools\make_icon.py
echo.
echo Listo. Ejecuta PhotoText.bat para abrir la aplicacion.
pause
