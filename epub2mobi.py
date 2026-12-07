#!/usr/bin/env python3
"""
epub2mobi - convierte un EPUB en MOBI (formato Mobipocket clásico).

El MOBI se puede copiar por USB a cualquier Kindle (carpeta "documents").
Formato sencillo: negrita, cursiva, títulos, listas, imágenes, portada e índice;
el CSS "avanzado" del EPUB se pierde.

Uso:  python epub2mobi.py libro.epub [salida.mobi]
"""
import html
import os
import posixpath
import re
import struct
import sys
import time
import uuid
import zipfile
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from urllib.parse import unquote, urlsplit

try:
    import pymupdf as fitz
except ImportError:  # versiones antiguas
    try:
        import fitz
    except ImportError:
        fitz = None

RECORD_SIZE = 4096
MAX_IMAGE_BYTES = 127 * 1024        # límite clásico de los Kindle para imágenes MOBI
MAX_IMAGE_SIDE = 1600
LOCALES = {"en": 0x09, "es": 0x0A, "fr": 0x0C, "de": 0x07, "it": 0x10, "pt": 0x16,
           "nl": 0x13, "ca": 0x03, "ru": 0x19, "pl": 0x15}
TOC_TITLE = {"es": "Índice", "ca": "Índex", "fr": "Table des matières", "de": "Inhalt",
             "it": "Indice", "pt": "Índice"}


def _local(tag):
    return tag.rsplit("}", 1)[-1] if isinstance(tag, str) else ""


def _join(base_file, href):
    """Ruta dentro del zip de 'href' visto desde 'base_file'. Devuelve (ruta, fragmento)."""
    u = urlsplit(href)
    if u.scheme or u.netloc:
        return None, None
    path = unquote(u.path)
    if path:
        path = posixpath.normpath(posixpath.join(posixpath.dirname(base_file), path))
    else:
        path = base_file
    return path, unquote(u.fragment)


# --------------------------------------------------------------------------
# Lectura del EPUB
# --------------------------------------------------------------------------
class Epub:
    def __init__(self, path):
        self.z = zipfile.ZipFile(path)
        self.names = set(self.z.namelist())
        cont = ET.fromstring(self.z.read("META-INF/container.xml"))
        self.opf_path = next(e.get("full-path") for e in cont.iter() if _local(e.tag) == "rootfile")
        opf = ET.fromstring(self.z.read(self.opf_path))
        self.title, self.authors, self.language = None, [], None
        self.manifest = {}            # id -> (ruta, media-type, properties)
        cover_id = None
        self.spine, ncx_id = [], None
        for e in opf.iter():
            ln = _local(e.tag)
            txt = (e.text or "").strip()
            if ln == "title" and not self.title and txt:
                self.title = txt
            elif ln == "creator" and txt:
                self.authors.append(txt)
            elif ln == "language" and not self.language and txt:
                self.language = txt
            elif ln == "meta" and e.get("name") == "cover":
                cover_id = e.get("content")
            elif ln == "item":
                p, _ = _join(self.opf_path, e.get("href", ""))
                self.manifest[e.get("id")] = (p, e.get("media-type", ""), e.get("properties", "") or "")
            elif ln == "spine":
                ncx_id = e.get("toc")
            elif ln == "itemref" and e.get("linear", "yes") != "no":
                self.spine.append(e.get("idref"))
        self.cover = None
        for _id, (p, mt, props) in self.manifest.items():
            if "cover-image" in props.split():
                self.cover = p
        if not self.cover and cover_id in self.manifest:
            self.cover = self.manifest[cover_id][0]
        self.nav = next((p for p, mt, props in self.manifest.values() if "nav" in props.split()), None)
        self.ncx = self.manifest.get(ncx_id, (None,))[0] if ncx_id else None
        if not self.ncx:
            self.ncx = next((p for p, mt, _ in self.manifest.values() if mt == "application/x-dtbncx+xml"), None)

    def read(self, path):
        if path in self.names:
            return self.z.read(path)
        return None

    def spine_docs(self):
        out = []
        for idref in self.spine:
            p, mt, props = self.manifest.get(idref, (None, "", ""))
            if p and ("html" in mt or p.lower().endswith((".xhtml", ".html", ".htm"))) and p != self.nav:
                out.append(p)
        return out

    def toc(self):
        """Lista de (nivel, título, ruta, fragmento)."""
        items = []
        if self.ncx and self.read(self.ncx):
            try:
                root = ET.fromstring(self.read(self.ncx))

                def walk(el, depth):
                    for np_ in el:
                        if _local(np_.tag) != "navPoint":
                            continue
                        label = "".join(t for x in np_.iter() if _local(x.tag) == "text" for t in [x.text or ""])
                        src = next((x.get("src") for x in np_ if _local(x.tag) == "content"), None)
                        if src:
                            p, f = _join(self.ncx, src)
                            if p:
                                items.append((depth, re.sub(r"\s+", " ", label).strip(), p, f))
                        walk(np_, depth + 1)
                nm = next((x for x in root.iter() if _local(x.tag) == "navMap"), None)
                if nm is not None:
                    walk(nm, 0)
            except ET.ParseError:
                items = []
        if not items and self.nav and self.read(self.nav):
            items = _NavParser(self.nav).run(self.read(self.nav).decode("utf-8", "replace"))
        return [i for i in items if i[1]]

    def css_classes(self):
        """Clases CSS sencillas -> propiedades que MOBI entiende (alineación, cursiva, negrita, tamaño)."""
        css = []
        for p, mt, _ in self.manifest.values():
            if mt == "text/css" and self.read(p):
                css.append(self.read(p).decode("utf-8", "replace"))
        props = {}
        text = re.sub(r"/\*.*?\*/", "", "\n".join(css), flags=re.S)
        for sel, body in re.findall(r"([^{}@]+)\{([^}]*)\}", text):
            decl = dict((k.strip().lower(), v.strip().lower()) for k, _, v in
                        (d.partition(":") for d in body.split(";")) if k.strip())
            pr = {}
            if decl.get("text-align") in ("center", "right", "justify"):
                pr["align"] = decl["text-align"]
            if decl.get("font-style") == "italic":
                pr["i"] = True
            if decl.get("font-weight") in ("bold", "bolder", "700", "800", "900"):
                pr["b"] = True
            fs = decl.get("font-size", "")
            m = re.match(r"([\d.]+)(em|%)", fs)
            if m:
                v = float(m.group(1)) / (100 if m.group(2) == "%" else 1)
                if v < 0.92:
                    pr["small"] = True
            if not pr:
                continue
            for s in sel.split(","):
                m = re.fullmatch(r"\s*[a-zA-Z0-9]*\.([\w-]+)\s*", s)
                if m:
                    props.setdefault(m.group(1), {}).update(pr)
        return props


class _NavParser(HTMLParser):
    def __init__(self, base):
        super().__init__(convert_charrefs=True)
        self.base, self.items, self.depth = base, [], -1
        self.in_toc, self.nav_depth, self.href, self.text = False, 0, None, []

    def run(self, data):
        self.feed(data)
        return self.items

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "nav":
            self.nav_depth += 1
            if "toc" in (a.get("epub:type") or "") or (not self.items and a.get("id") == "toc"):
                self.in_toc = True
        elif self.in_toc and tag == "ol":
            self.depth += 1
        elif self.in_toc and tag == "a" and a.get("href"):
            self.href, self.text = a["href"], []

    def handle_endtag(self, tag):
        if tag == "nav":
            self.in_toc = False
        elif self.in_toc and tag == "ol":
            self.depth -= 1
        elif tag == "a" and self.href is not None:
            p, f = _join(self.base, self.href)
            if p:
                self.items.append((max(self.depth, 0), re.sub(r"\s+", " ", "".join(self.text)).strip(), p, f))
            self.href = None

    def handle_data(self, data):
        if self.href is not None:
            self.text.append(data)


# --------------------------------------------------------------------------
# Imágenes
# --------------------------------------------------------------------------
def to_kindle_image(data, max_bytes=MAX_IMAGE_BYTES, max_side=MAX_IMAGE_SIDE):
    """JPEG (o GIF) apto para MOBI. Devuelve bytes o None si no se puede leer."""
    is_jpeg, is_gif = data[:3] == b"\xff\xd8\xff", data[:6] in (b"GIF87a", b"GIF89a")
    if fitz is None:
        return data if (is_jpeg or is_gif) else None
    try:
        pix = fitz.Pixmap(data)
    except Exception:  # noqa: BLE001
        return data if (is_jpeg or is_gif) else None
    if is_gif and len(data) <= max_bytes:
        return data
    if is_jpeg and len(data) <= max_bytes and max(pix.width, pix.height) <= max_side and pix.n in (1, 3):
        return data
    if pix.alpha:
        pix = fitz.Pixmap(pix, 0)
    if pix.colorspace is None or pix.colorspace.n not in (1, 3):
        pix = fitz.Pixmap(fitz.csRGB, pix)
    side = max(pix.width, pix.height)
    if side > max_side:
        k = max_side / side
        pix = fitz.Pixmap(pix, max(1, int(pix.width * k)), max(1, int(pix.height * k)), None)
    out = None
    for _ in range(8):
        for q in (85, 75, 65, 55):
            out = pix.tobytes("jpeg", jpg_quality=q)
            if len(out) <= max_bytes:
                return out
        pix = fitz.Pixmap(pix, max(1, int(pix.width * 0.8)), max(1, int(pix.height * 0.8)), None)
    return out


# --------------------------------------------------------------------------
# HTML del EPUB -> HTML de MOBI
# --------------------------------------------------------------------------
BLOCK_SAME = {"p", "h1", "h2", "h3", "h4", "h5", "h6", "blockquote", "ul", "ol", "li", "table", "tr",
              "td", "th", "pre", "dl", "dt", "dd", "center", "caption"}
BLOCK_DIV = {"div", "section", "article", "aside", "header", "footer", "figure", "figcaption", "nav",
             "main", "body"}
INLINE_MAP = {"b": "b", "strong": "b", "i": "i", "em": "i", "cite": "i", "dfn": "i", "var": "i",
              "u": "u", "ins": "u", "s": "strike", "strike": "strike", "del": "strike",
              "sup": "sup", "sub": "sub", "big": "big", "code": "tt", "tt": "tt", "kbd": "tt", "samp": "tt"}
SKIP = {"head", "script", "style", "title", "template", "noscript"}
VOID = {"br", "hr", "img", "meta", "link", "input", "col", "area", "base", "wbr", "source", "image"}
ALIGNABLE = {"p", "div", "h1", "h2", "h3", "h4", "h5", "h6", "td", "th", "blockquote", "center"}
FILEPOS = "0000000000"


class MobiBuilder(HTMLParser):
    def __init__(self, epub, classes, image_index):
        super().__init__(convert_charrefs=True)
        self.epub, self.classes, self.image_index = epub, classes, image_index
        self.buf = bytearray()
        self.anchors = {}             # "ruta#id" o "ruta" -> posición
        self.links = []               # (posición del número, ruta, fragmento)
        self.doc = None
        self.stack = []               # (tag original, texto de cierre)
        self.skip = 0
        self.svg = 0
        self.pre = 0
        self.last_block = True

    def w(self, s):
        self.buf += s.encode("utf-8")

    def filepos_link(self, path, frag):
        self.w("<a filepos=")
        self.links.append((len(self.buf), path, frag))
        self.w(FILEPOS + ">")

    def add_doc(self, path, data):
        self.doc = path
        self.anchors.setdefault(path, len(self.buf))
        self.stack, self.skip, self.svg, self.pre = [], 0, 0, 0
        text = data.decode("utf-8", "replace")
        text = re.sub(r"<\?xml[^>]*\?>|<!DOCTYPE[^>]*>", "", text, flags=re.I)
        self.feed(text)
        self.close()
        self.reset()
        while self.stack:
            self.w(self.stack.pop()[1])

    # -- etiquetas
    def handle_starttag(self, tag, attrs):
        self._start(tag, dict(attrs), void=tag in VOID)

    def handle_startendtag(self, tag, attrs):
        self._start(tag, dict(attrs), void=True)

    def _start(self, tag, a, void):
        tag = tag.lower()
        if self.skip:
            if tag in SKIP and not void:
                self.skip += 1
            return
        if tag in SKIP:
            if not void:
                self.skip = 1
            return
        if tag == "svg":
            if not void:
                self.svg += 1
            return
        ident = a.get("id") or (a.get("name") if tag == "a" else None)
        if ident:
            self.anchors.setdefault(f"{self.doc}#{ident}", len(self.buf))
        if self.svg and tag != "image":
            return
        if tag in ("img", "image"):
            src = a.get("src") or a.get("xlink:href") or a.get("href")
            if src:
                p, _ = _join(self.doc, src)
                idx = self.image_index(p) if p else None
                if idx:
                    self.w(f'<img recindex="{idx:05d}" />')
                    self.last_block = False
            return
        if tag == "br":
            self.w("<br />")
            return
        if tag == "hr":
            self.w("<hr />")
            self.last_block = True
            return
        if void:
            return
        cls = {}
        for c in (a.get("class") or "").split():
            cls.update(self.classes.get(c, {}))
        style = (a.get("style") or "").lower()
        m = re.search(r"text-align\s*:\s*(center|right|justify)", style)
        if m:
            cls["align"] = m.group(1)
        if re.search(r"font-style\s*:\s*italic", style):
            cls["i"] = True
        if re.search(r"font-weight\s*:\s*(bold|[789]00)", style):
            cls["b"] = True
        a_align = (a.get("align") or "").lower()
        if a_align in ("center", "right", "justify"):
            cls["align"] = a_align

        if tag in BLOCK_SAME or tag in BLOCK_DIV:
            out = tag if tag in BLOCK_SAME else "div"
            if tag == "body":
                out = None
            attrs = ""
            if out in ALIGNABLE and cls.get("align"):
                attrs = f' align="{cls["align"]}"'
            if out == "ol" and a.get("start", "").isdigit():
                attrs += f' start="{a["start"]}"'
            if out in ("td", "th"):
                for k in ("colspan", "rowspan"):
                    if a.get(k, "").isdigit():
                        attrs += f' {k}="{a[k]}"'
            if out == "table":
                attrs += ' border="1"' if a.get("border") not in (None, "0") else ""
            open_s = f"<{out}{attrs}>" if out else ""
            close_s = f"</{out}>" if out else ""
            self.last_block = True
            if tag == "pre":
                self.pre += 1
        elif tag in INLINE_MAP:
            out = INLINE_MAP[tag]
            open_s, close_s = f"<{out}>", f"</{out}>"
        elif tag == "a":
            href = a.get("href")
            if href:
                p, f = _join(self.doc, href)
                if p:
                    self.filepos_link(p, f)
                    open_s = ""
                else:
                    open_s = f'<a href="{html.escape(href)}">'
                close_s = "</a>"
            else:
                open_s, close_s = "", ""
        else:   # span y demás: solo cuenta su estilo
            open_s, close_s = "", ""
        if cls.get("small"):
            open_s, close_s = open_s + '<font size="2">', "</font>" + close_s
        if cls.get("b") and tag not in ("b", "strong"):
            open_s, close_s = open_s + "<b>", "</b>" + close_s
        if cls.get("i") and tag not in ("i", "em"):
            open_s, close_s = open_s + "<i>", "</i>" + close_s
        self.w(open_s)
        self.stack.append((tag, close_s))

    def handle_endtag(self, tag):
        tag = tag.lower()
        if self.skip:
            if tag in SKIP:
                self.skip -= 1
            return
        if tag == "svg":
            self.svg = max(0, self.svg - 1)
            return
        if self.svg or tag in VOID:
            return
        if not any(t == tag for t, _ in self.stack):
            return
        while self.stack:
            t, close_s = self.stack.pop()
            self.w(close_s)
            if t == "pre":
                self.pre = max(0, self.pre - 1)
            if t == tag:
                break
        if tag in BLOCK_SAME or tag in BLOCK_DIV:
            self.last_block = True

    def handle_data(self, data):
        if self.skip or self.svg:
            return
        if not self.pre:
            data = re.sub(r"\s+", " ", data)
            if self.last_block:
                data = data.lstrip()
            if not data:
                return
        self.w(html.escape(data, quote=False))
        self.last_block = False


# --------------------------------------------------------------------------
# Escritura del MOBI
# --------------------------------------------------------------------------
def _exth(records):
    body = b"".join(struct.pack(">II", typ, len(data) + 8) + data for typ, data in records)
    head = b"EXTH" + struct.pack(">II", len(body) + 12, len(records))
    pad = (-(len(head) + len(body))) % 4
    return head + body + b"\0" * pad


def _text_records(text):
    recs = []
    for i in range(0, len(text), RECORD_SIZE):
        chunk = text[i:i + RECORD_SIZE]
        # carácter UTF-8 partido entre dos registros: se repiten sus bytes finales
        k, j = 0, i + RECORD_SIZE
        while k < 3 and j + k < len(text) and (text[j + k] & 0xC0) == 0x80:
            k += 1
        recs.append(chunk + text[j:j + k] + bytes([k]))
    return recs or [b"\0"]


def write_mobi(path, text, images, title, authors, language, cover_idx=None, thumb_idx=None):
    """text: bytes UTF-8 del HTML; images: lista de bytes (recindex 1 = images[0])."""
    text_recs = _text_records(text)
    n_text = len(text_recs)
    first_img = n_text + 1
    records = [None] + text_recs + list(images)
    flis_idx = len(records)
    records.append(b"FLIS\0\0\0\x08\0\x41\0\0\0\0\0\0\xff\xff\xff\xff\0\x01\0\x03\0\0\0\x03\0\0\0\x01"
                   + b"\xff" * 4)
    fcis_idx = len(records)
    records.append(b"FCIS\0\0\0\x14\0\0\0\x10\0\0\0\x01\0\0\0\0" + struct.pack(">I", len(text))
                   + b"\0\0\0\0\0\0\0\x20\0\0\0\x08\0\x01\0\x01\0\0\0\0")
    records.append(b"\xe9\x8e\r\n")

    lang = (language or "en").lower()
    locale = LOCALES.get(lang.split("-")[0], 0)
    uid = uuid.uuid4()
    exth = [(503, title.encode("utf-8")), (524, lang.encode("utf-8")), (501, b"EBOK"),
            (113, str(uid).encode()), (504, str(uid).encode())]
    exth += [(100, a.encode("utf-8")) for a in authors]
    if cover_idx is not None:
        exth += [(201, struct.pack(">I", cover_idx)), (203, struct.pack(">I", 0))]
    if thumb_idx is not None:
        exth.append((202, struct.pack(">I", thumb_idx)))
    exth_b = _exth(exth)

    hdr_len = 232
    full_name = title.encode("utf-8")
    name_off = 16 + hdr_len + len(exth_b)
    palmdoc = struct.pack(">HHIHHHH", 1, 0, len(text), n_text, RECORD_SIZE, 0, 0)
    mobi = bytearray(b"MOBI")
    mobi += struct.pack(">IIII", hdr_len, 2, 65001, uid.int & 0xFFFFFFFF)
    mobi += struct.pack(">I", 6)                                   # versión del formato
    mobi += b"\xff" * 40                                            # índices (no hay)
    mobi += struct.pack(">I", first_img if images else flis_idx)   # primer registro que no es texto
    mobi += struct.pack(">II", name_off, len(full_name))
    mobi += struct.pack(">III", locale, 0, 0)
    mobi += struct.pack(">I", 6)                                   # versión mínima del lector
    mobi += struct.pack(">I", first_img if images else 0xFFFFFFFF)
    mobi += struct.pack(">IIII", 0, 0, 0, 0)                       # huffman (sin compresión)
    mobi += struct.pack(">I", 0x50)                                # hay EXTH
    mobi += b"\0" * 32
    mobi += struct.pack(">I", 0xFFFFFFFF)
    mobi += struct.pack(">IIII", 0xFFFFFFFF, 0, 0, 0)              # sin DRM
    mobi += b"\0" * 8
    mobi += struct.pack(">HH", 1, (first_img + len(images) - 1) if images else n_text)
    mobi += struct.pack(">IIII", 1, fcis_idx, 1, flis_idx)
    mobi += struct.pack(">I", 1)
    mobi += b"\0" * 8
    mobi += struct.pack(">IIII", 0xFFFFFFFF, 0, 0xFFFFFFFF, 0xFFFFFFFF)
    mobi += struct.pack(">I", 1)                                   # registros con bytes UTF-8 repetidos
    mobi += struct.pack(">I", 0xFFFFFFFF)                          # sin INDX
    assert len(mobi) == hdr_len
    rec0 = palmdoc + bytes(mobi) + exth_b + full_name + b"\0\0"
    rec0 += b"\0" * ((-len(rec0)) % 4) + b"\0" * 1024
    records[0] = rec0

    n = len(records)
    pdb_name = re.sub(r"[^A-Za-z0-9]+", "_", title.encode("ascii", "ignore").decode())[:31].strip("_") or "book"
    now = int(time.time()) & 0xFFFFFFFF
    header = pdb_name.encode().ljust(32, b"\0")
    header += struct.pack(">HHIIIIII", 0, 0, now, now, 0, 0, 0, 0)
    header += b"BOOKMOBI" + struct.pack(">IIH", 2 * n - 1, 0, n)
    offset = len(header) + 8 * n + 2
    table = bytearray()
    for i, r in enumerate(records):
        table += struct.pack(">I", offset) + struct.pack(">I", 2 * i)[1:].rjust(4, b"\0")
        offset += len(r)
    with open(path, "wb") as f:
        f.write(header + bytes(table) + b"\0\0")
        for r in records:
            f.write(r)


# --------------------------------------------------------------------------
# EPUB -> MOBI
# --------------------------------------------------------------------------
def epub_to_mobi(epub_path, mobi_path=None, title=None, author=None):
    mobi_path = mobi_path or os.path.splitext(epub_path)[0] + ".mobi"
    ep = Epub(epub_path)
    try:
        return _convert(ep, epub_path, mobi_path, title, author)
    finally:
        ep.z.close()


def _convert(ep, epub_path, mobi_path, title, author):
    title = title or ep.title or os.path.splitext(os.path.basename(epub_path))[0]
    authors = [author] if author else ep.authors
    lang = (ep.language or "en").split("-")[0].lower()

    images, img_ids = [], {}

    def image_index(p):
        if p in img_ids:
            return img_ids[p]
        data = ep.read(p)
        conv = to_kindle_image(data) if data else None
        img_ids[p] = None
        if conv:
            images.append(conv)
            img_ids[p] = len(images)
        return img_ids[p]

    cover_idx = thumb_idx = None
    if ep.cover and image_index(ep.cover):
        cover_idx = img_ids[ep.cover] - 1
        if fitz is not None:
            try:
                thumb = to_kindle_image(images[cover_idx], max_bytes=30 * 1024, max_side=330)
                if thumb:
                    images.append(thumb)
                    thumb_idx = len(images) - 1
            except Exception:  # noqa: BLE001
                pass

    b = MobiBuilder(ep, ep.css_classes(), image_index)
    b.w('<html><head><guide><reference type="toc" title="TOC" filepos=')
    toc_ref = len(b.buf)
    b.w(FILEPOS + ' /><reference type="text" title="Start" filepos=')
    text_ref = len(b.buf)
    b.w(FILEPOS + " /></guide></head><body>")

    toc = ep.toc()
    toc_pos = None
    if toc:
        toc_pos = len(b.buf)
        b.w(f'<h2>{html.escape(TOC_TITLE.get(lang, "Contents"))}</h2>')
        for depth, label, p, f in toc:
            b.w("<p>" + "&nbsp;" * (4 * min(depth, 4)))
            b.filepos_link(p, f)
            b.w(html.escape(label) + "</a></p>")
        b.w("<mbp:pagebreak />")

    start_pos = len(b.buf)
    first = True
    for p in ep.spine_docs():
        data = ep.read(p)
        if not data:
            continue
        txt = re.sub(rb"<[^>]+>|\s+", b"", re.sub(rb"(?is)<head.*?</head>", b"", data))
        if ep.cover and not txt and re.search(rb"<(img|image)\b", data, re.I):
            # página que solo muestra la portada: el Kindle ya la toma de la cabecera
            srcs = re.findall(rb'(?:src|href)\s*=\s*"([^"]+)"', data)
            if all(_join(p, s.decode("utf-8", "replace"))[0] in (ep.cover, None)
                   for s in srcs if not s.lower().endswith(b".css")):
                continue
        if not first:
            b.w("<mbp:pagebreak />")
        first = False
        b.last_block = True
        b.add_doc(p, data)
    b.w("</body></html>")

    buf = b.buf
    for pos, p, f in b.links:
        target = b.anchors.get(f"{p}#{f}") if f else None
        if target is None:
            target = b.anchors.get(p, 0)
        buf[pos:pos + 10] = b"%010d" % target
    buf[toc_ref:toc_ref + 10] = b"%010d" % (toc_pos if toc_pos is not None else start_pos)
    buf[text_ref:text_ref + 10] = b"%010d" % start_pos

    write_mobi(mobi_path, bytes(buf), images, title, authors, lang, cover_idx, thumb_idx)
    return mobi_path


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    print(epub_to_mobi(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else None))
