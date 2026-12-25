@echo off
REM ============================================================
REM  Ajouby PDF - build the Windows 10/11 application folder
REM  Output: dist\AjoubyPDF_win10\AjoubyPDF.exe
REM  Requirements: Python 3.10+ with requirements.txt installed
REM ============================================================
setlocal
cd /d "%~dp0.."

set "PY=python"
set "STAGE=dist\_new_win10"
set "FINAL=dist\AjoubyPDF_win10"
set "OLD=dist\_old_win10"

echo [0/3] Building Rust native module...
call "%~dp0build_native.bat" %PY%
if errorlevel 1 echo WARNING: Rust native module not built - Python fallback will be used.

echo [1/3] Running PyInstaller...
%PY% -m PyInstaller --noconfirm --clean --windowed ^
  --name AjoubyPDF ^
  --icon "assets\ajouby.ico" ^
  --version-file "assets\version_win10.txt" ^
  --add-data "assets\ajouby.ico;assets" ^
  --add-data "assets\ajouby.png;assets" ^
  --hidden-import pymupdf --hidden-import docx --hidden-import openpyxl ^
  --hidden-import ajoubi._native ^
  --exclude-module numpy --exclude-module tkinter --exclude-module unittest ^
  --exclude-module PySide6.QtQuick --exclude-module PySide6.QtQml ^
  --exclude-module PySide6.QtQmlModels --exclude-module PySide6.QtOpenGL ^
  --exclude-module PySide6.QtPdf --exclude-module PySide6.QtNetwork ^
  --exclude-module PySide6.QtSvg --exclude-module PySide6.QtDBus ^
  --exclude-module PySide6.QtWebEngineCore --exclude-module PySide6.QtWebEngineWidgets ^
  --distpath "%STAGE%" --workpath "build" ^
  main.py
if errorlevel 1 goto :failed
if not exist "%STAGE%\AjoubyPDF\AjoubyPDF.exe" goto :failed

echo [1b/3] Pruning unused models/Qt components...
%PY% "scripts\prune_bundle.py" "%STAGE%\AjoubyPDF"
if errorlevel 1 goto :failed

echo [2/3] Installing the new build...
if exist "%OLD%" rmdir /s /q "%OLD%"
if exist "%FINAL%" move "%FINAL%" "%OLD%" >nul
move "%STAGE%\AjoubyPDF" "%FINAL%" >nul
if not exist "%FINAL%\AjoubyPDF.exe" goto :restore
rmdir /s /q "%OLD%" 2>nul
rmdir "%STAGE%" 2>nul
echo.
echo Built: %FINAL%\AjoubyPDF.exe
exit /b 0

:restore
echo Build failed while installing the new files.
if exist "%OLD%" move "%OLD%" "%FINAL%" >nul
exit /b 1

:failed
echo Build failed.
exit /b 1
