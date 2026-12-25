@echo off
REM ============================================================
REM  Ajouby PDF - build the optional Rust extension (Phase 1)
REM  Output: ajoubi\_native.pyd (abi3, Python 3.8+ 64-bit)
REM  Requires: Rust stable MSVC toolchain + VS Build Tools.
REM ============================================================
setlocal
cd /d "%~dp0.."

set "PY=%~1"
if "%PY%"=="" set "PY=python"
set "CARGO=cargo"
where cargo >nul 2>nul
if errorlevel 1 if exist "%USERPROFILE%\.cargo\bin\cargo.exe" set "CARGO=%USERPROFILE%\.cargo\bin\cargo.exe"

set "PYO3_PYTHON="
for /f "delims=" %%i in ('%PY% -c "import sys; print(sys.executable)"') do set "PYO3_PYTHON=%%i"
if not defined PYO3_PYTHON (
  echo Python interpreter not found: %PY%
  exit /b 1
)

%CARGO% build --release -p ajouby-native --manifest-path rust\Cargo.toml
if errorlevel 1 exit /b 1

copy /y "rust\target\release\_native.dll" "ajoubi\_native.pyd" >nul
if errorlevel 1 exit /b 1
echo Built: ajoubi\_native.pyd
exit /b 0
