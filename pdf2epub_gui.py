#!/usr/bin/env python3
"""
PDF a EPUB - interfaz clásica (tkinter).
Arrastra PDFs o carpetas a la ventana, elige portada / OCR y pulsa Convertir.
"""
import argparse
import os
import queue
import re
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

try:
    from tkinterdnd2 import DND_FILES, TkinterDnD
    HAVE_DND = True
except Exception:  # sin arrastrar y soltar, todo lo demás funciona
    HAVE_DND = False

import pdf2epub


STR = {
 "es": {
  "title": "PDF a EPUB", "menu_lang": "Idioma / Language",
  "files": " Archivos PDF o EPUB ", "add_pdf": "Añadir PDF...", "add_folder": "Añadir carpeta...", "remove": "Quitar", "clear": "Vaciar",
  "hint_dnd": "Arrastra aquí PDFs, EPUBs o carpetas. Los EPUB se convierten a MOBI.", "hint_nodnd": "(Arrastrar y soltar no disponible: falta tkinterdnd2)",
  "book": " Libro (vacío = automático; con varios archivos, solo al unirlos) ",
  "merge_box": " Varios PDF ", "merge": "Unir todos los PDF en un solo libro (en el orden de la lista)",
  "style": "Estilo:", "style_book": "Libro (cada PDF, un capítulo o sección)",
  "style_journal": "Revista científica (cada PDF es un artículo: autores, resumen, referencias)",
  "up": "Subir", "down": "Bajar", "book_title": "Título:", "book_author": "Autor:",
  "cover": " Portada ", "cover_page": "Usar la página", "cover_of": "del PDF", "cover_img": "Imagen:", "browse": "Examinar...", "cover_none": "Sin portada",
  "ocr": " OCR (para PDFs escaneados) ", "ocr_mode": "Modo:",
  "ocr_auto": "Automático (solo páginas sin texto)", "ocr_off": "Desactivado", "ocr_force": "Forzar en todas las páginas",
  "ocr_lang": "Idioma del libro:", "tess_ok": "Tesseract encontrado",
  "tess_dl": "— los idiomas que falten se descargan solos.",
  "tess_no": "Tesseract NO encontrado (solo hace falta para PDFs escaneados): github.com/UB-Mannheim/tesseract/wiki",
  "options": " Opciones ", "opt_images": "Incluir imágenes",
  "opt_imgpages": "Páginas escaneadas con ilustraciones/color: guardarlas como imagen",
  "opt_keephead": "Conservar cabeceras y pies de página", "opt_ignoretoc": "Ignorar el índice del PDF (usar títulos detectados)",
  "opt_skip": "Omitir páginas (ej. 1-2,5):", "opt_split": "Dividir en partes de", "opt_split2": "MB (para enviar por correo a Kindle)",
  "save": " Guardar ", "save_same": "Junto al original", "save_dir": "En la carpeta:",
  "format": "Formato:", "fmt_epub": "EPUB", "fmt_mobi": "MOBI (Kindle por USB)", "fmt_both": "Los dos",
  "convert": "Convertir", "open_folder": "Abrir carpeta", "quit": "Salir", "ready": "Listo.",
  "n_files": "{n} archivo(s) en la lista.", "pick_pdfs": "Elegir PDFs o EPUBs", "pick_folder": "Elegir carpeta con PDFs",
  "pick_cover": "Imagen de portada", "images": "Imágenes", "all": "Todos", "pick_out": "Carpeta de salida",
  "need_file": "Añade al menos un PDF o EPUB (también puedes arrastrarlo a la ventana).",
  "bad_cover": "Elige una imagen de portada válida o cambia la opción de portada.",
  "overwrite": "Estos archivos ya existen y se sobrescribirán:\n\n{names}\n\n¿Continuar?",
  "converting": "Convirtiendo {n}/{m}: {name}", "finished": "Terminado: {ok} correcto(s), {fail} con error.",
  "some_failed": "{fail} archivo(s) fallaron. Mira el registro.", "all_done": "Conversión terminada.",
  "err_code": "Error (código {c})", "quit_busy": "Hay una conversión en curso. ¿Salir igualmente?",
 },
 "en": {
  "title": "PDF to EPUB", "menu_lang": "Idioma / Language",
  "files": " PDF or EPUB files ", "add_pdf": "Add PDF...", "add_folder": "Add folder...", "remove": "Remove", "clear": "Clear",
  "hint_dnd": "Drag PDFs, EPUBs or folders here. EPUBs are converted to MOBI.", "hint_nodnd": "(Drag and drop unavailable: tkinterdnd2 is missing)",
  "book": " Book (empty = automatic; with several files, only when joining) ",
  "merge_box": " Several PDFs ", "merge": "Join all PDFs into one book (in list order)",
  "style": "Style:", "style_book": "Book (each PDF becomes a chapter or section)",
  "style_journal": "Scientific journal (each PDF is an article: authors, abstract, references)",
  "up": "Move up", "down": "Move down", "book_title": "Title:", "book_author": "Author:",
  "cover": " Cover ", "cover_page": "Use page", "cover_of": "of the PDF", "cover_img": "Image:", "browse": "Browse...", "cover_none": "No cover",
  "ocr": " OCR (for scanned PDFs) ", "ocr_mode": "Mode:",
  "ocr_auto": "Automatic (only pages without text)", "ocr_off": "Off", "ocr_force": "Force on all pages",
  "ocr_lang": "Book language:", "tess_ok": "Tesseract found",
  "tess_dl": "— missing languages are downloaded automatically.",
  "tess_no": "Tesseract NOT found (only needed for scanned PDFs): github.com/UB-Mannheim/tesseract/wiki",
  "options": " Options ", "opt_images": "Include images",
  "opt_imgpages": "Scanned pages with pictures/colour: keep them as images",
  "opt_keephead": "Keep running headers and footers", "opt_ignoretoc": "Ignore the PDF outline (use detected headings)",
  "opt_skip": "Skip pages (e.g. 1-2,5):", "opt_split": "Split into parts of", "opt_split2": "MB (to email to Kindle)",
  "save": " Save ", "save_same": "Next to the original", "save_dir": "In folder:",
  "format": "Format:", "fmt_epub": "EPUB", "fmt_mobi": "MOBI (Kindle over USB)", "fmt_both": "Both",
  "convert": "Convert", "open_folder": "Open folder", "quit": "Quit", "ready": "Ready.",
  "n_files": "{n} file(s) in the list.", "pick_pdfs": "Choose PDFs or EPUBs", "pick_folder": "Choose a folder with PDFs",
  "pick_cover": "Cover image", "images": "Images", "all": "All files", "pick_out": "Output folder",
  "need_file": "Add at least one PDF or EPUB (you can also drag it onto the window).",
  "bad_cover": "Choose a valid cover image or change the cover option.",
  "overwrite": "These files already exist and will be overwritten:\n\n{names}\n\nContinue?",
  "converting": "Converting {n}/{m}: {name}", "finished": "Finished: {ok} succeeded, {fail} failed.",
  "some_failed": "{fail} file(s) failed. Check the log.", "all_done": "Conversion finished.",
  "err_code": "Error (code {c})", "quit_busy": "A conversion is running. Quit anyway?",
 },
}
OCR_KEYS = ["auto", "off", "force"]
OCR_LANGS = ["eng", "spa", "fra", "deu", "ita", "por", "eng+spa", "spa+eng"]


class App:
    def __init__(self, root):
        self.root = root
        self.q = queue.Queue()
        self.running = False
        self.files = []
        self.last_dir = None
        self.lang = pdf2epub.UI_LANG          # 'es' / 'en' (detectado del sistema)
        # variables (persisten al cambiar de idioma)
        self.var_title, self.var_author = tk.StringVar(), tk.StringVar()
        self.var_cover = tk.StringVar(value="page")
        self.var_cover_page = tk.StringVar(value="1")
        self.var_cover_img = tk.StringVar()
        self.ocr_idx = 0
        self.var_lang = tk.StringVar(value="spa" if self.lang == "es" else "eng")
        self.var_images = tk.BooleanVar(value=True)
        self.var_imgpages = tk.BooleanVar(value=True)
        self.var_keephead = tk.BooleanVar(value=False)
        self.var_ignoretoc = tk.BooleanVar(value=False)
        self.var_skip = tk.StringVar()
        self.var_split = tk.BooleanVar(value=False)
        self.var_split_mb = tk.StringVar(value="5")
        self.var_out = tk.StringVar(value="same")
        self.var_format = tk.StringVar(value="epub")
        self.var_merge = tk.BooleanVar(value=False)
        self.var_style = tk.StringVar(value="book")
        self.var_outdir = tk.StringVar()
        self.status = tk.StringVar()
        self.log_text = ""
        self.build()
        root.protocol("WM_DELETE_WINDOW", self.on_close)
        root.after(100, self.poll)
        self.add_paths(sys.argv[1:])

    def t(self, key, **kw):
        return STR[self.lang][key].format(**kw) if kw else STR[self.lang][key]

    # ------------------------------------------------------------ construcción
    def set_language(self, code):
        if code == self.lang:
            return
        self.lang = code
        pdf2epub.set_ui_lang(code)
        self.log_text = self.log.get("1.0", "end-1c")
        for w in self.root.winfo_children():
            w.destroy()
        self.build()
        self.add_paths([])

    def build(self):
        root, T = self.root, self.t
        root.title(T("title"))
        self.status.set(T("ready"))
        menubar = tk.Menu(root)
        lm = tk.Menu(menubar, tearoff=0)
        lm.add_command(label="Español", command=lambda: self.set_language("es"))
        lm.add_command(label="English", command=lambda: self.set_language("en"))
        menubar.add_cascade(label=T("menu_lang"), menu=lm)
        root.config(menu=menubar)

        pad = dict(padx=6, pady=3)
        main = ttk.Frame(root, padding=6)
        main.pack(fill="both", expand=True)

        # ---- archivos
        lf = ttk.LabelFrame(main, text=T("files"))
        lf.pack(fill="x", **pad)
        inner = ttk.Frame(lf)
        inner.pack(fill="x", padx=6, pady=6)
        self.lb = tk.Listbox(inner, height=7, selectmode="extended", activestyle="dotbox")
        for f in self.files:
            self.lb.insert("end", f)
        sb = ttk.Scrollbar(inner, orient="vertical", command=self.lb.yview)
        self.lb.configure(yscrollcommand=sb.set)
        self.lb.grid(row=0, column=0, sticky="nsew")
        sb.grid(row=0, column=1, sticky="ns")
        inner.columnconfigure(0, weight=1)
        btns = ttk.Frame(inner)
        btns.grid(row=0, column=2, sticky="n", padx=(6, 0))
        for text, cmd in ((T("add_pdf"), self.add_files), (T("add_folder"), self.add_folder),
                          (T("remove"), self.remove_sel), (T("clear"), self.clear_files),
                          (T("up"), lambda: self.move_sel(-1)), (T("down"), lambda: self.move_sel(1))):
            ttk.Button(btns, text=text, width=16, command=cmd).pack(pady=1)
        ttk.Label(lf, text=T("hint_dnd") if HAVE_DND else T("hint_nodnd"), foreground="#444").pack(
            anchor="w", padx=8, pady=(0, 4))

        # ---- libro
        lf = ttk.LabelFrame(main, text=T("book"))
        lf.pack(fill="x", **pad)
        lf.columnconfigure(1, weight=1)
        ttk.Label(lf, text=T("book_title")).grid(row=0, column=0, sticky="w", padx=6, pady=2)
        self.e_title = ttk.Entry(lf, textvariable=self.var_title)
        self.e_title.grid(row=0, column=1, sticky="ew", padx=6, pady=2)
        ttk.Label(lf, text=T("book_author")).grid(row=1, column=0, sticky="w", padx=6, pady=2)
        self.e_author = ttk.Entry(lf, textvariable=self.var_author)
        self.e_author.grid(row=1, column=1, sticky="ew", padx=6, pady=(2, 6))

        # ---- varios PDF
        lf = ttk.LabelFrame(main, text=T("merge_box"))
        lf.pack(fill="x", **pad)
        self.cb_merge = ttk.Checkbutton(lf, text=T("merge"), variable=self.var_merge,
                                        command=self.update_single_fields)
        self.cb_merge.grid(row=0, column=0, columnspan=2, sticky="w", padx=6, pady=(2, 1))
        ttk.Label(lf, text=T("style")).grid(row=1, column=0, sticky="nw", padx=(6, 2), pady=(1, 6))
        f = ttk.Frame(lf)
        f.grid(row=1, column=1, sticky="w", pady=(1, 6))
        for val in ("book", "journal"):
            ttk.Radiobutton(f, text=T("style_" + val), variable=self.var_style, value=val).pack(anchor="w")

        # ---- portada
        lf = ttk.LabelFrame(main, text=T("cover"))
        lf.pack(fill="x", **pad)
        lf.columnconfigure(2, weight=1)
        ttk.Radiobutton(lf, text=T("cover_page"), variable=self.var_cover, value="page").grid(
            row=0, column=0, sticky="w", padx=6, pady=2)
        ttk.Spinbox(lf, from_=1, to=9999, width=5, textvariable=self.var_cover_page).grid(
            row=0, column=1, sticky="w", pady=2)
        ttk.Label(lf, text=T("cover_of")).grid(row=0, column=2, sticky="w", padx=4)
        ttk.Radiobutton(lf, text=T("cover_img"), variable=self.var_cover, value="image").grid(
            row=1, column=0, sticky="w", padx=6, pady=2)
        self.e_cover = ttk.Entry(lf, textvariable=self.var_cover_img)
        self.e_cover.grid(row=1, column=1, columnspan=2, sticky="ew", pady=2)
        ttk.Button(lf, text=T("browse"), command=self.pick_cover).grid(row=1, column=3, padx=6, pady=2)
        ttk.Radiobutton(lf, text=T("cover_none"), variable=self.var_cover, value="none").grid(
            row=2, column=0, sticky="w", padx=6, pady=(2, 6))

        # ---- OCR
        lf = ttk.LabelFrame(main, text=T("ocr"))
        lf.pack(fill="x", **pad)
        lf.columnconfigure(1, weight=1)
        ttk.Label(lf, text=T("ocr_mode")).grid(row=0, column=0, sticky="w", padx=6, pady=2)
        self.cb_ocr = ttk.Combobox(lf, state="readonly", values=[T("ocr_" + k) for k in OCR_KEYS])
        self.cb_ocr.current(self.ocr_idx)
        self.cb_ocr.bind("<<ComboboxSelected>>", lambda e: setattr(self, "ocr_idx", self.cb_ocr.current()))
        self.cb_ocr.grid(row=0, column=1, sticky="ew", padx=6, pady=2)
        ttk.Label(lf, text=T("ocr_lang")).grid(row=1, column=0, sticky="w", padx=6, pady=2)
        ttk.Combobox(lf, textvariable=self.var_lang, values=OCR_LANGS, width=12).grid(
            row=1, column=1, sticky="w", padx=6, pady=2)
        t_ok = pdf2epub.find_tesseract()
        if t_ok:
            langs = sorted((pdf2epub.installed_langs(pdf2epub.system_tessdata())
                            | pdf2epub.installed_langs(pdf2epub.user_tessdata())) - {"osd", "equ"})
            tess_txt = T("tess_ok") + (" (" + ", ".join(langs) + ")" if langs else "") + " " + T("tess_dl")
        else:
            tess_txt = T("tess_no")
        ttk.Label(lf, text=tess_txt, wraplength=560).grid(
            row=2, column=0, columnspan=2, sticky="w", padx=6, pady=(2, 6))

        # ---- opciones
        lf = ttk.LabelFrame(main, text=T("options"))
        lf.pack(fill="x", **pad)
        ttk.Checkbutton(lf, text=T("opt_images"), variable=self.var_images).grid(
            row=0, column=0, sticky="w", padx=6, pady=1)
        ttk.Checkbutton(lf, text=T("opt_imgpages"), variable=self.var_imgpages).grid(
            row=1, column=0, sticky="w", padx=6, pady=1)
        ttk.Checkbutton(lf, text=T("opt_keephead"), variable=self.var_keephead).grid(
            row=2, column=0, sticky="w", padx=6, pady=1)
        ttk.Checkbutton(lf, text=T("opt_ignoretoc"), variable=self.var_ignoretoc).grid(
            row=3, column=0, sticky="w", padx=6, pady=1)
        f = ttk.Frame(lf)
        f.grid(row=4, column=0, sticky="w", padx=6, pady=(2, 2))
        ttk.Label(f, text=T("opt_skip")).pack(side="left")
        ttk.Entry(f, textvariable=self.var_skip, width=14).pack(side="left", padx=6)
        f = ttk.Frame(lf)
        f.grid(row=5, column=0, sticky="w", padx=6, pady=(2, 6))
        ttk.Checkbutton(f, text=T("opt_split"), variable=self.var_split).pack(side="left")
        ttk.Spinbox(f, from_=1, to=500, width=4, textvariable=self.var_split_mb).pack(side="left", padx=4)
        ttk.Label(f, text=T("opt_split2")).pack(side="left")

        # ---- salida
        lf = ttk.LabelFrame(main, text=T("save"))
        lf.pack(fill="x", **pad)
        lf.columnconfigure(1, weight=1)
        ttk.Radiobutton(lf, text=T("save_same"), variable=self.var_out, value="same").grid(
            row=0, column=0, columnspan=3, sticky="w", padx=6, pady=2)
        ttk.Radiobutton(lf, text=T("save_dir"), variable=self.var_out, value="dir").grid(
            row=1, column=0, sticky="w", padx=6, pady=(2, 6))
        ttk.Entry(lf, textvariable=self.var_outdir).grid(row=1, column=1, sticky="ew", pady=(2, 6))
        ttk.Button(lf, text=T("browse"), command=self.pick_outdir).grid(row=1, column=2, padx=6, pady=(2, 6))
        f = ttk.Frame(lf)
        f.grid(row=2, column=0, columnspan=3, sticky="w", padx=6, pady=(0, 6))
        ttk.Label(f, text=T("format")).pack(side="left")
        for val in ("epub", "mobi", "both"):
            ttk.Radiobutton(f, text=T("fmt_" + val), variable=self.var_format, value=val).pack(side="left", padx=(8, 0))

        # ---- acciones / progreso / registro
        bar = ttk.Frame(main)
        bar.pack(fill="x", **pad)
        self.btn_go = ttk.Button(bar, text=T("convert"), width=14, command=self.start)
        self.btn_go.pack(side="left")
        self.btn_open = ttk.Button(bar, text=T("open_folder"), width=14, command=self.open_out,
                                   state="normal" if self.last_dir else "disabled")
        self.btn_open.pack(side="left", padx=6)
        ttk.Button(bar, text=T("quit"), width=10, command=self.on_close).pack(side="right")
        if self.running:
            self.btn_go.configure(state="disabled")
        self.pb = ttk.Progressbar(main, mode="determinate", maximum=100)
        self.pb.pack(fill="x", **pad)
        lf = ttk.Frame(main)
        lf.pack(fill="both", expand=True, **pad)
        self.log = tk.Text(lf, height=7, wrap="word", state="normal", background="white")
        self.log.insert("1.0", self.log_text)
        self.log.configure(state="disabled")
        sb = ttk.Scrollbar(lf, orient="vertical", command=self.log.yview)
        self.log.configure(yscrollcommand=sb.set)
        self.log.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        ttk.Label(root, textvariable=self.status, relief="sunken", anchor="w").pack(fill="x", side="bottom")

        if HAVE_DND:
            for w in (root, self.lb):
                w.drop_target_register(DND_FILES)
                w.dnd_bind("<<Drop>>", self.on_drop)
            self.e_cover.drop_target_register(DND_FILES)
            self.e_cover.dnd_bind("<<Drop>>", self.on_drop_cover)

        root.update_idletasks()
        h = min(root.winfo_reqheight(), root.winfo_screenheight() - 80)
        w = max(640, root.winfo_reqwidth())
        root.geometry(f"{w}x{h}")
        root.minsize(min(w, 600), min(h, 560))

    # ------------------------------------------------------------ archivos
    def add_paths(self, paths):
        added = 0
        for p in paths:
            p = os.path.normpath(p)
            found = []
            if os.path.isdir(p):
                for dp, _dn, fn in os.walk(p):
                    pdf_stems = {os.path.splitext(f)[0].lower() for f in fn if f.lower().endswith(".pdf")}
                    # los EPUB de una carpeta solo si no son la conversión de un PDF de al lado
                    found += [os.path.join(dp, f) for f in sorted(fn) if f.lower().endswith(".pdf") or (
                        f.lower().endswith(".epub") and os.path.splitext(f)[0].lower() not in pdf_stems)]
            elif p.lower().endswith((".pdf", ".epub")) and os.path.isfile(p):
                found = [p]
            for f in found:
                if f not in self.files:
                    self.files.append(f)
                    self.lb.insert("end", f)
                    added += 1
        if added:
            self.status.set(self.t("n_files", n=len(self.files)))
        self.update_single_fields()

    def pdf_files(self):
        return [f for f in self.files if f.lower().endswith(".pdf")]

    def merging(self):
        return self.var_merge.get() and len(self.pdf_files()) > 1

    def update_single_fields(self):
        st = "normal" if len(self.files) <= 1 or self.merging() else "disabled"
        self.e_title.configure(state=st)
        self.e_author.configure(state=st)
        self.cb_merge.configure(state="normal" if len(self.pdf_files()) > 1 else "disabled")

    def move_sel(self, delta):
        sel = sorted(self.lb.curselection())
        if not sel or (delta < 0 and sel[0] == 0) or (delta > 0 and sel[-1] == len(self.files) - 1):
            return
        for i in (sel if delta < 0 else sel[::-1]):
            self.files[i], self.files[i + delta] = self.files[i + delta], self.files[i]
        self.lb.delete(0, "end")
        for f in self.files:
            self.lb.insert("end", f)
        for i in sel:
            self.lb.selection_set(i + delta)
        self.lb.see(sel[0] + delta)

    def add_files(self):
        fs = filedialog.askopenfilenames(title=self.t("pick_pdfs"),
                                         filetypes=[("PDF / EPUB", "*.pdf *.epub"), ("PDF", "*.pdf"), ("EPUB", "*.epub"), (self.t("all"), "*.*")])
        self.add_paths(self.root.tk.splitlist(fs))

    def add_folder(self):
        d = filedialog.askdirectory(title=self.t("pick_folder"))
        if d:
            self.add_paths([d])

    def remove_sel(self):
        for i in reversed(self.lb.curselection()):
            self.lb.delete(i)
            del self.files[i]
        self.update_single_fields()

    def clear_files(self):
        self.lb.delete(0, "end")
        self.files.clear()
        self.update_single_fields()

    def on_drop(self, event):
        self.add_paths(self.root.tk.splitlist(event.data))
        return event.action

    def on_drop_cover(self, event):
        paths = self.root.tk.splitlist(event.data)
        if paths:
            self.var_cover_img.set(os.path.normpath(paths[0]))
            self.var_cover.set("image")
        return event.action

    def pick_cover(self):
        f = filedialog.askopenfilename(
            title=self.t("pick_cover"),
            filetypes=[(self.t("images"), "*.jpg *.jpeg *.png *.webp *.bmp"), (self.t("all"), "*.*")])
        if f:
            self.var_cover_img.set(os.path.normpath(f))
            self.var_cover.set("image")

    def pick_outdir(self):
        d = filedialog.askdirectory(title=self.t("pick_out"))
        if d:
            self.var_outdir.set(os.path.normpath(d))
            self.var_out.set("dir")

    # ------------------------------------------------------------ conversión
    def build_args(self, pdf, single, inputs=None):
        ocr = OCR_KEYS[self.ocr_idx]
        cover_mode = self.var_cover.get()
        try:
            cover_page = max(1, int(self.var_cover_page.get()))
        except ValueError:
            cover_page = 1
        try:
            split_mb = float(self.var_split_mb.get().replace(",", ".")) if self.var_split.get() else 0
        except ValueError:
            split_mb = 5 if self.var_split.get() else 0
        out = None
        if self.var_out.get() == "dir" and self.var_outdir.get().strip():
            os.makedirs(self.var_outdir.get().strip(), exist_ok=True)
            out = os.path.join(self.var_outdir.get().strip(), os.path.splitext(os.path.basename(pdf))[0] + ".epub")
            if inputs:      # libro unido: el nombre sale del título
                out = None
        title = self.var_title.get().strip() or None
        author = self.var_author.get().strip() or None
        return argparse.Namespace(
            input=pdf, output=out,
            title=title if single else None, author=author if single else None, lang=None,
            cover=self.var_cover_img.get().strip() if cover_mode == "image" and self.var_cover_img.get().strip() else None,
            cover_page=cover_page if cover_mode == "page" else None,
            no_cover=cover_mode == "none",
            ocr=ocr, ocr_lang=self.var_lang.get().strip() or None, ocr_dpi=300, ocr_psm=3,
            jobs=max(1, (os.cpu_count() or 2) - 1),
            no_images=not self.var_images.get(),
            image_pages="auto" if self.var_imgpages.get() else "off",
            skip_pages=self.var_skip.get().strip(),
            keep_headers=self.var_keephead.get(), ignore_toc=self.var_ignoretoc.get(),
            chunk_pages=25, split_mb=split_mb, format=self.var_format.get(),
            inputs=inputs or [pdf], journal=bool(inputs) and self.var_style.get() == "journal",
            out_dir=self.var_outdir.get().strip() if (inputs and self.var_out.get() == "dir") else None)

    def start(self):
        if self.running:
            return
        T = self.t
        if not self.files:
            messagebox.showinfo(T("title"), T("need_file"))
            return
        if self.var_cover.get() == "image":
            ci = self.var_cover_img.get().strip()
            if not ci or not os.path.isfile(ci):
                messagebox.showwarning(T("title"), T("bad_cover"))
                return
        if self.merging():
            pdfs = self.pdf_files()
            jobs = [self.build_args(pdfs[0], True, inputs=pdfs)]
            jobs += [self.build_args(f, False) for f in self.files if f not in pdfs]
        else:
            single = len(self.files) == 1
            jobs = [self.build_args(f, single) for f in self.files]
        existing = []
        for j in jobs:
            if len(j.inputs) > 1:
                continue        # el nombre del libro unido se decide al leer los PDF
            stem = os.path.splitext(j.output or j.input)[0]
            if j.input.lower().endswith(".epub"):
                exts = [".mobi"]
            else:
                exts = {"epub": [".epub"], "mobi": [".mobi"]}.get(j.format, [".epub", ".mobi"])
            existing += [stem + e for e in exts if os.path.exists(stem + e)]
        if existing and not messagebox.askyesno(
                T("title"), T("overwrite", names="\n".join(os.path.basename(e) for e in existing[:8]))):
            return
        self.running = True
        self.btn_go.configure(state="disabled")
        self.btn_open.configure(state="disabled")
        self.log_clear()
        self.pb.configure(mode="indeterminate")
        self.pb.start(12)
        pdf2epub.set_ui_lang(self.lang)
        threading.Thread(target=self.worker, args=(jobs, self.lang), daemon=True).start()

    def worker(self, jobs, lang):
        pdf2epub.log = lambda *a: self.q.put(("log", " ".join(str(x) for x in a)))
        ok, fail = 0, 0
        for n, args in enumerate(jobs, 1):
            self.q.put(("status", STR[lang]["converting"].format(n=n, m=len(jobs), name=os.path.basename(args.input))))
            if len(jobs) > 1:
                self.q.put(("log", f"\n=== {os.path.basename(args.input)} ==="))
            try:
                out = pdf2epub.convert(args)
                self.last_dir = os.path.dirname(os.path.abspath(out))
                ok += 1
            except SystemExit as e:
                fail += 1
                self.q.put(("log", str(e.code) if isinstance(e.code, str) else STR[lang]["err_code"].format(c=e.code)))
            except Exception as e:  # noqa: BLE001
                fail += 1
                self.q.put(("log", f"ERROR: {type(e).__name__}: {e}"))
        self.q.put(("done", (ok, fail)))

    def poll(self):
        try:
            while True:
                kind, val = self.q.get_nowait()
                if kind == "log":
                    self.log_add(val)
                    m = re.search(r"OCR (\d+)/(\d+)", val)
                    if m:
                        if str(self.pb.cget("mode")) != "determinate":
                            self.pb.stop()
                            self.pb.configure(mode="determinate")
                        self.pb.configure(value=100.0 * int(m.group(1)) / max(1, int(m.group(2))))
                elif kind == "status":
                    self.status.set(val)
                elif kind == "done":
                    ok, fail = val
                    self.running = False
                    self.pb.stop()
                    self.pb.configure(mode="determinate", value=100 if ok and not fail else 0)
                    self.btn_go.configure(state="normal")
                    if ok and self.last_dir:
                        self.btn_open.configure(state="normal")
                    self.status.set(self.t("finished", ok=ok, fail=fail))
                    if fail:
                        messagebox.showwarning(self.t("title"), self.t("some_failed", fail=fail))
                    else:
                        messagebox.showinfo(self.t("title"), self.t("all_done"))
        except queue.Empty:
            pass
        self.root.after(100, self.poll)

    # ------------------------------------------------------------ varios
    def log_add(self, text):
        self.log.configure(state="normal")
        self.log.insert("end", text + "\n")
        self.log.see("end")
        self.log.configure(state="disabled")

    def log_clear(self):
        self.log.configure(state="normal")
        self.log.delete("1.0", "end")
        self.log.configure(state="disabled")

    def open_out(self):
        d = self.last_dir
        if not d:
            return
        if os.name == "nt":
            os.startfile(d)  # noqa: S606
        elif sys.platform == "darwin":
            subprocess.Popen(["open", d])
        else:
            subprocess.Popen(["xdg-open", d])

    def on_close(self):
        if self.running and not messagebox.askyesno(self.t("title"), self.t("quit_busy")):
            return
        os._exit(0) if self.running else self.root.destroy()


def main():
    root = TkinterDnD.Tk() if HAVE_DND else tk.Tk()
    style = ttk.Style(root)
    for theme in ("winnative", "classic", "default"):   # aspecto clásico de Windows
        if theme in style.theme_names():
            style.theme_use(theme)
            break
    root.option_add("*Font", ("MS Sans Serif", 8))
    style.configure(".", font=("MS Sans Serif", 8))
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
