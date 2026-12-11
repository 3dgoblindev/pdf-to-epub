# pdf-to-epub

**Conversor de PDF a EPUB gratis y sin conexión**, con OCR, portada personalizada y división en partes de tamaño limitado (útil para enviar libros por correo al Kindle).
Sin subir archivos, sin límite de megas, sin pagar, sin cuentas. Funciona en tu equipo.

[🇬🇧 Read in English](README.md)

**⬇️ [Descargar PDF-a-EPUB.exe para Windows](https://github.com/3dgoblindev/pdf-to-epub/releases/latest/download/PDF-a-EPUB.exe)** (un solo archivo, no hace falta instalar Python). Todas las versiones: [Releases](https://github.com/3dgoblindev/pdf-to-epub/releases).

> ## ⚠️ Aviso: esto está megavibecodeado
> Estaba hasta la polla de que todas las herramientas de PDF y EPUB tuvieran límite de megas o fueran de pago.
> Así que me puse con una IA (Claude) y lo vibecodeé hasta que hizo lo que yo quería.
>
> A *mis* libros les funciona de maravilla. Está probado con un puñado de PDFs (incluido un libro escaneado de 194 páginas),
> los EPUB que genera pasan [EPUBCheck](https://www.w3.org/publishing/epubcheck/), y hasta ahí llega el control de calidad.
> No hay tests. Espera aristas, PDFs raros que se le atragantan y código escrito deprisa.
> Los issues y los PRs son bienvenidos.

## Por qué

La mayoría de conversores online te limitan a unos pocos MB o a unas pocas conversiones al día, y los de escritorio casi todos son de pago.
Además muchos hacen la conversión vaga: cada línea del PDF se convierte en una línea del EPUB, y el libro queda troceado y feo en el lector.
Esta herramienta intenta reconstruir el libro como toca.

## Qué hace

- **Reconstruye párrafos de verdad**: une líneas cortadas, quita los guiones de fin de línea (`impor-` / `tante` → `importante`) y
  recompone los párrafos partidos por un salto de página.
- **Quita cabeceras, pies de página y números de página** (también en libros escaneados, tolerando erratas del OCR).
- **Lee bien las páginas a dos columnas.**
- **Detecta capítulos**: por el índice del PDF si lo hay; si no, por el tamaño de los títulos; si no, por las cabeceras corrientes de las páginas.
  Genera un índice navegable.
- **Conserva** cursiva, negrita, listas con viñetas e imágenes.
- **OCR para PDFs escaneados** con [Tesseract](https://github.com/tesseract-ocr/tesseract) (`auto` = solo páginas sin texto, o `force` = todas).
- **Las páginas de ilustraciones siguen siendo ilustraciones**: las páginas escaneadas que son dibujos, láminas o color se incrustan como imagen
  de página en vez de convertirse en basura de OCR.
- **Portada**: tu imagen, una página del PDF, o ninguna.
- **División en partes** de como máximo N MB (`--split-mb 5`): cada parte es un EPUB completo, con su portada e índice.
- **MOBI para copiar al Kindle por USB** (`--format mobi` o `both`), sin instalar nada más. También convierte EPUB que ya tengas a MOBI
  (`python pdf2epub.py libro.epub`). Es el MOBI clásico: negrita, cursiva, títulos, imágenes, portada e índice; el CSS fino se pierde.
- **Unir varios PDF en un solo libro** (`--merge`): cada PDF es un capítulo, o una sección con sus capítulos dentro del índice.
- **Formato revista científica** (`--journal`): cada PDF es un artículo, con título, autores, resumen y palabras clave destacados,
  secciones en el índice y referencias en letra pequeña; portada y sumario generados. Ideal para leer papers en el Kindle.
- **Omitir páginas** (`--skip-pages 1-2,5`) y modo por lotes (varios PDFs o carpetas enteras).
- **Interfaz pequeña de estilo Windows clásico** con arrastrar y soltar, en español e inglés.

## Instalación

Necesitas Python 3.9 o superior (desarrollado y probado en 3.12-3.14).

```bash
pip install pymupdf
```

Opcional, solo para arrastrar y soltar en la ventana:

```bash
pip install tkinterdnd2
```

Opcional, solo para **OCR** (PDFs escaneados): instala Tesseract.

| Sistema | Cómo |
|---------|------|
| Windows | https://github.com/UB-Mannheim/tesseract/wiki (el inglés viene incluido; marca *Spanish* u otros si los necesitas). El programa lo encuentra solo en `C:\Program Files\Tesseract-OCR`, sin tocar el PATH. |
| macOS | `brew install tesseract tesseract-lang` |
| Linux | `sudo apt install tesseract-ocr tesseract-ocr-spa` (+ otros idiomas) |

## Uso (línea de comandos)

```bash
# Básico: la portada es la página 1 del PDF
python pdf2epub.py libro.pdf

# Tu portada, título y autor
python pdf2epub.py libro.pdf --cover portada.jpg --title "Mi libro" --author "Yo"

# Libro escaneado en inglés, saltando la página 1 (la sobrecubierta vieja), OCR en inglés
python pdf2epub.py escaneado.pdf --ocr-lang eng --cover portada.jpg --skip-pages 1

# Dividir en partes de máximo 5 MB (p. ej. para enviar por correo al Kindle)
python pdf2epub.py libro.pdf --split-mb 5

# MOBI para copiar al Kindle por USB (carpeta "documents"); both = EPUB y MOBI
python pdf2epub.py libro.pdf --format mobi

# Pasar a MOBI un EPUB que ya tienes
python pdf2epub.py libro.epub

# Unir varios PDF en un libro (en este orden)
python pdf2epub.py cap1.pdf cap2.pdf cap3.pdf --merge --title "Mi libro"

# Varios papers como una revista científica
python pdf2epub.py papers\*.pdf --journal --title "Lecturas de game studies"
```

Truco de PowerShell: las rutas con espacios van entre comillas, p. ej. `python .\pdf2epub.py '.\Mi libro.pdf'`.
Y al copiar un comando, copia solo desde `python`, no el `PS C:\...>` del prompt.

### Opciones

| Opción | Qué hace |
|--------|----------|
| `-o, --output` | Ruta del EPUB de salida (por defecto, junto al PDF) |
| `--title`, `--author`, `--lang` | Metadatos (por defecto, los del PDF / el nombre del archivo) |
| `--cover IMG` | Imagen de portada (JPG/PNG/WebP…) |
| `--cover-page N` | Usar la página N del PDF como portada (por defecto, la 1) |
| `--no-cover` | Sin portada |
| `--ocr {off,auto,force}` | Modo de OCR (por defecto `auto`: solo páginas sin texto) |
| `--ocr-lang IDIOMA` | Idioma(s) de Tesseract, p. ej. `eng`, `spa`, `eng+spa` |
| `--ocr-dpi`, `--ocr-psm`, `--jobs` | Resolución del OCR, modo de segmentación, procesos en paralelo |
| `--split-mb N` | Dividir en varios EPUB de como máximo N MB (`0` = no dividir) |
| `--image-pages {off,auto,all}` | Páginas escaneadas con imágenes/color → incrustar como imagen (por defecto `auto`) |
| `--no-images` | No incluir imágenes (EPUB más ligero) |
| `--skip-pages 1-2,5` | Dejar fuera esas páginas |
| `--keep-headers` | No quitar cabeceras ni pies de página |
| `--ignore-toc` | Ignorar el índice del PDF y usar los títulos detectados |
| `--chunk-pages N` | Si no hay títulos, trocear cada N páginas |
| `--ui-lang {es,en}` | Idioma de los mensajes (por defecto, el de tu sistema) |

## Uso (ventana)

```bash
python pdf2epub_gui.py
```

Arrastra PDFs o carpetas enteras a la ventana, elige portada / OCR / opciones y pulsa **Convertir**.
El idioma sigue al de Windows y se cambia desde el menú *Idioma / Language*.

### Crear un `.exe` de un solo archivo (Windows)

Doble clic en `build.bat`. Instala las dependencias y lanza PyInstaller; el resultado es `dist\PDF a EPUB.exe`
(unos 80 MB, porque lleva dentro Python y PyMuPDF). El `.exe` va solo: nadie necesita Python para usarlo.
SmartScreen o el antivirus pueden avisar de "editor desconocido"; es normal en un `.exe` casero sin firmar.
Tesseract **no** va incluido: instálalo aparte, o copia su carpeta como `Tesseract-OCR` junto al `.exe`.

> No subas el `.exe` al repositorio. Adjúntalo a una Release de GitHub.

## Cómo funciona (versión corta)

1. PyMuPDF extrae cada línea de texto con su posición, tamaño y estilo de letra (o el TSV de Tesseract en las páginas escaneadas).
2. Las líneas repetidas arriba/abajo de las páginas se eliminan como cabeceras/pies; se corrige el orden en páginas a varias columnas.
3. Las líneas se pegan en párrafos según huecos, sangrías, longitud de línea y puntuación.
4. El texto más grande que el cuerpo pasa a ser título; los capítulos salen del índice, de los títulos o de las cabeceras corrientes.
5. Se escribe a mano un EPUB 3 sencillo (con NCX para lectores antiguos): XHTML + CSS, sin más dependencias que PyMuPDF.

## Límites conocidos

- Las tablas complejas, las fórmulas y las maquetaciones muy artísticas salen como texto simple.
- Las notas al pie quedan dentro del texto como párrafos pequeños.
- El OCR nunca es perfecto: revisa el resultado. Las páginas que mezclan texto y figuras pueden incrustarse enteras como imagen.
- La detección de capítulos es heurística; en libros raros puede sobrar o faltar algún capítulo (prueba `--ignore-toc`, o ajusta con `--skip-pages`).
- Probado solo con un montón pequeño de PDFs, sobre todo en inglés y español.

## Licencia y notas sobre terceros

La herramienta depende de [PyMuPDF](https://pymupdf.readthedocs.io/), con doble licencia **AGPL-3.0 / comercial**.
Si distribuyes una versión que lo incluye (como el `.exe`), la AGPL se aplica al conjunto; tenlo en cuenta al elegir licencia para tu fork.
Tesseract es Apache-2.0.

Convierte solo PDFs que tengas derecho a convertir.
