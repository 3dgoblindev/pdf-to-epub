@echo off
setlocal
cd /d "%~dp0"
title Construyendo PDF a EPUB

set PY=python
where python >nul 2>nul
if errorlevel 1 (
  where py >nul 2>nul
  if errorlevel 1 (
    echo No se encuentra Python. Instalalo desde https://www.python.org/downloads/
    echo y marca "Add python.exe to PATH" en el instalador.
    goto fail
  )
  set PY=py
)

echo.
echo [1/2] Instalando dependencias...
%PY% -m pip install --upgrade pymupdf tkinterdnd2 pyinstaller
if errorlevel 1 goto fail

echo.
echo [2/2] Creando el .exe (puede tardar un par de minutos)...
%PY% -m PyInstaller --noconfirm --clean --onefile --windowed --name "PDF a EPUB" --icon icon.ico --collect-all tkinterdnd2 --exclude-module numpy --exclude-module PIL --exclude-module matplotlib --exclude-module pandas --exclude-module scipy --exclude-module unittest --exclude-module pydoc pdf2epub_gui.py
if errorlevel 1 goto fail

echo.
echo ======================================================
echo  Listo: dist\PDF a EPUB.exe
echo  Puedes copiarlo donde quieras (es un solo archivo).
echo ======================================================
if exist "dist\PDF a EPUB.exe" explorer dist
pause
exit /b 0

:fail
echo.
echo *** Algo ha fallado. Revisa los mensajes de arriba. ***
pause
exit /b 1
