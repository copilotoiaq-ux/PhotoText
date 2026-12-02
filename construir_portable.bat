@echo off
title PhotoText - construir version portable
cd /d "%~dp0"
python tools\build_portable.py
if errorlevel 1 (
  echo.
  echo No se pudo construir la version portable.
  pause
  exit /b 1
)
echo.
echo Listo: el ZIP esta en la carpeta "paquete".
pause
