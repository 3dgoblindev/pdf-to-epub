# pdf-to-epub

**Free, offline PDF → EPUB converter** with OCR, custom covers and splitting into size-limited parts (handy for emailing books to a Kindle).
No uploads, no file-size limits, no paywall, no account. It runs on your machine.

[🇪🇸 Leer en español](README.es.md)

**⬇️ [Download PDF-a-EPUB.exe for Windows](https://github.com/3dgoblindev/pdf-to-epub/releases/latest/download/PDF-a-EPUB.exe)** (single file, no Python needed). All versions: [Releases](https://github.com/3dgoblindev/pdf-to-epub/releases).

> ## ⚠️ Heads up: this is mega vibe-coded
> I got sick and tired of every PDF/EPUB tool out there either having a megabyte limit or being paid.
> So I sat down with an AI (Claude) and vibe-coded this thing until it did what I wanted.
>
> It works great on *my* books. It has been tested on a handful of PDFs (including a 194-page scanned book), the EPUBs it
> produces pass [EPUBCheck](https://www.w3.org/publishing/epubcheck/), and that's about the extent of the QA.
> There is no test suite. Expect rough edges, weird PDFs it chokes on, and code that was written fast.
> Issues and PRs are very welcome.

## Why

Most online converters cap you at a few MB or a handful of conversions per day, and the desktop ones are mostly paid.
Most of them also do the lazy conversion: every PDF line becomes its own line in the EPUB, so the book comes out
chopped up and ugly on an e-reader. This tool tries to rebuild the book properly.

## What it does

- **Rebuilds real paragraphs**: joins broken lines, removes end-of-line hyphens (`impor-` / `tant` → `important`) and
  re-joins paragraphs that were cut by a page break.
- **Removes running headers, footers and page numbers** (even in scanned books, with OCR typos tolerated).
- **Reads two-column pages** in the right order.
- **Detects chapters**: from the PDF outline if there is one, otherwise from heading sizes, otherwise from the running
  heads at the top of the pages. Builds a navigable table of contents.
- **Keeps** italics, bold, bullet lists and images.
- **OCR for scanned PDFs** through [Tesseract](https://github.com/tesseract-ocr/tesseract) (`auto` = only pages with no text,
  or `force` = all pages).
- **Illustration pages stay illustrations**: scanned pages that are drawings/plates/colour are embedded as page images
  instead of being turned into OCR garbage.
- **Cover**: your own image, a page from the PDF, or none.
- **Split into parts** of at most N MB (`--split-mb 5`): each part is a complete EPUB with its own cover and table of contents.
- **MOBI to copy to a Kindle over USB** (`--format mobi` or `both`), nothing else to install. It also converts EPUBs you already
  have to MOBI (`python pdf2epub.py book.epub`). It is classic MOBI: bold, italics, headings, images, cover and table of contents;
  fine CSS is lost.
- **Join several PDFs into one book** (`--merge`): each PDF becomes a chapter, or a section with its chapters inside the TOC.
- **Scientific journal format** (`--journal`): each PDF is an article, with title, authors, abstract and keywords set off,
  sections in the TOC and references in small print; generated cover and contents page. Great for reading papers on a Kindle.
- **Skip pages** (`--skip-pages 1-2,5`), batch mode (many PDFs / whole folders).
- **Small classic-Windows-style GUI** with drag & drop, in English and Spanish.

## Install

You need Python 3.9 or newer (developed and tested on 3.12-3.14).

```bash
pip install pymupdf
```

Optional, only for the GUI drag & drop:

```bash
pip install tkinterdnd2
```

Optional, only for **OCR** (scanned PDFs): install Tesseract.

| OS | How |
|----|-----|
| Windows | https://github.com/UB-Mannheim/tesseract/wiki (English is included; tick *Spanish* or others if you need them). The tool finds it in `C:\Program Files\Tesseract-OCR` by itself, no PATH changes needed. |
| macOS | `brew install tesseract tesseract-lang` |
| Linux | `sudo apt install tesseract-ocr tesseract-ocr-eng` (+ other language packs) |

## Usage (command line)

```bash
# Basic: the cover is page 1 of the PDF
python pdf2epub.py book.pdf

# Your own cover, title and author
python pdf2epub.py book.pdf --cover cover.jpg --title "My Book" --author "Me"

# Scanned English book, skip page 1 (it's the old jacket), OCR in English
python pdf2epub.py scanned.pdf --ocr-lang eng --cover cover.jpg --skip-pages 1

# Split into parts of max 5 MB (e.g. to email to Kindle)
python pdf2epub.py book.pdf --split-mb 5

# MOBI to copy to a Kindle over USB ("documents" folder); both = EPUB and MOBI
python pdf2epub.py book.pdf --format mobi

# Turn an EPUB you already have into MOBI
python pdf2epub.py book.epub

# Join several PDFs into one book (in this order)
python pdf2epub.py ch1.pdf ch2.pdf ch3.pdf --merge --title "My book"

# Several papers as a scientific journal
python pdf2epub.py papers\*.pdf --journal --title "Game studies readings"
```

PowerShell tip: put paths with spaces in quotes, e.g. `python .\pdf2epub.py '.\My Book.pdf'`.

### Options

| Option | What it does |
|--------|--------------|
| `-o, --output` | Output EPUB path (default: next to the PDF) |
| `--title`, `--author`, `--lang` | Metadata (default: from the PDF / file name) |
| `--cover IMG` | Cover image (JPG/PNG/WebP…) |
| `--cover-page N` | Use page N of the PDF as the cover (default: 1) |
| `--no-cover` | No cover |
| `--ocr {off,auto,force}` | OCR mode (default `auto`: only pages without text) |
| `--ocr-lang LANG` | Tesseract language(s), e.g. `eng`, `spa`, `eng+spa` |
| `--ocr-dpi`, `--ocr-psm`, `--jobs` | OCR resolution, segmentation mode, parallel processes |
| `--split-mb N` | Split into several EPUBs of at most N MB (`0` = don't) |
| `--image-pages {off,auto,all}` | Scanned pages with pictures/colour → embed as image (default `auto`) |
| `--no-images` | Don't include images (smaller EPUB) |
| `--skip-pages 1-2,5` | Leave out those pages |
| `--keep-headers` | Don't remove running headers/footers |
| `--ignore-toc` | Ignore the PDF outline, use detected headings |
| `--chunk-pages N` | If there are no headings at all, split every N pages |
| `--ui-lang {es,en}` | Language of the messages (default: your system language) |

## Usage (GUI)

```bash
python pdf2epub_gui.py
```

Drag PDFs or whole folders onto the window, pick cover / OCR / options and hit **Convert**.
The language follows your Windows language and can be switched from the *Idioma / Language* menu.

### Build a single-file `.exe` (Windows)

Double-click `build.bat`. It installs the dependencies and runs PyInstaller; the result is `dist\PDF a EPUB.exe`
(around 80 MB, because it bundles Python and PyMuPDF). The `.exe` is self-contained: nobody needs Python to use it.
Windows SmartScreen / antivirus may complain about an unknown publisher; that's normal for an unsigned home-made exe.
Tesseract is **not** bundled: install it separately, or copy its folder as `Tesseract-OCR` next to the `.exe`.

> Don't commit the `.exe`. Attach it to a GitHub Release instead.

## How it works (short version)

1. PyMuPDF extracts every text line with its position, font size and style (or Tesseract's TSV output for scanned pages).
2. Repeated lines near the top/bottom of pages are removed as headers/footers; page order is fixed for multi-column pages.
3. Lines are glued into paragraphs using gaps, indentation, line length and punctuation.
4. Larger-than-body text becomes headings; chapters come from the outline, headings or running heads.
5. A plain EPUB 3 (with an NCX for old readers) is written by hand: XHTML + CSS, no dependencies besides PyMuPDF.

## Known limitations

- Complex tables, formulas and very artistic layouts come out as plain text.
- Footnotes stay in the flow as small paragraphs.
- OCR is never perfect: proofread. Pages that mix text and figures may be embedded as a whole-page image.
- Chapter detection is heuristic; on odd books you may get extra or missing chapters (try `--ignore-toc`, or tweak with `--skip-pages`).
- Only tested on a small pile of PDFs, mostly in English and Spanish.

## License / third-party notes

This tool depends on [PyMuPDF](https://pymupdf.readthedocs.io/), which is dual-licensed **AGPL-3.0 / commercial**.
If you distribute a build that bundles it (like the `.exe`), the AGPL applies to the combined work; keep that in mind
when choosing a license for your fork. Tesseract is Apache-2.0.

Now go out there and get some free books!
