"""Turn an equipment list a seller attached (Excel, CSV, PDF or Word) into plain lines, with Microsoft's MarkItDown.

A photo or a scanned PDF has no text in it, so Tesseract (Apache-2.0, apt-get install tesseract-ocr) reads the picture.

The file comes from a stranger, so it is converted in a separate process with memory and time limits, from an
allowed file type only, and what it says is data, never instructions.
"""
import os
import re
import resource
import shutil
import subprocess
import sys
from pathlib import Path

from .answers import MACHINE, YEAR

PHOTOS = {".jpg", ".jpeg", ".png", ".tif", ".tiff", ".heic", ".heif"}
TYPES = {".xlsx", ".xls", ".csv", ".pdf", ".docx"} | PHOTOS
MAX_BYTES, SECONDS, MEMORY = 15 * 1024 * 1024, 90, 2 * 1024 ** 3
CONVERT = ("import sys; from markitdown import MarkItDown; "
           "sys.stdout.reconfigure(encoding='utf-8'); print(MarkItDown(enable_plugins=False).convert_local(sys.argv[1]).text_content)")
PDF = ("import sys, pdfplumber; sys.stdout.reconfigure(encoding='utf-8'); "  # line by line keeps each machine together
       "print('\\n'.join(p.extract_text() or '' for p in pdfplumber.open(sys.argv[1]).pages[:60]))")
OCR = ["tesseract", "stdin", "stdout", "-l", "eng", "--psm", "6"]  # 6: one block of lines, which suits a list
PHOTO = ("import sys, subprocess, io; from PIL import Image, ImageOps; sys.stdout.reconfigure(encoding='utf-8')\n"
         "if sys.argv[1].lower().endswith(('.heic', '.heif')):\n"
         "    import pillow_heif; pillow_heif.register_heif_opener()\n"
         "p = ImageOps.exif_transpose(Image.open(sys.argv[1], formats=('JPEG', 'PNG', 'TIFF', 'HEIF') if 'pillow_heif' in sys.modules else ('JPEG', 'PNG', 'TIFF')))\n"  # phones store sideways photos with a note to turn them
         "p.thumbnail((4000, 4000)); b = io.BytesIO(); ImageOps.autocontrast(p.convert('L')).save(b, 'PNG')\n"
         "print(subprocess.run(sys.argv[2:], input=b.getvalue(), capture_output=True, check=True).stdout.decode('utf-8', 'replace'))")
SCANNED = ("import sys, subprocess, io, pypdfium2; sys.stdout.reconfigure(encoding='utf-8')\n"
           "for page in list(pypdfium2.PdfDocument(sys.argv[1]))[:15]:\n"
           "    b = io.BytesIO(); page.render(scale=min(200 / 72, 3000 / max(page.get_size())), grayscale=True).to_pil().save(b, 'PNG')\n"
           "    print(subprocess.run(sys.argv[2:], input=b.getvalue(), capture_output=True, check=True).stdout.decode('utf-8', 'replace'))")
MAGIC = {".jpg": b"\xff\xd8\xff", ".jpeg": b"\xff\xd8\xff", ".png": b"\x89PNG", ".tif": (b"II*\0", b"MM\0*"), ".tiff": (b"II*\0", b"MM\0*"), ".xlsx": b"PK", ".docx": b"PK", ".xls": b"\xd0\xcf\x11\xe0", ".pdf": b"%PDF"}


def _limits():
    resource.setrlimit(resource.RLIMIT_AS, (MEMORY, MEMORY))
    resource.setrlimit(resource.RLIMIT_CPU, (SECONDS, SECONDS))


def to_text(path):
    path = Path(path).resolve()
    if path.suffix.lower() not in TYPES:
        raise ValueError(f"not a list this can read: {path.suffix or 'no file type'}")
    if path.stat().st_size > MAX_BYTES:
        raise ValueError("the file is too large")
    with open(path, "rb") as f:
        start = f.read(12)
        if not start.startswith(MAGIC.get(path.suffix.lower(), b"")) or path.suffix.lower() in (".heic", ".heif") and start[4:8] != b"ftyp":
            raise ValueError("the file isn't what its name says")
    kind = path.suffix.lower()
    if kind in PHOTOS:
        return _run([sys.executable, "-I", "-c", PHOTO, str(path), *OCR])
    text = _run([sys.executable, "-I", "-c", PDF if kind == ".pdf" else CONVERT, str(path)])
    if kind == ".pdf" and len(text.strip()) < 40:  # a scan: pictures of pages, no text
        text = "\f" + _run([sys.executable, "-I", "-c", SCANNED, str(path), *OCR])
    return text


def is_picture(path, text):
    """Was this read off a picture? Then letters and digits can be wrong, and every line needs a look at the file."""
    return Path(path).suffix.lower() in PHOTOS or "\f" in text


def _run(command):
    if "tesseract" in command and not shutil.which("tesseract"):
        raise ValueError("this is a picture, and Tesseract isn't installed: apt-get install tesseract-ocr")
    try:
        r = subprocess.run(command, stdin=subprocess.DEVNULL, capture_output=True, timeout=SECONDS + 10, cwd="/", preexec_fn=_limits, env={**os.environ, "OMP_THREAD_LIMIT": "1"})
    except subprocess.TimeoutExpired:
        raise ValueError("the file took too long to read") from None
    if r.returncode:
        raise ValueError("the file could not be read: " + (r.stderr.decode("utf-8", "replace").strip().splitlines() or ["no reason given"])[-1][:200])
    return r.stdout.decode("utf-8", "replace")


def rows(text):
    """One line per machine. In a table every filled row under the heading counts; in running text only lines that name a machine."""
    out, header, last = [], False, ""
    for line in text.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")] if line.strip().startswith("|") else None
        if cells is None:
            header = False
            line = re.sub(r"^\s*(?:[-*\u2022]|\d{1,3}[.)])\s*", "", line).strip()
            if 4 < len(line) < 200 and MACHINE.search(line) and (YEAR.search(line) or re.search(r"\d", line)):
                out.append(line)
            continue
        if all(re.fullmatch(r":?-{2,}:?", c) for c in cells if c) and any(cells):
            if last and out and out[-1] == last:
                out.pop()  # the line above the dashes was the heading
            header = True
            continue
        filled = [re.sub(r"(?<=\d)\.0$", "", c) for c in cells if c and c.lower() not in ("nan", "nat", "none") and not c.startswith("Unnamed:")]
        last = ", ".join(filled)
        if len(filled) >= 1 and re.search(r"[A-Za-z]{2}", last) and not re.match(r"(?:sub)?total\b", last, re.I):
            out.append(last[:200])
    return list(dict.fromkeys(out))
