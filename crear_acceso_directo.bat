@echo off
rem Crea un acceso directo a PhotoText en el Escritorio.
cd /d "%~dp0"
powershell -NoProfile -Command "$s=(New-Object -ComObject WScript.Shell).CreateShortcut([Environment]::GetFolderPath('Desktop')+'\PhotoText.lnk'); $s.TargetPath='%~dp0PhotoText.bat'; $s.WorkingDirectory='%~dp0'; $s.IconLocation='%~dp0assets\phototext.ico'; $s.Description='Capturar pantalla y extraer texto'; $s.Save()"
echo Acceso directo creado en el Escritorio.
pause
