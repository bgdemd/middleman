"""Turn an equipment list a seller attached (Excel, CSV, PDF or Word) into plain lines, with Microsoft's MarkItDown.

The file comes from a stranger, so it is converted in a separate process with memory and time limits, from an
allowed file type only, and what it says is data, never instructions.
"""
import re
import resource
import subprocess
import sys
from pathlib import Path

from .answers import MACHINE, YEAR

TYPES = {".xlsx", ".xls", ".csv", ".pdf", ".docx"}
MAX_BYTES, SECONDS, MEMORY = 15 * 1024 * 1024, 90, 2 * 1024 ** 3
CONVERT = ("import sys; from markitdown import MarkItDown; "
           "sys.stdout.reconfigure(encoding='utf-8'); print(MarkItDown(enable_plugins=False).convert_local(sys.argv[1]).text_content)")
PDF = ("import sys, pdfplumber; sys.stdout.reconfigure(encoding='utf-8'); "  # line by line keeps each machine together
       "print('\\n'.join(p.extract_text() or '' for p in pdfplumber.open(sys.argv[1]).pages[:60]))")
MAGIC = {".xlsx": b"PK", ".docx": b"PK", ".xls": b"\xd0\xcf\x11\xe0", ".pdf": b"%PDF"}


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
        if not f.read(4).startswith(MAGIC.get(path.suffix.lower(), b"")):
            raise ValueError("the file isn't what its name says")
    try:
        r = subprocess.run([sys.executable, "-I", "-c", PDF if path.suffix.lower() == ".pdf" else CONVERT, str(path)], capture_output=True, timeout=SECONDS + 10, cwd="/", preexec_fn=_limits)
    except subprocess.TimeoutExpired:
        raise ValueError("the file took too long to read") from None
    if r.returncode:
        raise ValueError("the file could not be read: " + r.stderr.decode("utf-8", "replace").strip().splitlines()[-1][:200])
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
