#!/usr/bin/env python3
"""
pdf2epub - Convierte un PDF en un EPUB reflowable y limpio.

  * Reconstruye párrafos (une líneas, quita guiones de fin de línea, une párrafos
    cortados por salto de página).
  * Elimina cabeceras, pies de página y números de página.
  * Detecta títulos (por tamaño de letra o por el índice/marcadores del PDF) y
    divide el libro en capítulos con índice navegable.
  * Mantiene cursiva, negrita e imágenes.
  * OCR opcional (Tesseract) para PDFs escaneados.
  * Portada: imagen propia, o una página del PDF.

Uso rápido:
  python pdf2epub.py libro.pdf
  python pdf2epub.py libro.pdf --cover portada.jpg --title "Mi libro" --author "Yo"
  python pdf2epub.py escaneado.pdf --ocr force --ocr-lang spa
"""
import argparse
import collections
import concurrent.futures as cf
import datetime
import html
import io
import os
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
import uuid
import zipfile
from xml.etree.ElementTree import ParseError as ET_ParseError

try:
    import pymupdf as fitz
except ImportError:  # versiones antiguas
    import fitz

VERSION = "1.3"

TERMINAL = tuple('.!?…:"”»')
BULLETS = "•●▪◦■□◆"
LANG_MAP = {"spa": "es", "eng": "en", "fra": "fr", "deu": "de", "ita": "it",
            "por": "pt", "nld": "nl", "cat": "ca", "rus": "ru", "pol": "pl"}



# --------------------------------------------------------------------------
# Idioma (mensajes del programa) / Language (program messages)
# --------------------------------------------------------------------------
UI_LANG = "es"
BOOK_LANG = "es"

MSG = {
 "es": {
  "reading": "Leyendo '{name}' ({n} páginas)...",
  "ocr_start": "OCR en {k} de {n} páginas (idioma: {lang}, {dpi} dpi)...",
  "ocr_progress": "  OCR {a}/{b}",
  "image_pages": "  {n} páginas con imágenes/color se incluirán como imagen: {pages}",
  "err_tess": ("ERROR: hay páginas que necesitan OCR pero Tesseract no está instalado.\n"
               "  Windows: https://github.com/UB-Mannheim/tesseract/wiki\n"
               "  macOS:   brew install tesseract tesseract-lang\n"
               "  Linux:   sudo apt install tesseract-ocr tesseract-ocr-spa"),
  "err_tess_run": "Tesseract falló en la página {p}: {msg}",
  "ocr_skip": ("AVISO: no se pudo hacer OCR en {k} página(s) ({msg}).\n"
               "  Como el PDF ya tiene texto, se sigue sin OCR: esas páginas se incluyen tal cual (con sus imágenes)."),
  "mobi_done": "  MOBI (para copiar al Kindle por USB): {out}  ({mb:.2f} MB)",
  "epub_in": "Convirtiendo '{name}' de EPUB a MOBI...",
  "err_epub": "ERROR: no se pudo leer el EPUB ({msg}).",
  "tess_dl": "Descargando el idioma '{lang}' de Tesseract (solo la primera vez)...",
  "err_tess_lang": ("ERROR: Tesseract no tiene instalado el idioma '{lang}' y no se pudo descargar ({msg}).\n"
                    "  Descarga {lang}.traineddata de https://github.com/tesseract-ocr/tessdata\n"
                    "  y cópialo en: {dir}\n"
                    "  (o vuelve a ejecutar el instalador de Tesseract marcando ese idioma)."),
  "err_skip": "ERROR: --skip-pages no válido: {spec}",
  "err_pass": "ERROR: el PDF está protegido con contraseña.",
  "err_coverpage": "ERROR: --cover-page fuera de rango (1-{n})",
  "err_notext": "ERROR: no se encontró texto. Si el PDF es escaneado, usa --ocr force.",
  "err_nocontent": "ERROR: no se pudo extraer contenido.",
  "err_nofile": "ERROR: no existe {f}",
  "done_parts": "\nListo: {n} partes (máx. {mb:g} MB cada una):",
  "done_one": "\nListo: {out}  ({mb:.2f} MB)",
  "title_line": "  Título: {title}",
  "author_part": " · Autor: {author}",
  "chap_line": "  {n} capítulos ({how}), ~{words:,} palabras, {imgs} imágenes, {removed} cabeceras/pies/números de página eliminados",
  "how_journal": "{n} artículos, formato revista", "how_merge": "{n} PDF unidos",
  "h_merge": "Unir todos los PDF de entrada en un solo libro (cada PDF, un capítulo o sección)",
  "h_journal": "Formato revista científica: cada PDF es un artículo (título, autores, resumen, referencias)",
  "how_toc": "índice del PDF", "how_heads": "cabeceras de página", "how_titles": "títulos detectados",
  "ocr_done": "  OCR aplicado a {n} páginas: revisa el texto, el OCR nunca es perfecto.",
  "desc": "Convierte PDF a EPUB limpio, con OCR opcional y portada.",
  "h_input": "PDF de entrada (o EPUB, para pasarlo a MOBI)", "h_output": "EPUB de salida (por defecto, junto al PDF)",
  "g_meta": "metadatos y portada", "g_ocr": "OCR", "g_struct": "estructura",
  "h_title": "Título (por defecto el de los metadatos del PDF o el nombre del archivo)",
  "h_author": "Autor", "h_lang": "Idioma del libro (es, en, fr...)",
  "h_cover": "Imagen de portada (JPG/PNG/WebP...)",
  "h_coverpage": "Usar esta página del PDF como portada (por defecto la 1)",
  "h_nocover": "No poner portada",
  "h_ocr": "off: nunca; auto: solo páginas sin texto; force: todas",
  "h_ocrlang": "Idioma(s) de Tesseract, ej. spa, eng, spa+eng",
  "h_ocrdpi": "Resolución del OCR", "h_ocrpsm": "Modo de segmentación de Tesseract",
  "h_jobs": "Procesos de OCR en paralelo",
  "h_split": "Dividir en varios EPUB de como máximo N MB (ej. 5, para enviar por correo a Kindle). 0 = no dividir",
  "h_noimages": "No incluir imágenes (EPUB más ligero)",
  "h_imgpages": "Páginas escaneadas con ilustraciones/color: auto = incluirlas como imagen",
  "h_skip": "Páginas a omitir, ej. 1-2,5",
  "h_keephead": "No eliminar cabeceras/pies de página",
  "h_ignoretoc": "Ignorar el índice del PDF y usar solo títulos detectados",
  "h_chunk": "Si no hay títulos, trocear cada N páginas",
  "h_uilang": "Idioma de los mensajes (es/en)",
  "h_format": "Formato de salida: epub, mobi (para copiar al Kindle por USB) o both (los dos). Si la entrada es un .epub, se convierte a .mobi",
 },
 "en": {
  "reading": "Reading '{name}' ({n} pages)...",
  "ocr_start": "Running OCR on {k} of {n} pages (language: {lang}, {dpi} dpi)...",
  "ocr_progress": "  OCR {a}/{b}",
  "image_pages": "  {n} pages with pictures/colour will be included as images: {pages}",
  "err_tess": ("ERROR: some pages need OCR but Tesseract is not installed.\n"
               "  Windows: https://github.com/UB-Mannheim/tesseract/wiki\n"
               "  macOS:   brew install tesseract tesseract-lang\n"
               "  Linux:   sudo apt install tesseract-ocr tesseract-ocr-eng"),
  "err_tess_run": "Tesseract failed on page {p}: {msg}",
  "ocr_skip": ("WARNING: OCR could not be run on {k} page(s) ({msg}).\n"
               "  The PDF already has text, so it continues without OCR: those pages are kept as they are (with their images)."),
  "mobi_done": "  MOBI (to copy to a Kindle over USB): {out}  ({mb:.2f} MB)",
  "epub_in": "Converting '{name}' from EPUB to MOBI...",
  "err_epub": "ERROR: could not read the EPUB ({msg}).",
  "tess_dl": "Downloading Tesseract language '{lang}' (first time only)...",
  "err_tess_lang": ("ERROR: Tesseract language '{lang}' is not installed and could not be downloaded ({msg}).\n"
                    "  Download {lang}.traineddata from https://github.com/tesseract-ocr/tessdata\n"
                    "  and copy it to: {dir}\n"
                    "  (or re-run the Tesseract installer and tick that language)."),
  "err_skip": "ERROR: invalid --skip-pages value: {spec}",
  "err_pass": "ERROR: the PDF is password-protected.",
  "err_coverpage": "ERROR: --cover-page out of range (1-{n})",
  "err_notext": "ERROR: no text found. If the PDF is scanned, use --ocr force.",
  "err_nocontent": "ERROR: could not extract any content.",
  "err_nofile": "ERROR: file not found: {f}",
  "done_parts": "\nDone: {n} parts (max. {mb:g} MB each):",
  "done_one": "\nDone: {out}  ({mb:.2f} MB)",
  "title_line": "  Title: {title}",
  "author_part": " · Author: {author}",
  "chap_line": "  {n} chapters ({how}), ~{words:,} words, {imgs} images, {removed} headers/footers/page numbers removed",
  "how_journal": "{n} articles, journal format", "how_merge": "{n} PDFs joined",
  "h_merge": "Join all input PDFs into one book (each PDF becomes a chapter or section)",
  "h_journal": "Scientific journal format: each PDF is an article (title, authors, abstract, references)",
  "how_toc": "PDF outline", "how_heads": "running heads", "how_titles": "detected headings",
  "ocr_done": "  OCR applied to {n} pages: please proofread, OCR is never perfect.",
  "desc": "Convert PDF to a clean EPUB, with optional OCR and cover.",
  "h_input": "Input PDF (or EPUB, to turn it into MOBI)", "h_output": "Output EPUB (default: next to the PDF)",
  "g_meta": "metadata and cover", "g_ocr": "OCR", "g_struct": "structure",
  "h_title": "Title (default: PDF metadata or file name)",
  "h_author": "Author", "h_lang": "Book language (es, en, fr...)",
  "h_cover": "Cover image (JPG/PNG/WebP...)",
  "h_coverpage": "Use this PDF page as the cover (default: page 1)",
  "h_nocover": "No cover",
  "h_ocr": "off: never; auto: only pages without text; force: all pages",
  "h_ocrlang": "Tesseract language(s), e.g. eng, spa, eng+spa",
  "h_ocrdpi": "OCR resolution", "h_ocrpsm": "Tesseract page segmentation mode",
  "h_jobs": "Parallel OCR processes",
  "h_split": "Split into several EPUBs of at most N MB (e.g. 5, to email to Kindle). 0 = don't split",
  "h_noimages": "Don't include images (smaller EPUB)",
  "h_imgpages": "Scanned pages with pictures/colour: auto = include them as images",
  "h_skip": "Pages to skip, e.g. 1-2,5",
  "h_keephead": "Keep running headers/footers",
  "h_ignoretoc": "Ignore the PDF outline and use detected headings only",
  "h_chunk": "If there are no headings, split every N pages",
  "h_uilang": "Message language (es/en)",
  "h_format": "Output format: epub, mobi (to copy to a Kindle over USB) or both. If the input is an .epub, it is converted to .mobi",
 },
}

# Textos que se escriben DENTRO del libro (según el idioma del libro)
BOOK = {
 "es": {"toc": "Índice", "cover": "Portada", "start": "Inicio", "part": "Parte", "of": "de", "cont": "cont.",
        "articles": "artículos", "various": "Varios autores"},
 "en": {"toc": "Contents", "cover": "Cover", "start": "Start", "part": "Part", "of": "of", "cont": "cont.",
        "articles": "articles", "various": "Various authors"},
}


def detect_ui_lang():
    try:
        if os.name == "nt":
            import ctypes
            lid = ctypes.windll.kernel32.GetUserDefaultUILanguage()
            return "es" if (lid & 0xFF) == 0x0A else "en"
    except Exception:
        pass
    import locale
    loc = (os.environ.get("LC_ALL") or os.environ.get("LANG") or (locale.getlocale()[0] or "")).lower()
    return "es" if loc.startswith("es") else "en"


def set_ui_lang(code):
    global UI_LANG
    UI_LANG = "es" if str(code or "").lower().startswith("es") else "en"


def set_book_lang(code):
    global BOOK_LANG
    BOOK_LANG = "es" if str(code or "").lower().startswith("es") else "en"


def t(key, **kw):
    return MSG[UI_LANG][key].format(**kw)


def bt(key):
    return BOOK[BOOK_LANG][key]


UI_LANG = detect_ui_lang()


def log(*a):
    if sys.stderr is not None:
        print(*a, file=sys.stderr, flush=True)


# --------------------------------------------------------------------------
# Modelo de línea
# --------------------------------------------------------------------------
class Line:
    __slots__ = ("x0", "y0", "x1", "y1", "size", "runs", "page", "blk",
                 "kind", "col", "bold", "pw", "ph", "text", "heading", "small", "conf")

    def __init__(self, x0, y0, x1, y1, size, runs, page, blk, kind, pw, ph):
        self.x0, self.y0, self.x1, self.y1 = x0, y0, x1, y1
        self.size = size
        self.runs = runs            # [[texto, bold, italic, sup], ...]
        self.page = page
        self.blk = blk
        self.kind = kind            # 'native' | 'ocr'
        self.col = None
        self.pw, self.ph = pw, ph
        self.text = "".join(r[0] for r in runs).strip()
        n = sum(len(r[0]) for r in runs) or 1
        self.bold = sum(len(r[0]) for r in runs if r[1]) / n > 0.85
        self.heading = None
        self.small = False
        self.conf = 100.0


# --------------------------------------------------------------------------
# Extracción: texto nativo
# --------------------------------------------------------------------------
def native_lines(page, pno):
    pw, ph = page.rect.width, page.rect.height
    out = []
    d = page.get_text("dict")
    for bi, b in enumerate(d.get("blocks", [])):
        if b.get("type") != 0:
            continue
        for l in b.get("lines", []):
            dx, dy = l.get("dir", (1, 0))
            if abs(dx) < 0.9:       # texto girado (marcas de agua, márgenes)
                continue
            runs, sizes = [], collections.Counter()
            for s in l.get("spans", []):
                t = s.get("text", "")
                if not t:
                    continue
                fname = (s.get("font") or "").lower()
                fl = s.get("flags", 0)
                bold = bool(fl & 16) or any(k in fname for k in ("bold", "black", "heavy", "semibold"))
                ital = bool(fl & 2) or any(k in fname for k in ("italic", "oblique"))
                sup = bool(fl & 1)
                runs.append([t, bold, ital, sup])
                if t.strip():
                    sizes[round(s["size"], 1)] += len(t.strip())
            if not runs or not sizes:
                continue
            size = sizes.most_common(1)[0][0]
            x0, y0, x1, y1 = l["bbox"]
            out.append(Line(x0, y0, x1, y1, size, runs, pno, bi, "native", pw, ph))
    return [ln for ln in out if ln.text]


# --------------------------------------------------------------------------
# Extracción: OCR con Tesseract (TSV -> líneas)
# --------------------------------------------------------------------------
TESS = None
NO_WINDOW = 0x08000000 if os.name == "nt" else 0   # sin ventanas de consola al lanzar Tesseract


def find_tesseract():
    """Busca Tesseract: PATH, carpeta junto al programa, o rutas habituales de instalación."""
    global TESS
    if TESS and os.path.isfile(TESS):
        return TESS
    exe = "tesseract.exe" if os.name == "nt" else "tesseract"
    base = os.path.dirname(os.path.abspath(sys.executable if getattr(sys, "frozen", False) else __file__))
    cands = [os.path.join(base, "Tesseract-OCR", exe), os.path.join(base, "tesseract", exe)]
    found = shutil.which("tesseract")
    if found:
        cands.append(found)
    cands += [r"C:\Program Files\Tesseract-OCR\tesseract.exe",
              r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
              os.path.expandvars(r"%LOCALAPPDATA%\Programs\Tesseract-OCR\tesseract.exe"),
              "/opt/homebrew/bin/tesseract", "/usr/local/bin/tesseract"]
    for c in cands:
        if c and os.path.isfile(c):
            TESS = c
            td = os.path.join(os.path.dirname(c), "tessdata")
            if os.path.isdir(td) and not os.environ.get("TESSDATA_PREFIX"):
                os.environ["TESSDATA_PREFIX"] = td
            return TESS
    return None


def tesseract_available():
    return find_tesseract() is not None


TESSDATA = None   # carpeta tessdata que se pasa a Tesseract (--tessdata-dir)
TESSDATA_URL = "https://github.com/tesseract-ocr/tessdata/raw/main/{lang}.traineddata"


class OcrUnavailable(Exception):
    """Tesseract o el idioma pedido no están disponibles."""


def system_tessdata():
    """Carpeta tessdata de la instalación de Tesseract (o TESSDATA_PREFIX)."""
    find_tesseract()
    td = os.environ.get("TESSDATA_PREFIX")
    if td and os.path.isdir(td):
        return td
    return None


def user_tessdata():
    """Carpeta propia (sin permisos de administrador) para idiomas descargados."""
    if os.name == "nt":
        base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    else:
        base = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
    return os.path.join(base, "pdf2epub", "tessdata")


def installed_langs(td):
    if not td or not os.path.isdir(td):
        return set()
    return {f[:-len(".traineddata")] for f in os.listdir(td) if f.endswith(".traineddata")}


def _download_lang(lang, dest_dir):
    import urllib.request
    os.makedirs(dest_dir, exist_ok=True)
    dest = os.path.join(dest_dir, lang + ".traineddata")
    tmp = dest + ".part"
    req = urllib.request.Request(TESSDATA_URL.format(lang=lang), headers={"User-Agent": "pdf2epub"})
    with urllib.request.urlopen(req, timeout=60) as r, open(tmp, "wb") as f:
        shutil.copyfileobj(r, f)
    if os.path.getsize(tmp) < 100_000:   # una página de error, no un modelo
        os.remove(tmp)
        raise RuntimeError("descarga no válida")
    os.replace(tmp, dest)


def prepare_tessdata(lang_spec):
    """Comprueba que estén los idiomas pedidos (ej. 'spa+eng'). Si falta alguno,
    lo descarga a una carpeta del usuario y usa esa carpeta para Tesseract.
    Sale con un mensaje claro si no lo consigue."""
    global TESSDATA
    langs = [x for x in re.split(r"[+,\s]+", lang_spec or "") if x]
    for x in langs:
        if not re.fullmatch(r"[A-Za-z0-9_]+", x):
            raise OcrUnavailable(t("err_tess_lang", lang=x, msg="nombre no válido", dir=user_tessdata()))
    sys_td = system_tessdata()
    have = installed_langs(sys_td)
    if all(x in have for x in langs):
        TESSDATA = sys_td
        return
    # Falta algo: preparar la carpeta del usuario (con configs/ para la salida 'tsv').
    usr = user_tessdata()
    os.makedirs(usr, exist_ok=True)
    if sys_td:
        for sub in ("configs", "tessconfigs"):
            src, dst = os.path.join(sys_td, sub), os.path.join(usr, sub)
            if os.path.isdir(src) and not os.path.isdir(dst):
                shutil.copytree(src, dst)
    if not os.path.isfile(os.path.join(usr, "configs", "tsv")):
        os.makedirs(os.path.join(usr, "configs"), exist_ok=True)
        with open(os.path.join(usr, "configs", "tsv"), "w") as f:
            f.write("tessedit_create_tsv 1\n")
    for x in langs:
        dst = os.path.join(usr, x + ".traineddata")
        if os.path.isfile(dst):
            continue
        if x in have:
            shutil.copy2(os.path.join(sys_td, x + ".traineddata"), dst)
            continue
        log(t("tess_dl", lang=x))
        try:
            _download_lang(x, usr)
        except Exception as e:
            raise OcrUnavailable(t("err_tess_lang", lang=x, msg=str(e)[:120], dir=usr))
    TESSDATA = usr


def _ocr_worker(png, lang, dpi, psm, pw, ph, pno):
    env = dict(os.environ, OMP_THREAD_LIMIT="1")
    try:
        r = subprocess.run(
            [find_tesseract() or "tesseract", png, "stdout"]
            + (["--tessdata-dir", TESSDATA] if TESSDATA else [])
            + ["-l", lang, "--psm", str(psm), "--dpi", str(dpi), "tsv"],
            capture_output=True, text=True, env=env, encoding="utf-8", creationflags=NO_WINDOW)
    finally:
        try:
            os.remove(png)
        except OSError:
            pass
    if r.returncode != 0:
        raise RuntimeError(t("err_tess_run", p=pno + 1, msg=r.stderr.strip()[:300]))
    scale = 72.0 / dpi
    words = collections.OrderedDict()
    for row in r.stdout.splitlines()[1:]:
        c = row.split("\t")
        if len(c) < 12 or c[0] != "5":
            continue
        txt = c[11].strip()
        try:
            conf = float(c[10])
        except ValueError:
            continue
        if not txt or conf < 5:
            continue
        key = (int(c[2]), int(c[3]), int(c[4]))
        words.setdefault(key, []).append(
            (int(c[6]), int(c[7]), int(c[8]), int(c[9]), txt, conf))
    lines = []
    for (blk, par, _ln), ws in words.items():
        x0 = min(w[0] for w in ws) * scale
        y0 = min(w[1] for w in ws) * scale
        x1 = max(w[0] + w[2] for w in ws) * scale
        y1 = max(w[1] + w[3] for w in ws) * scale
        hs = sorted(w[3] for w in ws)
        size = hs[int(len(hs) * 0.75) - 1 if len(hs) > 3 else -1] * scale
        text = " ".join(w[4] for w in ws)
        ln = Line(x0, y0, x1, y1, size, [[text, False, False, False]],
                  pno, blk * 1000 + par, "ocr", pw, ph)
        ln.conf = sum(w[5] for w in ws) / len(ws)
        if ln.conf < 45:        # ruido (dibujos, manchas, letra a mano)
            continue
        lines.append(ln)
    return lines


def needs_ocr(page, mode):
    if mode == "force":
        return True
    if mode == "off":
        return False
    txt = page.get_text().strip()
    if len(txt) < 25:
        return bool(page.get_images()) or len(txt) == 0 and bool(page.get_drawings())
    bad = sum(1 for ch in txt if ch == "�" or 0xE000 <= ord(ch) <= 0xF8FF)
    return bad / len(txt) > 0.2


def classify_image_page(page, lines):
    """Para páginas escaneadas: ¿es una ilustración / página a color en vez de texto?
    Devuelve (es_imagen, a_color)."""
    pix = page.get_pixmap(dpi=36, colorspace=fitz.csRGB)
    w, h = pix.width, pix.height
    sm = pix.samples
    r, g, b = sm[0::3], sm[1::3], sm[2::3]
    n = w * h
    colorful = 0
    gray = bytearray(n)
    for i, (a, bb, c) in enumerate(zip(r, g, b)):
        mx = a if a > bb else bb
        mx = mx if mx > c else c
        mn = a if a < bb else bb
        mn = mn if mn < c else c
        if mx - mn > 45:
            colorful += 1
        gray[i] = (a + bb + c) // 3
    color_frac = colorful / n
    covered = bytearray(n)
    k = 36.0 / 72.0
    for l in lines:
        x0, x1 = max(0, int(l.x0 * k) - 2), min(w, int(l.x1 * k) + 3)
        y0, y1 = max(0, int(l.y0 * k) - 2), min(h, int(l.y1 * k) + 3)
        for y in range(y0, y1):
            covered[y * w + x0:y * w + x1] = b"\x01" * (x1 - x0)
    mx_, my_ = int(w * 0.03), int(h * 0.03)
    unc = 0
    for y in range(my_, h - my_):
        row = y * w
        for x in range(mx_, w - mx_):
            if gray[row + x] < 150 and not covered[row + x]:
                unc += 1
    unc_frac = unc / n
    return (color_frac > 0.06 or unc_frac > 0.05), color_frac > 0.03


def render_page_jpeg(page, color):
    if color:
        pix = page.get_pixmap(dpi=130, colorspace=fitz.csRGB)
        return pix.tobytes("jpeg", jpg_quality=82)
    pix = page.get_pixmap(dpi=130, colorspace=fitz.csGRAY)
    return pix.tobytes("jpeg", jpg_quality=78)


def native_dpi(page):
    best = 0
    for im in page.get_images(full=True):
        try:
            for r in page.get_image_rects(im[0]):
                if r.width > page.rect.width * 0.5:
                    best = max(best, im[2] / (r.width / 72.0))
        except Exception:
            pass
    return best


def extract_all(doc, args):
    n = len(doc)
    pages = [None] * n
    ocr_pages = [i for i in range(n) if needs_ocr(doc[i], args.ocr)]
    if args.ocr == "auto" and ocr_pages and n - len(ocr_pages) >= n / 2:
        # PDF con texto real: las páginas casi vacías son fotos/ilustraciones
        # (portada, láminas...). Se dejan como imagen, sin OCR; solo se hace OCR
        # en páginas con texto ilegible (fuentes mal codificadas).
        ocr_pages = [i for i in ocr_pages if len(doc[i].get_text().strip()) >= 25]
    # En modo automático, si el PDF ya tiene texto en otras páginas, un fallo del OCR
    # (Tesseract o idioma que falta, error en una página) no detiene la conversión.
    soft = args.ocr == "auto" and any(
        len(doc[i].get_text().strip()) >= 25 for i in range(n) if i not in set(ocr_pages))
    ocr_failed = []

    def ocr_problem(msg, idxs):
        short = msg.strip().splitlines()[0][:200] if msg.strip() else "?"
        if not soft:
            sys.exit(msg)
        log(t("ocr_skip", k=len(idxs), msg=short.replace("ERROR: ", "").rstrip(".")))

    if ocr_pages:
        try:
            if not tesseract_available():
                raise OcrUnavailable(t("err_tess"))
            prepare_tessdata(args.ocr_lang)
        except OcrUnavailable as e:
            ocr_problem(str(e), ocr_pages)
            ocr_pages = []
    if ocr_pages:
        log(t("ocr_start", k=len(ocr_pages), n=n, lang=args.ocr_lang, dpi=args.ocr_dpi))
    tmp = tempfile.mkdtemp(prefix="pdf2epub_")
    try:
        with cf.ThreadPoolExecutor(max_workers=max(1, args.jobs)) as ex:
            futs = {}
            done_count = 0
            for i in range(n):
                page = doc[i]
                if i in ocr_pages:
                    nd = native_dpi(page)
                    dpi = min(args.ocr_dpi, max(200, int(nd))) if nd else args.ocr_dpi
                    pix = page.get_pixmap(dpi=dpi, colorspace=fitz.csGRAY)
                    png = os.path.join(tmp, f"p{i}.png")
                    pix.save(png)
                    del pix
                    futs[i] = ex.submit(_ocr_worker, png, args.ocr_lang, dpi,
                                        args.ocr_psm, page.rect.width, page.rect.height, i)
                    while sum(1 for f in futs.values() if not f.done()) >= args.jobs * 2:
                        cf.wait(list(futs.values()), return_when=cf.FIRST_COMPLETED)
                else:
                    pages[i] = native_lines(page, i)
            first_err = None
            for i, f in futs.items():
                try:
                    pages[i] = f.result()
                except Exception as e:
                    if not soft:
                        raise
                    first_err = first_err or str(e)
                    ocr_failed.append(i)
                    pages[i] = native_lines(doc[i], i)
                done_count += 1
                if done_count % 10 == 0 or done_count == len(futs):
                    log(t("ocr_progress", a=done_count, b=len(futs)))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    if ocr_failed:
        ocr_problem(first_err, ocr_failed)
        ocr_pages = [i for i in ocr_pages if i not in set(ocr_failed)]
    # páginas escaneadas que son ilustraciones / color -> se guardan como imagen
    image_pages = {}
    if ocr_pages and args.image_pages != "off":
        for i in sorted(ocr_pages):
            if i in args.skip_set:
                continue
            is_img, color = classify_image_page(doc[i], pages[i])
            if is_img or args.image_pages == "all":
                image_pages[i] = render_page_jpeg(doc[i], color)
                pages[i] = []
        if image_pages:
            log(t("image_pages", n=len(image_pages),
                  pages=", ".join(str(i + 1) for i in sorted(image_pages)[:30]) + ("..." if len(image_pages) > 30 else "")))
    return pages, set(ocr_pages), image_pages


# --------------------------------------------------------------------------
# Orden de lectura (soporta 2 columnas)
# --------------------------------------------------------------------------
def reading_order(lines, pw):
    if not lines:
        return lines
    lines = sorted(lines, key=lambda l: (round(l.y0, 0), l.x0))
    lo, hi = pw * 0.38, pw * 0.62
    # ¿existe un canal vertical vacío en el centro?
    crossing = [l for l in lines if l.x0 < hi and l.x1 > lo]
    narrow = [l for l in lines if (l.x1 - l.x0) < pw * 0.55]
    left = [l for l in narrow if l.x1 <= hi]
    right = [l for l in narrow if l.x0 >= lo]
    gutter_ok = False
    if len(lines) >= 12 and len(left) >= 0.3 * len(lines) and len(right) >= 0.3 * len(lines):
        # buscar canal real: x donde casi ninguna línea pasa
        best = None
        for gx in range(int(lo), int(hi), 3):
            cross = sum(1 for l in lines if l.x0 < gx < l.x1)
            if best is None or cross < best[0]:
                best = (cross, gx)
        if best and best[0] <= 0.12 * len(lines):
            gutter_ok = True
            gx = best[1]
    if not gutter_ok:
        return lines
    out, seg_l, seg_r = [], [], []

    def flush():
        out.extend(sorted(seg_l, key=lambda l: l.y0))
        out.extend(sorted(seg_r, key=lambda l: l.y0))
        seg_l.clear()
        seg_r.clear()

    for l in lines:
        if l.x0 < gx < l.x1:  # línea a ancho completo
            flush()
            out.append(l)
        elif l.x1 <= gx:
            l.col = 0
            seg_l.append(l)
        else:
            l.col = 1
            seg_r.append(l)
    flush()
    return out


# --------------------------------------------------------------------------
# Limpieza: cabeceras / pies / números de página
# --------------------------------------------------------------------------
PAGENUM = re.compile(r"^\W*(\d{1,4}|[ivxlcdm]{1,7}|página\s+\d+|page\s+\d+|\d+\s*/\s*\d+)\W*$", re.I)


def norm_key(t):
    letters = re.sub(r"[^a-záéíóúüñ]", "", t.lower())
    return letters[:14] if len(letters) >= 8 else "#" + re.sub(r"\d+", "#", t.lower().strip())


def strip_headers_footers(pages, keep=False, heads=None):
    if keep:
        return 0
    n = len(pages)
    band = 0.09
    counter = collections.Counter()
    for lines in pages:
        seen = set()
        for l in lines:
            if l.y1 < l.ph * band or l.y0 > l.ph * (1 - band):
                k = norm_key(l.text)
                if k not in seen:
                    counter[k] += 1
                    seen.add(k)
    thr = max(3, int(0.02 * n)) if n >= 4 else 99
    removed = 0
    for i, lines in enumerate(pages):
        keep_l = []
        for l in lines:
            in_band = l.y1 < l.ph * band or l.y0 > l.ph * (1 - band)
            k = norm_key(l.text)
            long_key = not k.startswith("#")
            if in_band and ((counter[k] >= thr and (long_key or counter[k] >= 0.2 * n))
                            or PAGENUM.match(l.text)):
                removed += 1
                if heads is not None and l.y1 < l.ph * band and long_key:
                    heads[i] = l.text
                continue
            keep_l.append(l)
        pages[i] = keep_l
    return removed


# --------------------------------------------------------------------------
# Estadísticas de cuerpo y detección de títulos
# --------------------------------------------------------------------------
def body_sizes(pages):
    res = {}
    for kind in ("native", "ocr"):
        c = collections.Counter()
        for lines in pages:
            for l in lines:
                if l.kind == kind and len(l.text) >= 15:
                    c[round(l.size * 2) / 2] += len(l.text)
        if c:
            res[kind] = c.most_common(1)[0][0]
    return res


def merge_dropcaps(lines, body):
    out, i = [], 0
    while i < len(lines):
        l = lines[i]
        b = body.get(l.kind, l.size)
        if (len(l.text) == 1 and l.text.isalpha() and l.size >= 2.0 * b
                and i + 1 < len(lines) and lines[i + 1].page == l.page):
            nxt = lines[i + 1]
            nxt.runs[0][0] = l.text + nxt.runs[0][0].lstrip()
            nxt.text = "".join(r[0] for r in nxt.runs).strip()
            i += 1
            continue
        out.append(l)
        i += 1
    return out


def plausible_text(t):
    words = re.findall(r"[^\W\d_]+", t)
    if not words or sum(len(w) for w in words) < 4:
        return False
    letters = sum(len(w) for w in words)
    if letters / max(len(re.sub(r"\s", "", t)), 1) < 0.7:
        return False
    if sum(len(w) for w in words) / len(words) < 3:
        return False
    return all(re.search(r"[aeiouyáéíóúüAEIOUY]", w) for w in words if len(w) >= 3)


def detect_headings(lines, body, col_ref):
    sizes = collections.Counter()
    for l in lines:
        b = body.get(l.kind, l.size)
        thr = 1.18 if l.kind == "native" else 1.55
        t = l.text
        if len(t) > 140 or len(re.sub(r"\W", "", t)) < 1:
            continue
        if t.endswith(",") or t.startswith(tuple(BULLETS)):
            continue
        if l.size >= b * thr and (l.kind == "native" or (plausible_text(t) and l.conf >= 70)):
            l.heading = ("size", round(l.size * 2) / 2)
            sizes[l.heading[1]] += 1
        elif l.kind == "native" and l.bold and len(t) <= 80 and not t.endswith((".", ",", ";")) \
                and abs(l.size - b) <= b * 0.15:
            ref_l, ref_r = col_ref.get((l.page, l.col), (l.x0, l.x1))
            if (l.x1 - l.x0) < 0.8 * (ref_r - ref_l):
                l.heading = ("bold", b)
    # niveles por tamaños (agrupar tamaños parecidos)
    uniq = sorted(sizes, reverse=True)
    clusters = []
    for s in uniq:
        if clusters and s >= clusters[-1][-1] * 0.92:
            clusters[-1].append(s)
        else:
            clusters.append([s])
    level_of = {}
    for rank, cl in enumerate(clusters):
        for s in cl:
            level_of[s] = min(rank + 1, 3)
    lowest = min(len(clusters) + 1, 3)
    for l in lines:
        if l.heading:
            kind, s = l.heading
            l.heading = level_of.get(s, lowest) if kind == "size" else lowest
    return lines


def compute_column_refs(pages):
    ref = {}
    for lines in pages:
        groups = collections.defaultdict(list)
        for l in lines:
            if len(l.text) >= 15:
                groups[(l.page, l.col)].append(l)
        for k, ls in groups.items():
            x0s = sorted(l.x0 for l in ls)
            x1s = sorted(l.x1 for l in ls)
            ref[k] = (x0s[int(len(x0s) * 0.12)], x1s[int(len(x1s) * 0.88) - 1 if len(x1s) > 8 else -1])
    return ref


def typical_pitch(pages):
    pitches = []
    for lines in pages:
        for a, b in zip(lines, lines[1:]):
            if a.page == b.page and a.col == b.col and a.blk == b.blk and abs(a.size - b.size) < 0.6:
                p = b.y0 - a.y0
                if 0.8 * a.size < p < 2.6 * a.size:
                    pitches.append(p / max(a.size, 1))
    return statistics.median(pitches) if pitches else 1.25


# --------------------------------------------------------------------------
# Construcción de párrafos
# --------------------------------------------------------------------------
def ends_terminal(t):
    return t.rstrip().endswith(TERMINAL)


def join_runs(cur, new_runs):
    """Añade runs de la nueva línea al párrafo, quitando guiones de fin de línea."""
    if not cur:
        return [list(r) for r in new_runs]
    # texto final del párrafo
    last = cur[-1]
    tail = last[0].rstrip()
    nxt = new_runs[0][0].lstrip()
    sep = " "
    if tail.endswith("­"):
        last[0] = tail[:-1]
        sep = ""
    elif tail.endswith("-") and len(tail) >= 2 and tail[-2].isalpha() and nxt[:1].islower():
        last[0] = tail[:-1]
        sep = ""
    elif tail.endswith("-") and len(tail) >= 2 and tail[-2].isalpha():
        last[0] = tail
        sep = ""
    else:
        last[0] = tail
    first = [nxt] + list(new_runs[0][1:])
    merged = [list(r) for r in new_runs]
    merged[0] = first
    if sep:
        merged[0][0] = sep + merged[0][0]
    return cur + merged


def build_elements(pages, body, col_ref, pitch_norm, images_by_page, kill_bold, kill_ital):
    elements = []
    cur = None  # {'runs','cls','last'}

    def flush():
        nonlocal cur
        if cur and "".join(r[0] for r in cur["runs"]).strip():
            elements.append({"t": cur["cls"], "runs": cur["runs"], "page": cur["page"]})
        cur = None

    for pno, lines in enumerate(pages):
        imgs = sorted(images_by_page.get(pno, []), key=lambda im: im["y0"])
        ii = 0

        def emit_images_before(y):
            nonlocal ii
            while ii < len(imgs) and imgs[ii]["y0"] <= y:
                flush()
                elements.append({"t": "img", "name": imgs[ii]["name"], "page": pno})
                ii += 1

        for ln in lines:
            emit_images_before(ln.y0)
            b = body.get(ln.kind, ln.size)
            ln.small = ln.size < b * 0.85 and not ln.heading and ln.kind == "native"
            # --- títulos
            if ln.heading:
                flush()
                prev = elements[-1] if elements else None
                if (prev and prev["t"] == "h" and prev["page"] == ln.page and prev["lvl"] == ln.heading
                        and prev.get("last_y1") is not None and -0.7 * ln.size < ln.y0 - prev["last_y1"] < ln.size * 1.2):
                    prev["text"] += " " + ln.text
                    prev["last_y1"] = ln.y1
                else:
                    elements.append({"t": "h", "lvl": ln.heading, "text": ln.text,
                                     "page": ln.page, "last_y1": ln.y1})
                continue
            # --- runs con estilo
            runs = []
            for r in ln.runs:
                runs.append([r[0], r[1] and not kill_bold, r[2] and not kill_ital, r[3]])
            text = ln.text
            is_bullet = text[:1] in BULLETS
            if is_bullet:
                runs[0][0] = runs[0][0].lstrip()[1:].lstrip() if runs[0][0].lstrip()[:1] in BULLETS else runs[0][0]
            ref_l, ref_r = col_ref.get((ln.page, ln.col), (ln.x0, ln.x1))
            colw = max(ref_r - ref_l, 1)
            cls = "nota" if ln.small else ("li" if is_bullet else "p")

            new_par = cur is None
            if cur is not None:
                prev = cur["last"]
                pend = ends_terminal(prev.text)
                p_ref_l, p_ref_r = col_ref.get((prev.page, prev.col), (prev.x0, prev.x1))
                p_colw = max(p_ref_r - p_ref_l, 1)
                prev_short = (prev.x1 - p_ref_l) < 0.72 * p_colw
                indented = (ln.x0 - ref_l) > max(0.8 * ln.size, 6)
                prev_indented = (prev.x0 - p_ref_l) > max(0.8 * prev.size, 6)
                starts_lower = text[:1].islower()
                same_flow = (prev.page == ln.page and prev.col == ln.col)
                if is_bullet or (cls == "nota") != (cur["cls"] == "nota"):
                    new_par = True
                elif text[:1] == "—" and (pend or prev_short):
                    new_par = True
                elif same_flow:
                    gap_pitch = (ln.y0 - prev.y0) / max(prev.size, 1)
                    if gap_pitch > pitch_norm * 1.55:
                        new_par = True
                    elif starts_lower and not pend:
                        new_par = False
                    elif indented and not prev_indented and (pend or prev_short):
                        new_par = True
                    elif pend and prev_short:
                        new_par = True
                    elif prev.blk != ln.blk and (pend or prev_short):
                        new_par = True
                else:  # salto de página o de columna
                    if indented and (pend or prev_short):
                        new_par = True
                    elif pend and prev_short:
                        new_par = True
                    elif starts_lower:
                        new_par = False
                    elif pend and not prev_short:
                        new_par = False
            if new_par:
                flush()
                cur = {"runs": [list(r) for r in runs], "cls": cls, "last": ln, "page": ln.page}
            else:
                cur["runs"] = join_runs(cur["runs"], runs)
                cur["last"] = ln
        emit_images_before(1e9)
    flush()
    return elements


# --------------------------------------------------------------------------
# Imágenes del PDF
# --------------------------------------------------------------------------
def extract_images(doc, ocr_pages, outdir_images, min_px=90):
    """Devuelve (by_page, files) donde files = {nombre: bytes}."""
    by_page, files = collections.defaultdict(list), {}
    n = len(doc)
    usage = collections.Counter()
    for pno in range(n):
        for im in doc[pno].get_images(full=True):
            usage[im[0]] += 1
    for pno in range(n):
        if pno in ocr_pages:
            continue
        page = doc[pno]
        pw, ph = page.rect.width, page.rect.height
        for im in page.get_images(full=True):
            xref = im[0]
            if usage[xref] >= 3 and n >= 6:     # logos / adornos repetidos
                continue
            try:
                rects = page.get_image_rects(xref)
            except Exception:
                continue
            for r in rects:
                if r.width < 60 or r.height < 60 or (r.width * r.height) < 0.02 * pw * ph:
                    continue
                try:
                    info = doc.extract_image(xref)
                except Exception:
                    info = None
                data, ext = None, None
                if (info and info.get("ext") in ("jpeg", "jpg", "png") and not info.get("smask")
                        and info.get("colorspace") in (1, 3) and info["width"] >= min_px
                        and info["height"] >= min_px):
                    data, ext = info["image"], "jpg" if info["ext"] in ("jpeg", "jpg") else "png"
                else:
                    try:
                        pix = page.get_pixmap(clip=r, dpi=150)
                        data, ext = pix.tobytes("jpeg", jpg_quality=85), "jpg"
                    except Exception:
                        continue
                name = f"img{len(files) + 1:04d}.{ext}"
                files[name] = data
                by_page[pno].append({"name": name, "y0": r.y0})
    return by_page, files


# --------------------------------------------------------------------------
# Capítulos
# --------------------------------------------------------------------------
def nrm(s):
    return re.sub(r"[^0-9a-záéíóúüñ]+", " ", s.lower()).strip()


HEAD_NUM = re.compile(r"^(cap[ií]tulo|chapter|parte|part|libro|book|secci[oó]n)?\s*([0-9]+|[ivxlcdm]+)\.?$", re.I)


def merge_number_headings(elements):
    out, i = [], 0
    while i < len(elements):
        e = elements[i]
        if (e["t"] == "h" and HEAD_NUM.match(e["text"].strip()) and i + 1 < len(elements)
                and elements[i + 1]["t"] == "h" and elements[i + 1]["page"] == e["page"]):
            nx = elements[i + 1]
            sep = ". " if e["text"].strip().rstrip(".").isdigit() else " — "
            nx = dict(nx)
            nx["text"] = e["text"].strip().rstrip(".") + sep + nx["text"]
            nx["lvl"] = min(e["lvl"], nx["lvl"])
            out.append(nx)
            i += 2
            continue
        out.append(e)
        i += 1
    return out


def plain(runs):
    return "".join(r[0] for r in runs).strip()


def apply_toc(elements, toc):
    """Marca como capítulos (lvl 1) los elementos que corresponden al índice del PDF."""
    entries = [(t.strip(), p - 1) for lvl, t, p in toc if lvl == min(x[0] for x in toc) and p > 0]
    if len(entries) < 2:
        return False
    for e in elements:
        if e["t"] == "h":
            e["lvl"] = max(e["lvl"], 2)
            e["chapter"] = False
    pos = 0
    matched = 0
    for title, page in entries:
        key = nrm(title)
        if not key:
            continue
        found = None
        for idx in range(pos, len(elements)):
            e = elements[idx]
            if e["page"] < page:
                continue
            if e["page"] > page + 1:
                break
            txt = nrm(e["text"] if e["t"] == "h" else plain(e["runs"]) if e["t"] in ("p", "li") else "")
            if txt and (txt == key or (len(key) > 6 and (txt.startswith(key) or key.startswith(txt)))
                        and len(txt) <= len(key) + 40):
                found = idx
                break
        if found is not None:
            e = elements[found]
            if e["t"] != "h":
                elements[found] = {"t": "h", "lvl": 1, "text": title, "page": e["page"], "chapter": True}
            else:
                e["lvl"], e["chapter"] = 1, True
                e["text"] = e["text"] if nrm(e["text"]) == key else title
            pos = found + 1
            matched += 1
        else:
            idx = next((i for i in range(pos, len(elements)) if elements[i]["page"] >= page), None)
            if idx is None:
                continue
            elements.insert(idx, {"t": "h", "lvl": 1, "text": title, "page": page, "chapter": True})
            pos = idx + 1
            matched += 1
    return matched >= 2


def _clean_head(t):
    t = re.sub(r"\d+", " ", t)
    t = re.sub(r"[^A-Za-zÀ-ÿ ,.'’&:;-]", " ", t)
    return re.sub(r"\s+", " ", t).strip(" .,;:-")


SMALL = {"a", "an", "and", "the", "of", "in", "on", "to", "for", "el", "la", "los", "las", "de", "del",
         "y", "en", "un", "una", "o", "u", "al"}


def _nice_title(t):
    if t.isupper() or t.islower():
        words = t.lower().split()
        words = [w if (i and w in SMALL) else w[:1].upper() + w[1:] for i, w in enumerate(words)]
        return " ".join(words)
    return t


def infer_chapters_from_heads(elements, heads, npages):
    """Libros escaneados sin títulos legibles: usa el título de capítulo de la cabecera corriente."""
    import difflib
    groups = []  # [rep, pages, raw]
    for pg in sorted(heads):
        c = _clean_head(heads[pg])
        if len(re.sub(r"\W", "", c)) < 5:
            continue
        for g in groups:
            if difflib.SequenceMatcher(None, g[0].lower(), c.lower()).ratio() >= 0.8:
                g[1].append(pg)
                break
        else:
            groups.append([c, [pg], c])
    if not groups:
        return 0
    groups = [g for g in groups if len(g[1]) < 0.3 * npages and len(g[1]) >= 2]
    if len(groups) < 3:
        return 0
    groups.sort(key=lambda g: g[1][0])
    text_pages = {e["page"] for e in elements if e["t"] in ("p", "li", "h")}
    starts = []
    for g in groups:
        first = g[1][0]
        # retroceder sobre páginas sin texto (láminas de apertura de capítulo)
        while first - 1 >= 0 and (first - 1) not in text_pages and (not starts or first - 1 > starts[-1][0]):
            first -= 1
        starts.append((first, _nice_title(g[2])))
    first_start = starts[0][0]
    for e in elements:
        if e["t"] == "h":
            if e["page"] < first_start:
                e["chapter"] = True
                e["lvl"] = 1
            else:
                e["chapter"] = False
                e["lvl"] = max(e["lvl"], 2)
    for pg, title in sorted(starts, reverse=True):
        idx = next((i for i, e in enumerate(elements) if e["page"] >= pg), None)
        if idx is not None:
            elements.insert(idx, {"t": "h", "lvl": 1, "text": title, "page": pg, "chapter": True})
    return len(starts)


def split_chapters(elements, book_title, chunk_pages):
    heads = [e for e in elements if e["t"] == "h"]
    explicit = [e for e in heads if e.get("chapter")]
    if explicit:
        chapter_level = 1
        is_break = lambda e: e["t"] == "h" and e.get("chapter")
    else:
        c1 = sum(1 for e in heads if e["lvl"] == 1)
        c2 = sum(1 for e in heads if e["lvl"] == 2)
        chapter_level = 2 if (c1 <= 2 and c2 >= 3) else 1
        is_break = lambda e: e["t"] == "h" and e["lvl"] <= chapter_level and (
            e["lvl"] == chapter_level or e["lvl"] == 1 and chapter_level == 1)
        if chapter_level == 2:
            # el título de portada (nivel 1) queda dentro del primer bloque
            is_break = lambda e: e["t"] == "h" and e["lvl"] == 2
    chapters, cur = [], {"title": None, "els": []}
    for e in elements:
        if is_break(e):
            if cur["els"] or cur["title"]:
                chapters.append(cur)
            cur = {"title": e["text"], "els": [e]}
        else:
            cur["els"].append(e)
    chapters.append(cur)
    if len(chapters) == 1 and chapters[0]["title"] is None:
        # sin títulos: trocear por páginas
        els = chapters[0]["els"]
        maxpage = max((e["page"] for e in els), default=0)
        if maxpage + 1 > chunk_pages:
            chapters = []
            groups = collections.OrderedDict()
            for e in els:
                groups.setdefault(e["page"] // chunk_pages, []).append(e)
            for k, g in groups.items():
                chapters.append({"title": f"{bt('part')} {k + 1}", "els": g})
        else:
            chapters[0]["title"] = book_title
    if chapters and chapters[0]["title"] is None:
        chapters[0]["title"] = bt("start")
    # capítulos vacíos fuera
    chapters = [c for c in chapters if any(e["t"] in ("p", "li", "img", "nota") or
                                           (e["t"] == "h" and e is not c["els"][0]) for e in c["els"])
                or len(c["els"]) > 1]
    return chapters


# --------------------------------------------------------------------------
# Formato revista científica: cada PDF es un artículo
# --------------------------------------------------------------------------
ABSTRACT_RE = re.compile(r"^\s*(abstract|summary|resumen|résumé|resumo|zusammenfassung|riassunto|sommario)"
                         r"(?=\W|$)[\s.:—–-]*", re.I)
KEYWORDS_RE = re.compile(r"^\s*(key\s*-?\s*words?|index terms|palabras\s+clave|mots[- ]cl[ée]s|"
                         r"schlüsselwörter|parole chiave|palavras-chave)(?=\W|$)[\s.:—–-]*", re.I)
REFS_RE = re.compile(r"^\s*(?:\d+\.?|[IVX]+\.)?\s*(references?(?: and notes| cited)?|bibliography|literature cited|"
                     r"works cited|cited literature|referencias(?: bibliográficas)?|bibliografía|bibliographie|"
                     r"literatur(?:verzeichnis)?|riferimenti bibliografici|bibliografia|referências)\s*:?\s*$", re.I)
REFS_HEAD_RE = re.compile(REFS_RE.pattern.replace(r"\s*:?\s*$", r"\b"), re.I)
JOURNAL_TEXT = ("p", "nota", "li")


def _etext(e):
    return e.get("text", "") if e["t"] == "h" else plain(e.get("runs", []))


def _strip_prefix(runs, nchars):
    """Quita los primeros 'nchars' caracteres de una lista de runs."""
    out = []
    for r in runs:
        r = list(r)
        if nchars > 0:
            cut = min(nchars, len(r[0]))
            r[0] = r[0][cut:]
            nchars -= cut
        if r[0]:
            out.append(r)
    if out:
        out[0][0] = out[0][0].lstrip()
    return out


JUNK_RE = re.compile(r"https?://|www\.|wayback machine|copyright|©|\bdoi\b|10\.\d{4,}/|\bissn\b|\.qxd|"
                     r"downloaded from|all rights reserved|sagepub|hosted at|published online|^home about", re.I)
DROP_RE = re.compile(r"^\s*the wayback machine\b", re.I)
SMALL_WORDS = {"a", "an", "the", "of", "to", "in", "on", "for", "with", "from", "as", "at", "is", "are", "or",
               "el", "la", "los", "las", "en", "para", "con", "una", "un", "le", "les", "du", "des", "der",
               "die", "das", "und", "sobre", "entre", "por"}
NAME_LINK = {"and", "&", "y", "e", "de", "del", "van", "von", "da", "der", "la", "le", "di", "dos"}


def _clean_title(s):
    s = re.sub(r"https?://\S+|www\.\S+", " ", s)
    s = re.sub(r"\[\d+\]|(?<=[a-z?!.])\d{1,2}$", "", s)        # llamadas a nota: "stories?[1]", "Circle1"
    s = re.sub(r"^\s*\d+\s*[.)]\s*(?=\D)", "", s)               # "2.THE GAME" -> "THE GAME"
    s = re.sub(r"\s+", " ", s).strip(" -–—:")
    if s.isupper() and len(s) > 12:
        ws = s.lower().split()
        s = " ".join(w if (k and w in SMALL_WORDS) else w[:1].upper() + w[1:] for k, w in enumerate(ws))
    return s


def _title_words(s):
    return {w for w in nrm(s).split() if len(w) > 2}


def _overlap(cand, ref):
    a, b = _title_words(cand), _title_words(ref)
    return len(a & b) / len(a) if a else 0.0


def _plain_name(s):
    s = re.sub(r"^\s*by\s+", "", s, flags=re.I)
    return re.sub(r"[\d*†‡§¶]+", "", s).strip(" ,")


def _looks_name(s):
    w = _plain_name(s).replace(",", " ").split()
    return (2 <= len(w) <= 10 and not JUNK_RE.search(s)
            and all(x[:1].isupper() or x.lower() in NAME_LINK for x in w)
            and not any(x.lower() in SMALL_WORDS - NAME_LINK for x in w))


def _is_subtitle(s):
    s = s.strip()
    if not s or JUNK_RE.search(s) or ABSTRACT_RE.match(s) or KEYWORDS_RE.match(s) or REFS_RE.match(s):
        return False
    if re.match(r"^(\d+(\.\d+)*\.?|[IVX]+\.)\s", s) or re.match(r"^(introduction|introducción)\b", s, re.I):
        return False
    if s[0] in "-–—:":
        return True
    w = s.split()
    return 3 <= len(w) <= 16 and any(x.lower() in SMALL_WORDS for x in w) and not _looks_name(s)


def make_article(d):
    els = [dict(e) for e in d["elements"] if e["t"] == "img" or not DROP_RE.match(_etext(e))]
    for e in els:
        e.pop("chapter", None)
    p0 = min((e.get("page", 0) for e in els), default=0)

    # 1. título: el candidato que más se parece al título de los metadatos o al nombre del archivo
    refs = [r for r in (d["meta_title"], os.path.splitext(os.path.basename(d["path"]))[0]) if r]
    cands = []
    for i, e in enumerate(els[:40]):
        if e["t"] == "h" and e.get("page", 0) <= p0 + 2:
            ct = _clean_title(e["text"])
            if len(ct) >= 3 and not JUNK_RE.search(ct) and not ABSTRACT_RE.match(ct) and not REFS_RE.match(ct) \
                    and not KEYWORDS_RE.match(ct):
                cands.append(i)
    ti, best = None, 0.0
    for i in cands:
        sc = max((_overlap(_clean_title(els[i]["text"]), r) for r in refs), default=0.0)
        if sc > best + 1e-9:
            ti, best = i, sc
    if best < 0.5:
        ti = None
        first_pg = [i for i in cands if els[i].get("page", 0) == els[cands[0]].get("page", 0)] if cands else []
        lvl1 = [i for i in first_pg if els[i]["lvl"] == 1]
        ti = (lvl1 or first_pg or [None])[0]

    if ti is None:
        title, tpage, before, after = (d["meta_title"] or d["title"]), p0, [], els
    else:
        title, tpage = _clean_title(els[ti]["text"]), els[ti].get("page", 0)
        before, after = els[:ti], els[ti + 1:]
        # título en dos líneas detectado como dos títulos seguidos
        xi = 1 if (len(after) > 1 and after[0]["t"] == "h" and _looks_name(after[0]["text"])
                   and after[1]["t"] == "h" and after[1]["lvl"] == els[ti]["lvl"]) else 0
        nx = after[xi] if after else None
        if nx and nx["t"] == "h" and nx.get("page") == tpage and not _looks_name(nx["text"]) \
                and not _is_subtitle(nx["text"]) and not ABSTRACT_RE.match(nx["text"]) \
                and not re.match(r"^(introduction|introducción|\d)", nx["text"].strip(), re.I) \
                and (nx["lvl"] == els[ti]["lvl"] or len(nx["text"].split()) <= 4) \
                and len(title) + len(nx["text"]) < 220:
            title += " " + _clean_title(after.pop(xi)["text"])
        # subtítulo: el siguiente título cercano que no es un nombre ni una sección
        for k in range(min(3, len(after))):
            e = after[k]
            if e.get("page", 0) != tpage:
                break
            if e["t"] == "h":
                if _is_subtitle(e["text"]):
                    sub = _clean_title(e["text"])
                    title = title.rstrip(" :") + (" " if title.endswith(("?", "!")) else ": ") + sub
                    del after[k]
                break
            if len(_etext(e).split()) > 15:
                break

    # 2. bloque de autores y afiliaciones, justo después del título
    header, j, words = [], 0, 0
    while j < len(after) and j < 12:
        e = after[j]
        tx = _etext(e)
        if e.get("page", 0) != tpage or ABSTRACT_RE.match(tx) or KEYWORDS_RE.match(tx):
            break
        if e["t"] == "h" and not _looks_name(tx):
            break
        if e["t"] not in JOURNAL_TEXT + ("h",):
            break
        n = len(tx.split())
        if n > 60 and j > 0:
            break
        words += n
        header.append(e)
        j += 1
    if words > 150:
        header, j = [], 0
    rest = after[j:]

    def runs_of(e):
        return e.get("runs") or [[e.get("text", ""), False, False, False]]
    ai = next((k for k, e in enumerate(header) if re.match(r"^\s*by\s+\S", _etext(e), re.I)), None)
    if ai is None:
        ai = next((k for k, e in enumerate(header) if e["t"] == "h" and _looks_name(_etext(e))), None)
    if ai is None:
        ai = next((k for k, e in enumerate(header) if _looks_name(_etext(e))), None)
    if ai is None:
        ai = next((k for k, e in enumerate(header) if not JUNK_RE.search(_etext(e))), None)
    by_ref = next((m.group(1) for r in refs for m in [re.search(
        r"\bby\s+([A-ZÁÉÍÓÚÑ][\w.'-]+(?:\s+[A-ZÁÉÍÓÚÑ][\w.'-]+){1,3})\s*$", r)] if m), None)
    if by_ref and (ai is None or not re.match(r"^\s*by\s", _etext(header[ai]), re.I)
                   and not _looks_name(_etext(header[ai]))):
        ai = None
    authors_clean, block = "", []
    if ai is not None:
        a_runs = [list(r) for r in runs_of(header[ai])]
        m = re.match(r"^\s*by\s+", plain(a_runs), re.I)
        if m:
            a_runs = _strip_prefix(a_runs, m.end())
        authors_clean = _plain_name("".join(r[0] for r in a_runs if not r[3]))
        block.append({"t": "authors", "runs": a_runs, "page": tpage})
    elif by_ref:
        authors_clean = by_ref
        block.append({"t": "authors", "runs": [[by_ref, False, False, False]], "page": tpage})
    elif d["author"] and d["author"].lower() not in ("administrator", "admin", "user", "owner"):
        authors_clean = d["author"]
        block.append({"t": "authors", "runs": [[d["author"], False, False, False]], "page": tpage})
    an = nrm(re.sub(r"\d", "", authors_clean))
    for k, e in enumerate(header):
        if k == ai or (an and nrm(re.sub(r"\d", "", _plain_name(_etext(e)))) == an):
            continue
        block.append({"t": "affil", "runs": runs_of(e), "page": e.get("page", 0)})
    # lo que había antes del título (cabecera de la revista, página de copyright...): letra pequeña
    if before:
        kind = "affil" if sum(len(_etext(e).split()) for e in before) <= 200 else "nota"
        block += [{"t": kind, "runs": runs_of(e), "page": e.get("page", 0)} for e in before
                  if e["t"] != "img" and _etext(e).strip()]

    # 3. título y autor repetidos al principio del texto (portadillas de la editorial)
    tn, cleaned, seen_body = nrm(title), [], False
    for k, e in enumerate(rest):
        tx = _etext(e)
        if ABSTRACT_RE.match(tx) or KEYWORDS_RE.match(tx) or re.match(r"^\W*(introduction|introducción)\b", tx, re.I) \
                or (e["t"] == "p" and len(tx.split()) > 40 and e.get("page", 0) > tpage):
            seen_body = True
        if not seen_body and k < 40 and e["t"] == "h":
            en = nrm(_clean_title(e["text"]))
            if (en and len(en.split()) >= 2 and en in tn) or (an and nrm(re.sub(r"\d", "", e["text"])) == an):
                continue
        cleaned.append(e)
    rest = cleaned

    # 4. resumen y palabras clave
    out, in_abs, kw_label = [], False, None
    for k, e in enumerate(rest):
        tx = _etext(e)
        early = k < 100
        if early and e["t"] in ("h",) + JOURNAL_TEXT and ABSTRACT_RE.match(tx) and len(tx.split()) <= 3:
            out.append({"t": "abs_h", "text": ABSTRACT_RE.match(tx).group(1).capitalize(), "page": e.get("page", 0)})
            in_abs = True
            continue
        if early and e["t"] in JOURNAL_TEXT and ABSTRACT_RE.match(tx) and len(tx.split()) > 12:
            m = ABSTRACT_RE.match(tx)
            out.append({"t": "abs_h", "text": m.group(1).capitalize(), "page": e.get("page", 0)})
            out.append({"t": "abstract", "runs": _strip_prefix(e["runs"], m.end()), "page": e.get("page", 0)})
            in_abs = True
            continue
        if early and e["t"] in ("h",) + JOURNAL_TEXT and KEYWORDS_RE.match(tx):
            m = KEYWORDS_RE.match(tx)
            label = m.group(1)[:1].upper() + m.group(1)[1:].lower()
            body_runs = _strip_prefix(runs_of(e), m.end()) if e["t"] != "h" else []
            in_abs = False
            if not plain(body_runs).strip():
                kw_label = label             # la lista viene en el párrafo siguiente
                continue
            out.append({"t": "keywords", "runs": [[label + ": ", True, False, False]] + body_runs,
                        "page": e.get("page", 0)})
            continue
        if kw_label and e["t"] in JOURNAL_TEXT:
            out.append({"t": "keywords", "runs": [[kw_label + ": ", True, False, False]] + runs_of(e),
                        "page": e.get("page", 0)})
            kw_label = None
            continue
        kw_label = None
        if in_abs and e["t"] == "p":
            out.append(dict(e, t="abstract"))
            continue
        if in_abs and e["t"] == "nota":
            out.append(e)
            continue
        in_abs = False
        out.append(e)
    rest = out

    # 5. referencias: todo lo que va tras el título "References" hasta el siguiente título
    in_refs = False
    for e in rest:
        tx = _etext(e)
        if e["t"] == "h":
            in_refs = bool(REFS_RE.match(tx) or (REFS_HEAD_RE.match(tx) and len(tx.split()) <= 4))
        elif e["t"] in JOURNAL_TEXT and len(tx.split()) <= 4 and REFS_RE.match(tx):
            pg = e.get("page", 0)
            e.clear()
            e.update({"t": "h", "lvl": 2, "text": tx.strip(), "page": pg})
            in_refs = True
        elif in_refs and e["t"] in JOURNAL_TEXT:
            e["t"] = "ref"
    for e in rest:
        if e["t"] == "h":
            e["lvl"] = max(2, min(e.get("lvl", 2), 3))

    head = [{"t": "h", "lvl": 1, "text": title, "page": tpage}]
    authors_line = re.sub(r"\s+", " ", authors_clean)
    return {"title": title, "els": head + block + rest, "authors_line": authors_line,
            "authors_meta": authors_clean}


def journal_cover(title, chapters):
    """Portada sencilla generada: título, número de artículos y la lista de títulos."""
    doc = fitz.open()
    W, H = 600, 900
    page = doc.new_page(width=W, height=H)

    def fit(s):
        return s.encode("latin-1", "replace").decode("latin-1")
    page.draw_rect(fitz.Rect(0, 0, W, 150), color=None, fill=(0.12, 0.22, 0.36))
    page.insert_textbox(fitz.Rect(40, 50, W - 40, 120),
                        fit(f"{len(chapters)} {bt('articles')}  ·  {datetime.date.today():%Y}"),
                        fontsize=16, fontname="tiro", color=(1, 1, 1), align=1)
    size = 40 if len(title) < 40 else 32 if len(title) < 80 else 24
    spare = page.insert_textbox(fitz.Rect(50, 200, W - 50, 470), fit(title), fontsize=size, fontname="tibo",
                                align=1, color=(0.1, 0.1, 0.1))
    ly = 470 - max(0, spare) + 30
    page.draw_line(fitz.Point(150, ly), fitz.Point(W - 150, ly), color=(0.12, 0.22, 0.36), width=1.5)
    y = ly + 35
    for ch in chapters[:9]:
        tt = ch["title"] if len(ch["title"]) < 95 else ch["title"][:92] + "..."
        r = fitz.Rect(70, y, W - 70, y + 44)
        page.insert_textbox(r, fit(tt), fontsize=11.5, fontname="tibo", align=1, color=(0.15, 0.15, 0.15))
        y += 30 if len(tt) < 60 else 44
        if ch.get("authors_line"):
            au = ch["authors_line"] if len(ch["authors_line"]) < 80 else ch["authors_line"][:77] + "..."
            page.insert_textbox(fitz.Rect(70, y - 8, W - 70, y + 14), fit(au), fontsize=9.5, fontname="tiit",
                                align=1, color=(0.35, 0.35, 0.35))
            y += 16
        if y > H - 60:
            break
    if len(chapters) > 9 and y <= H - 40:
        page.insert_textbox(fitz.Rect(70, y, W - 70, y + 20), "...", fontsize=12, fontname="tiro", align=1)
    pix = page.get_pixmap(dpi=144)
    return pix.tobytes("jpeg", jpg_quality=90), "jpg"


# --------------------------------------------------------------------------
# Escritura del EPUB
# --------------------------------------------------------------------------
CSS = """\
@charset "utf-8";
html { font-size: 100%; }
body { margin: 0 5%; line-height: 1.5; text-align: left; hyphens: auto; -webkit-hyphens: auto; }
p { margin: 0; text-indent: 1.4em; orphans: 2; widows: 2; }
h1 + p, h2 + p, h3 + p, p.first, img + p, ul + p, p.nota + p { text-indent: 0; }
h1, h2, h3 { text-align: left; line-height: 1.25; page-break-after: avoid; break-after: avoid; }
h1 { font-size: 1.6em; margin: 2.2em 0 1em; }
h2 { font-size: 1.3em; margin: 1.8em 0 0.8em; }
h3 { font-size: 1.1em; margin: 1.4em 0 0.6em; }
p.nota { font-size: 0.85em; text-indent: 0; margin: 0.3em 0; }
ul { margin: 0.6em 0; padding-left: 1.6em; }
li { margin: 0.2em 0; }
figure, .fig { margin: 1.2em 0; text-align: center; page-break-inside: avoid; }
img { max-width: 100%; height: auto; }
.cover { text-align: center; margin: 0; padding: 0; }
.cover img { max-width: 100%; max-height: 100%; height: auto; }
sup { font-size: 0.75em; line-height: 0; }
"""

JOURNAL_CSS = """\
@charset "utf-8";
html { font-size: 100%; }
body { margin: 0 4%; font-family: Georgia, "Times New Roman", serif; line-height: 1.45; text-align: justify;
       hyphens: auto; -webkit-hyphens: auto; }
p { margin: 0; text-indent: 1.2em; orphans: 2; widows: 2; }
h1 + p, h2 + p, h3 + p, p.first, img + p, ul + p, p.nota + p, p.keywords + p, .fig + p { text-indent: 0; }
h1, h2, h3 { line-height: 1.25; page-break-after: avoid; break-after: avoid; text-align: left; }
h1 { font-size: 1.45em; text-align: center; margin: 1.4em 0 0.7em; }
h2 { font-size: 1.1em; margin: 1.6em 0 0.5em; }
h3 { font-size: 1em; font-style: italic; margin: 1.2em 0 0.4em; }
p.authors { text-align: center; text-indent: 0; margin: 0.4em 0 0.2em; }
p.affil { text-align: center; text-indent: 0; font-size: 0.8em; font-style: italic; margin: 0.1em 0; }
p.abs-h { text-align: center; text-indent: 0; font-weight: bold; font-variant: small-caps;
          letter-spacing: 0.05em; margin: 1.5em 0 0.3em; }
p.abstract { text-indent: 0; font-size: 0.9em; margin: 0 6% 0.4em; }
p.keywords { text-indent: 0; font-size: 0.85em; margin: 0.6em 6% 1.5em; }
p.ref { text-indent: -1.5em; padding-left: 1.5em; font-size: 0.8em; margin: 0.15em 0; text-align: left; }
p.nota { font-size: 0.8em; text-indent: 0; margin: 0.3em 0; }
ul { margin: 0.6em 0; padding-left: 1.6em; }
li { margin: 0.2em 0; }
figure, .fig { margin: 1.2em 0; text-align: center; page-break-inside: avoid; }
img { max-width: 100%; height: auto; }
.cover { text-align: center; margin: 0; padding: 0; }
.cover img { max-width: 100%; max-height: 100%; height: auto; }
sup { font-size: 0.75em; line-height: 0; }
p.toc-title { text-indent: 0; font-weight: bold; margin: 0.9em 0 0; text-align: left; }
p.toc-auth { text-indent: 0; font-style: italic; font-size: 0.85em; margin: 0; text-align: left; }
p.toc-title a { text-decoration: none; color: inherit; }
"""


def runs_to_html(runs):
    # fusionar runs consecutivos con el mismo estilo
    merged = []
    for r in runs:
        if merged and merged[-1][1:] == r[1:]:
            merged[-1][0] += r[0]
        else:
            merged.append(list(r))
    out = []
    for t, b, i, sup in merged:
        t = re.sub(r"\s+", " ", t)
        t = html.escape(t, quote=False)
        if not t.strip():
            out.append(t)
            continue
        lead = t[: len(t) - len(t.lstrip())]
        trail = t[len(t.rstrip()):]
        core = t.strip()
        if sup:
            core = f"<sup>{core}</sup>"
        if i:
            core = f"<em>{core}</em>"
        if b:
            core = f"<strong>{core}</strong>"
        out.append(lead + core + trail)
    return "".join(out).strip()


def xhtml(title, body, lang):
    return (f'<?xml version="1.0" encoding="utf-8"?>\n<!DOCTYPE html>\n'
            f'<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops" '
            f'xml:lang="{lang}" lang="{lang}">\n<head>\n<meta charset="utf-8"/>\n'
            f'<title>{html.escape(title)}</title>\n'
            f'<link rel="stylesheet" type="text/css" href="style.css"/>\n</head>\n<body>\n{body}\n</body>\n</html>\n')


def chapter_html(ch, idx, lang, nav_sub):
    parts, ul = [], []
    hid = 0
    first_h = True

    def close_ul():
        if ul:
            parts.append("<ul>\n" + "\n".join(f"<li>{x}</li>" for x in ul) + "\n</ul>")
            ul.clear()

    for e in ch["els"]:
        t = e["t"]
        if t != "li":
            close_ul()
        if t == "h":
            hid += 1
            lvl = 1 if first_h else min(max(e["lvl"], 2), 3)
            first_h = False
            anchor = f"h{idx}_{hid}"
            txt = html.escape(re.sub(r"\s+", " ", e["text"]).strip())
            parts.append(f'<h{lvl} id="{anchor}">{txt}</h{lvl}>')
            if lvl == 2:
                nav_sub.append((anchor, re.sub(r"\s+", " ", e["text"]).strip()))
        elif t == "p":
            h = runs_to_html(e["runs"])
            if h:
                parts.append(f"<p>{h}</p>")
        elif t == "nota":
            h = runs_to_html(e["runs"])
            if h:
                parts.append(f'<p class="nota">{h}</p>')
        elif t == "li":
            h = runs_to_html(e["runs"])
            if h:
                ul.append(h)
        elif t == "img":
            parts.append(f'<div class="fig"><img src="images/{e["name"]}" alt=""/></div>')
        elif t in ("authors", "affil", "abstract", "keywords", "ref"):
            h = runs_to_html(e["runs"])
            if h:
                parts.append(f'<p class="{t}">{h}</p>')
        elif t == "abs_h":
            parts.append(f'<p class="abs-h">{html.escape(e["text"])}</p>')
    close_ul()
    # el primer título del capítulo: si no hay, ponerlo desde el título
    if not any(p.startswith("<h1") for p in parts):
        parts.insert(0, f'<h1>{html.escape(ch["title"])}</h1>')
    return xhtml(ch["title"], "\n".join(parts), lang)


def image_bytes_for_cover(path):
    data = open(path, "rb").read()
    if data[:3] == b"\xff\xd8\xff":
        return data, "jpg"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return data, "png"
    pix = fitz.Pixmap(path)
    if pix.alpha or pix.colorspace.n not in (1, 3):
        pix = fitz.Pixmap(fitz.csRGB, pix)
    return pix.tobytes("jpeg", jpg_quality=92), "jpg"


def write_epub(path, meta, chapters, images, cover, lang):
    uid = "urn:uuid:" + str(uuid.uuid4())
    now = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    files = {}
    per_ch = []      # (href, title, [(href, title)])
    for i, ch in enumerate(chapters, 1):
        sub = []
        files[f"OEBPS/ch{i:03d}.xhtml"] = chapter_html(ch, i, lang, sub)
        per_ch.append((f"ch{i:03d}.xhtml", ch["title"], [(f"ch{i:03d}.xhtml#{a}", t) for a, t in sub]))
    # libros unidos: cada PDF es una entrada del índice con sus capítulos dentro
    nav_items = []   # (href, title, [(href, title)])
    k = 0
    while k < len(chapters):
        g = chapters[k].get("group")
        j = k + 1
        while g is not None and j < len(chapters) and chapters[j].get("group") == g:
            j += 1
        if g is None:
            nav_items.append(per_ch[k])
        elif j - k == 1:
            nav_items.append((per_ch[k][0], g[1], per_ch[k][2]))
        else:
            nav_items.append((per_ch[k][0], g[1], [(h, tt) for h, tt, _s in per_ch[k:j]]))
        k = j
    files["OEBPS/style.css"] = JOURNAL_CSS if meta.get("journal") else CSS

    # nav (EPUB 3)
    def li(href, title, sub):
        s = f'<li><a href="{href}">{html.escape(title)}</a>'
        if sub:
            s += "\n<ol>" + "".join(f'<li><a href="{h}">{html.escape(t)}</a></li>' for h, t in sub) + "</ol>"
        return s + "</li>"
    nav_body = ('<nav epub:type="toc" id="toc"><h1>' + bt("toc") + '</h1>\n<ol>\n'
                + "\n".join(li(*n) for n in nav_items) + "\n</ol>\n</nav>")
    files["OEBPS/nav.xhtml"] = xhtml(bt("toc"), nav_body, lang)

    # NCX (compatibilidad)
    pts, order = [], 0
    for href, title, sub in nav_items:
        order += 1
        kids = ""
        for h2, t2 in sub:
            order += 1
            kids += (f'<navPoint id="n{order}" playOrder="{order}"><navLabel><text>{html.escape(t2)}</text>'
                     f'</navLabel><content src="{h2}"/></navPoint>')
        pts.append(f'<navPoint id="n{order - len(sub)}" playOrder="{order - len(sub)}"><navLabel><text>'
                   f'{html.escape(title)}</text></navLabel><content src="{href}"/>{kids}</navPoint>')
    files["OEBPS/toc.ncx"] = (
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<ncx xmlns="http://www.daisy.org/z3986/2005/ncx/" version="2005-1">\n'
        f'<head><meta name="dtb:uid" content="{uid}"/><meta name="dtb:depth" content="2"/>'
        '<meta name="dtb:totalPageCount" content="0"/><meta name="dtb:maxPageNumber" content="0"/></head>\n'
        f'<docTitle><text>{html.escape(meta["title"])}</text></docTitle>\n<navMap>\n' + "\n".join(pts) +
        "\n</navMap>\n</ncx>\n")

    manifest = ['<item id="ncx" href="toc.ncx" media-type="application/x-dtbncx+xml"/>',
                '<item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>',
                '<item id="css" href="style.css" media-type="text/css"/>']
    spine = []
    cover_meta = ""
    guide = ""
    if cover:
        cdata, cext = cover
        mt = "image/jpeg" if cext == "jpg" else "image/png"
        files[f"OEBPS/images/cover.{cext}"] = cdata
        files["OEBPS/cover.xhtml"] = xhtml(
            bt("cover"),
            f'<div class="cover" epub:type="cover"><img src="images/cover.{cext}" alt="{bt("cover")}"/></div>', lang)
        manifest.append(f'<item id="cover-image" href="images/cover.{cext}" media-type="{mt}" properties="cover-image"/>')
        manifest.append('<item id="cover" href="cover.xhtml" media-type="application/xhtml+xml"/>')
        spine.append('<itemref idref="cover"/>')
        cover_meta = '<meta name="cover" content="cover-image"/>'
        guide = '<guide><reference type="cover" title="' + bt("cover") + '" href="cover.xhtml"/></guide>'
    if meta.get("journal") and len(chapters) > 1:
        # sumario visible, como en una revista
        rows = []
        for i, ch in enumerate(chapters, 1):
            rows.append(f'<p class="toc-title"><a href="ch{i:03d}.xhtml">{html.escape(ch["title"])}</a></p>')
            if ch.get("authors_line"):
                rows.append(f'<p class="toc-auth">{html.escape(ch["authors_line"])}</p>')
        files["OEBPS/contents.xhtml"] = xhtml(bt("toc"), f'<h1>{bt("toc")}</h1>\n' + "\n".join(rows), lang)
        manifest.append('<item id="contents" href="contents.xhtml" media-type="application/xhtml+xml"/>')
        spine.append('<itemref idref="contents"/>')
    for i in range(1, len(chapters) + 1):
        manifest.append(f'<item id="ch{i:03d}" href="ch{i:03d}.xhtml" media-type="application/xhtml+xml"/>')
        spine.append(f'<itemref idref="ch{i:03d}"/>')
    for name, data in images.items():
        mt = "image/jpeg" if name.endswith(".jpg") else "image/png"
        files[f"OEBPS/images/{name}"] = data
        manifest.append(f'<item id="{name.split(".")[0]}" href="images/{name}" media-type="{mt}"/>')

    creator = f'<dc:creator>{html.escape(meta["author"])}</dc:creator>' if meta.get("author") else ""
    if meta.get("series"):
        cover_meta += (f'\n<meta property="belongs-to-collection" id="coll1">{html.escape(meta["series"])}</meta>'
                       '\n<meta refines="#coll1" property="collection-type">series</meta>'
                       f'\n<meta refines="#coll1" property="group-position">{meta["part"]}</meta>')
    files["OEBPS/content.opf"] = (
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="bookid" '
        f'xml:lang="{lang}">\n<metadata xmlns:dc="http://purl.org/dc/elements/1.1/">\n'
        f'<dc:identifier id="bookid">{uid}</dc:identifier>\n<dc:title>{html.escape(meta["title"])}</dc:title>\n'
        f'{creator}\n<dc:language>{lang}</dc:language>\n<meta property="dcterms:modified">{now}</meta>\n'
        f'{cover_meta}\n</metadata>\n<manifest>\n' + "\n".join(manifest) +
        '\n</manifest>\n<spine toc="ncx">\n' + "\n".join(spine) + f'\n</spine>\n{guide}\n</package>\n')
    files["META-INF/container.xml"] = (
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">\n'
        '<rootfiles><rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/>'
        '</rootfiles>\n</container>\n')

    with zipfile.ZipFile(path, "w") as z:
        z.writestr(zipfile.ZipInfo("mimetype"), "application/epub+zip", compress_type=zipfile.ZIP_STORED)
        for name, data in files.items():
            z.writestr(name, data, compress_type=zipfile.ZIP_DEFLATED)


# --------------------------------------------------------------------------
# División en partes (p. ej. para enviar por correo a Kindle)
# --------------------------------------------------------------------------
def _est_el(e, images):
    t = e["t"]
    if t == "img":
        return len(images.get(e["name"], b""))
    if t == "h":
        return 0.5 * len(e["text"]) + 40
    return 0.5 * len(plain(e["runs"])) + 25


def _chapter_images(ch):
    return [e["name"] for e in ch["els"] if e["t"] == "img"]


def plan_parts(chapters, images, cover_bytes, budget):
    """Reparte los capítulos en grupos que quepan en `budget` bytes (estimación)."""
    base = cover_bytes + 9000
    room = max(budget - base, 15_000)
    pieces = []
    for ch in chapters:
        total = sum(_est_el(e, images) for e in ch["els"])
        if total <= room:
            pieces.append(ch)
            continue
        cur, acc, k = [], 0, 1
        for e in ch["els"]:
            c = _est_el(e, images)
            if cur and acc + c > room:
                pieces.append({"title": ch["title"] if k == 1 else f"{ch['title']} ({bt('cont')} {k})", "els": cur})
                cur, acc, k = [], 0, k + 1
            cur.append(e)
            acc += c
        if cur:
            pieces.append({"title": ch["title"] if k == 1 else f"{ch['title']} ({bt('cont')} {k})", "els": cur})
    parts, cur, acc = [], [], 0
    for pc in pieces:
        c = sum(_est_el(e, images) for e in pc["els"])
        if cur and acc + c > room:
            parts.append(cur)
            cur, acc = [], 0
        cur.append(pc)
        acc += c
    if cur:
        parts.append(cur)
    return parts


def write_in_parts(out, meta, chapters, images, cover, lang, limit_mb):
    limit = int(limit_mb * 1024 * 1024)
    cover_bytes = len(cover[0]) if cover else 0
    stem = os.path.splitext(out)[0]
    factor = 0.92
    for attempt in range(5):
        parts = plan_parts(chapters, images, cover_bytes, int(limit * factor))
        n = len(parts)
        paths = []
        if n == 1:
            write_epub(out, meta, parts[0], images, cover, lang)
            paths = [out]
        else:
            for i, pcs in enumerate(parts, 1):
                names = {nm for ch in pcs for nm in _chapter_images(ch)}
                m = dict(meta, title=f"{meta['title']} - {bt('part')} {i} {bt('of')} {n}", series=meta["title"], part=i)
                path = f"{stem} - {bt('part')} {i} {bt('of')} {n}.epub"
                write_epub(path, m, pcs, {k: v for k, v in images.items() if k in names}, cover, lang)
                paths.append(path)
        sizes = [os.path.getsize(p) for p in paths]
        if max(sizes) <= limit or attempt == 4:
            # borrar restos de intentos anteriores con otro número de partes
            return paths, sizes
        for p in paths:
            os.remove(p)
        factor *= 0.85
    return paths, sizes


# --------------------------------------------------------------------------
# Principal
# --------------------------------------------------------------------------
def parse_pages(spec, n):
    out = set()
    for part in (spec or "").replace(" ", "").split(","):
        if not part:
            continue
        a, _, b = part.partition("-")
        try:
            lo, hi = int(a), int(b or a)
        except ValueError:
            sys.exit(t("err_skip", spec=spec))
        out.update(range(max(lo, 1) - 1, min(hi, n)))
    return out


def epub_input_to_mobi(args):
    import epub2mobi
    log(t("epub_in", name=os.path.basename(args.input)))
    out = os.path.splitext(args.output or args.input)[0] + ".mobi"
    try:
        epub2mobi.epub_to_mobi(args.input, out, title=args.title, author=args.author)
    except (zipfile.BadZipFile, KeyError, StopIteration, ET_ParseError) as e:
        sys.exit(t("err_epub", msg=f"{type(e).__name__}: {e}"[:200]))
    log(t("mobi_done", out=out, mb=os.path.getsize(out) / 1048576))
    return out


def read_pdf(args, path, cover_mode="args", title=None, author=None, skip_spec=""):
    """Lee un PDF y devuelve su estructura: elementos, imágenes, portada y metadatos.
    cover_mode: 'args' = según las opciones de portada; 'none' = sin portada."""
    doc = fitz.open(path)
    if doc.needs_pass:
        sys.exit(t("err_pass"))
    n = len(doc)
    log(t("reading", name=os.path.basename(path), n=n))
    md = doc.metadata or {}
    mt = re.sub(r"\.pdf$", "", (md.get("title") or "").strip(), flags=re.I)
    if re.search(r"libgen|z-lib|\.pdf|\.qxd|\.docx?|\.indd|microsoft word|untitled|^title$|\.\.", mt, re.I) \
            or len(re.findall(r"\b[^\W\d_]{3,}\b", mt)) < 2:
        mt = ""     # metadatos de maquetación, no un título
    title = title or mt or os.path.splitext(os.path.basename(path))[0]
    md_author = (md.get("author") or "").strip()
    if re.fullmatch(r"(?i)administrator|admin|user|owner|unknown|author|autor|usuario|[\W\d_]*", md_author):
        md_author = ""
    author = author if author is not None else md_author

    # ---- portada
    cover = None
    skip_cover_page = None
    if cover_mode == "args":
        if args.cover:
            cover = image_bytes_for_cover(args.cover)
        elif not args.no_cover:
            cp = (args.cover_page or 1) - 1
            if not 0 <= cp < n:
                sys.exit(t("err_coverpage", n=n))
            pix = doc[cp].get_pixmap(dpi=150)
            cover = (pix.tobytes("jpeg", jpg_quality=90), "jpg")
            if len(doc[cp].get_text().split()) < 80:
                skip_cover_page = cp   # la página de portada no se repite como texto

    args.skip_set = parse_pages(skip_spec, n)
    if skip_cover_page is not None and not args.cover:
        args.skip_set.add(skip_cover_page)
    pages, ocr_pages, image_pages = extract_all(doc, args)
    for i in args.skip_set:
        pages[i] = []
        image_pages.pop(i, None)

    # ---- imágenes
    images_by_page, image_files = ({}, {})
    if not args.no_images:
        images_by_page, image_files = extract_images(doc, ocr_pages, None)
        for i in args.skip_set:
            images_by_page.pop(i, None)
        for i, data in sorted(image_pages.items()):
            name = f"pagina{i + 1:04d}.jpg"
            image_files[name] = data
            images_by_page.setdefault(i, []).append({"name": name, "y0": 0})

    # ---- limpieza y estructura
    for i in range(n):
        pages[i] = reading_order(pages[i], doc[i].rect.width)
    heads = {}
    removed = strip_headers_footers(pages, keep=args.keep_headers, heads=heads)
    body = body_sizes(pages)
    if not body:
        sys.exit(t("err_notext"))
    for i in range(n):
        pages[i] = merge_dropcaps(pages[i], body)
    col_ref = compute_column_refs(pages)
    detect_headings([l for lines in pages for l in lines], body, col_ref)
    pitch = typical_pitch(pages)

    tot = sum(len(r[0]) for lines in pages for l in lines for r in l.runs) or 1
    bold_share = sum(len(r[0]) for lines in pages for l in lines for r in l.runs if r[1]) / tot
    ital_share = sum(len(r[0]) for lines in pages for l in lines for r in l.runs if r[2]) / tot

    elements = build_elements(pages, body, col_ref, pitch, images_by_page,
                              kill_bold=bold_share > 0.6, kill_ital=ital_share > 0.6)
    elements = merge_number_headings(elements)

    toc = doc.get_toc(simple=True)
    used_toc = False
    if toc and not args.ignore_toc:
        used_toc = apply_toc(elements, toc)
    inferred = 0
    if not used_toc and not args.ignore_toc and sum(1 for e in elements if e["t"] == "h" and e["lvl"] == 1) <= 6:
        inferred = infer_chapters_from_heads(elements, heads, n)
    return {"path": path, "title": title, "meta_title": mt, "author": author, "cover": cover,
            "elements": elements, "images": image_files, "used_toc": used_toc, "inferred": inferred,
            "removed": removed, "ocr_pages": ocr_pages, "pages": n}


GENERIC_DIRS = {"downloads", "descargas", "desktop", "escritorio", "documents", "documentos", "temp", "tmp"}


def collection_title(inputs, docs):
    """Título por defecto de un libro hecho con varios PDF: el nombre de su carpeta."""
    dirs = {os.path.dirname(os.path.abspath(p)) for p in inputs}
    if len(dirs) == 1:
        name = os.path.basename(dirs.pop())
        if name and name.lower() not in GENERIC_DIRS and not re.fullmatch(r"[A-Za-z]:?", name):
            return name
    return f"{docs[0]['title']} (+{len(docs) - 1})"


def join_authors(names):
    out = []
    for nm in names:
        for a in re.split(r"\s*;\s*|\s+and\s+|\s+y\s+", nm or ""):
            a = a.strip(" ,")
            if a and a.lower() not in (x.lower() for x in out):
                out.append(a)
    if len(out) > 3:
        return ", ".join(out[:3]) + " et al."
    return ", ".join(out)


def safe_filename(s):
    s = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', " ", s)
    s = re.sub(r"\s+", " ", s).strip(" .")
    return s[:120] or "libro"


def finish_book(args, out, title, author, chapters, image_files, cover, lang, how, removed, ocr_count,
                journal=False):
    fmt = getattr(args, "format", None) or "epub"
    meta = {"title": title, "author": author, "journal": journal}
    if args.split_mb and args.split_mb > 0:
        outs, sizes = write_in_parts(out, meta, chapters, image_files, cover, lang, args.split_mb)
        out = outs[0]
    else:
        write_epub(out, meta, chapters, image_files, cover, lang)
        outs, sizes = [out], [os.path.getsize(out)]
    mobis = []
    if fmt in ("mobi", "both"):
        import epub2mobi
        for pth in outs:
            mobis.append(epub2mobi.epub_to_mobi(pth, os.path.splitext(pth)[0] + ".mobi"))
        if fmt == "mobi":       # solo MOBI: el EPUB era un paso intermedio
            for pth in outs:
                os.remove(pth)
            outs, sizes, mobis = mobis, [os.path.getsize(m) for m in mobis], []
            out = outs[0]

    words = sum(len(plain(e["runs"]).split()) for ch in chapters for e in ch["els"] if "runs" in e)
    if len(outs) > 1:
        log(t("done_parts", n=len(outs), mb=args.split_mb))
        for pth, sz in zip(outs, sizes):
            log(f"  {os.path.basename(pth)}  ({sz / 1048576:.2f} MB)")
    else:
        log(t("done_one", out=out, mb=sizes[0] / 1048576))
    log(t("title_line", title=title) + (t("author_part", author=author) if author else ""))
    log(t("chap_line", n=len(chapters), how=how, words=words, imgs=len(image_files), removed=removed))
    for m in mobis:
        log(t("mobi_done", out=m, mb=os.path.getsize(m) / 1048576))
    if ocr_count:
        log(t("ocr_done", n=ocr_count))
    return out


def convert(args):
    inputs = list(getattr(args, "inputs", None) or [args.input])
    args.input = inputs[0]
    if len(inputs) == 1 and args.input.lower().endswith(".epub"):
        return epub_input_to_mobi(args)
    journal = bool(getattr(args, "journal", False))
    single = len(inputs) == 1
    args.ocr_lang = args.ocr_lang or ("spa" if UI_LANG == "es" else "eng")
    lang = args.lang or LANG_MAP.get(args.ocr_lang.split("+")[0], "es")
    set_book_lang(lang)

    docs = []
    for k, path in enumerate(inputs, 1):
        if single:
            d = read_pdf(args, path, "none" if journal else "args",
                         None if journal else args.title, None if journal else args.author, args.skip_pages)
        else:
            d = read_pdf(args, path, "args" if (k == 1 and not journal) else "none")
            # nombres de imagen únicos entre los distintos PDF
            ren = {nm: f"d{k:02d}_{nm}" for nm in d["images"]}
            d["images"] = {ren[nm]: data for nm, data in d["images"].items()}
            for e in d["elements"]:
                if e["t"] == "img":
                    e["name"] = ren.get(e["name"], e["name"])
        docs.append(d)

    image_files = {nm: data for d in docs for nm, data in d["images"].items()}
    removed = sum(d["removed"] for d in docs)
    ocr_count = sum(len(d["ocr_pages"]) for d in docs)

    if journal:
        chapters = [make_article(d) for d in docs]
        title = args.title or (chapters[0]["title"] if single else collection_title(inputs, docs))
        author = args.author or (chapters[0]["authors_meta"] if single else bt("various"))
        if args.cover:
            cover = image_bytes_for_cover(args.cover)
        elif args.no_cover:
            cover = None
        else:
            cover = journal_cover(title, chapters)
        how = t("how_journal", n=len(chapters))
    else:
        chapters = []
        for k, d in enumerate(docs):
            chs = split_chapters(d["elements"], d["title"], args.chunk_pages)
            if not single:
                if not d["meta_title"]:     # sin título en los metadatos: el de la primera página
                    d["title"] = make_article(d)["title"] or d["title"]
                if chs and chs[0]["title"] in (bt("start"), os.path.splitext(os.path.basename(d["path"]))[0]):
                    chs[0]["title"] = d["title"]
                for c in chs:
                    c["group"] = (k, d["title"])
            chapters += chs
        if single:
            d = docs[0]
            title, author = d["title"], d["author"]
            how = t("how_toc" if d["used_toc"] else "how_heads" if d["inferred"] else "how_titles")
        else:
            title = args.title or collection_title(inputs, docs)
            authors = {join_authors([d["author"]]) for d in docs} - {""}
            author = args.author or (authors.pop() if len(authors) == 1 else bt("various"))
            how = t("how_merge", n=len(docs))
        cover = docs[0]["cover"]
    if not chapters:
        sys.exit(t("err_nocontent"))

    if args.output:
        out = args.output
    elif single:
        out = os.path.splitext(args.input)[0] + ".epub"
    else:
        folder = getattr(args, "out_dir", None) or os.path.dirname(os.path.abspath(args.input))
        os.makedirs(folder, exist_ok=True)
        out = os.path.join(folder, safe_filename(title) + ".epub")
    return finish_book(args, out, title, author, chapters, image_files, cover, lang, how, removed,
                       ocr_count, journal=journal)


def main():
    pre = argparse.ArgumentParser(add_help=False)
    pre.add_argument("--ui-lang")
    known, _ = pre.parse_known_args()
    if known.ui_lang:
        set_ui_lang(known.ui_lang)
    ap = argparse.ArgumentParser(description=t("desc"), formatter_class=argparse.ArgumentDefaultsHelpFormatter)
    ap.add_argument("input", nargs="+", help=t("h_input"))
    ap.add_argument("-o", "--output", help=t("h_output"))
    ap.add_argument("--ui-lang", choices=["es", "en"], help=t("h_uilang"))
    ap.add_argument("--format", choices=["epub", "mobi", "both"], default="epub", help=t("h_format"))
    ap.add_argument("--merge", action="store_true", help=t("h_merge"))
    ap.add_argument("--journal", action="store_true", help=t("h_journal"))
    g = ap.add_argument_group(t("g_meta"))
    g.add_argument("--title", help=t("h_title"))
    g.add_argument("--author", help=t("h_author"))
    g.add_argument("--lang", help=t("h_lang"))
    g.add_argument("--cover", help=t("h_cover"))
    g.add_argument("--cover-page", type=int, help=t("h_coverpage"))
    g.add_argument("--no-cover", action="store_true", help=t("h_nocover"))
    o = ap.add_argument_group(t("g_ocr"))
    o.add_argument("--ocr", choices=["off", "auto", "force"], default="auto", help=t("h_ocr"))
    o.add_argument("--ocr-lang", default=None, help=t("h_ocrlang") + " (default: spa/eng)")
    o.add_argument("--ocr-dpi", type=int, default=300, help=t("h_ocrdpi"))
    o.add_argument("--ocr-psm", type=int, default=3, help=t("h_ocrpsm"))
    o.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 2) - 1), help=t("h_jobs"))
    s = ap.add_argument_group(t("g_struct"))
    s.add_argument("--split-mb", type=float, default=0, help=t("h_split"))
    s.add_argument("--no-images", action="store_true", help=t("h_noimages"))
    s.add_argument("--image-pages", choices=["off", "auto", "all"], default="auto", help=t("h_imgpages"))
    s.add_argument("--skip-pages", default="", help=t("h_skip"))
    s.add_argument("--keep-headers", action="store_true", help=t("h_keephead"))
    s.add_argument("--ignore-toc", action="store_true", help=t("h_ignoretoc"))
    s.add_argument("--chunk-pages", type=int, default=25, help=t("h_chunk"))
    ap.add_argument("--version", action="version", version=f"pdf2epub {VERSION}")
    args = ap.parse_args()
    for f in args.input:
        if not os.path.isfile(f):
            sys.exit(t("err_nofile", f=f))
    pdfs = [f for f in args.input if f.lower().endswith(".pdf")]
    if len(pdfs) > 1 and (args.merge or args.journal):
        others = [f for f in args.input if f not in pdfs]
        jobs = [dict(inputs=pdfs)] + [dict(inputs=[f], output=None) for f in others]
    elif len(args.input) > 1:
        jobs = [dict(inputs=[f], output=None) for f in args.input]
    else:
        jobs = [dict(inputs=args.input)]
    failed = 0
    for j in jobs:
        a = argparse.Namespace(**vars(args))
        a.inputs = j["inputs"]
        a.input = a.inputs[0]
        if "output" in j:
            a.output = j["output"]
        try:
            convert(a)
        except SystemExit as e:
            if len(jobs) == 1:
                raise
            failed += 1
            log(e.code if isinstance(e.code, str) else f"ERROR ({e.code})")
    if failed:
        sys.exit(1)


if __name__ == "__main__":
    main()
