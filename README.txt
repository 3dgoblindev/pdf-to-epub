PDF to EPUB - windowed program
==============================

CONTENTS
  pdf2epub_gui.py   the window (tkinter, classic Windows look)
  pdf2epub.py       the conversion engine (keep it next to the window script)
  build.bat         builds the .exe
  icon.ico          icon
  requirements.txt  dependencies

BUILD THE .EXE
  1. Install Python (python.org) and tick "Add python.exe to PATH".
  2. Double-click build.bat. It installs what it needs and creates:
        dist\PDF a EPUB.exe
     It is a single file; copy it anywhere.

  You can also run it without building:   python pdf2epub_gui.py

USE
  - Drag PDFs or whole folders onto the window (or use "Add PDF...").
  - You can also drop a PDF onto the .exe, or an image onto the cover box.
  - Cover: a page of the PDF, your own image, or none.
  - OCR: "Automatic" only runs on pages without text. For a scanned book pick the
    book's language (eng, spa...).
  - "Split into parts of N MB" creates several EPUBs (Part 1 of 3...), each with its own
    cover and table of contents, e.g. to email them to a Kindle.
  - With several PDFs, each one becomes its own EPUB.
  - Language: the window and messages follow your Windows language; change it any time
    from the "Idioma / Language" menu (Espanol / English). Command line: --ui-lang en|es

SHARING THE .EXE
  It is self-contained: Python is not needed on the other computer (Windows 64-bit).
  Windows SmartScreen / some antivirus may warn about an unknown publisher: normal for
  an unsigned home-made .exe. Text-based PDFs work right away.

TESSERACT (OCR only)
  Not included. Install it from https://github.com/UB-Mannheim/tesseract/wiki
  (English is included; tick "Spanish" if you need it). The program finds it in
  "C:\Program Files\Tesseract-OCR" by itself; no PATH changes needed.
  For a portable setup, copy that folder as "Tesseract-OCR" next to the .exe.
