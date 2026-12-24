@echo off
chcp 65001 >nul
title work/place
if not exist "%~dp0install.ps1" goto unpack
if /i "%~1"=="/text" goto text
if not exist "%~dp0install_window.ps1" goto text
start "" /min powershell -NoProfile -STA -ExecutionPolicy Bypass -WindowStyle Hidden -File "%~dp0install_window.ps1"
exit /b

:text
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0install.ps1"
echo.
pause
exit /b

:unpack
echo Bitte entpacke zuerst die ZIP-Datei: Rechtsklick auf die Datei, dann "Alle extrahieren".
echo Starte danach Installieren.cmd im entpackten Ordner.
echo.
echo Please unpack the ZIP file first: right-click it, then "Extract All".
echo Then run Installieren.cmd in the unpacked folder.
echo.
pause
