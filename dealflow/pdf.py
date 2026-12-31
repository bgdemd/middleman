"""Turn the agreement or invoice text into a PDF a buyer's accounts department can file, with ReportLab (BSD licence).

The words come from paperwork.py unchanged, so the PDF never says anything the text didn't.
"""
import re
from xml.sax.saxutils import escape


def save(text, path):
    try:
        from reportlab.lib.enums import TA_RIGHT
        from reportlab.lib.pagesizes import LETTER
        from reportlab.lib.styles import ParagraphStyle
        from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer
    except ImportError:
        raise ValueError("making a PDF needs ReportLab: pip install -r requirements.txt") from None
    body = ParagraphStyle("body", fontName="Helvetica", fontSize=10.5, leading=15, spaceAfter=5)
    head = ParagraphStyle("head", parent=body, fontName="Helvetica-Bold", fontSize=16, leading=21, spaceAfter=10)
    total = ParagraphStyle("total", parent=body, fontName="Helvetica-Bold", fontSize=13, leading=18, alignment=TA_RIGHT, spaceBefore=8)
    odd = sorted({c for c in text if not _printable(c)})
    if odd:  # the built-in fonts would print a black box instead
        raise ValueError(f"the PDF font can't print {' '.join(odd)}")
    lines = text.strip().splitlines()
    title, _, note = lines[0].partition(" (")
    story = [Paragraph(escape(title), head)] + ([Paragraph("<b>" + escape(note.rstrip(")")) + "</b>", body)] if note else [])
    for line in lines[1:]:
        if not line.strip():
            story.append(Spacer(1, 7))
            continue
        shown = re.sub(r" {2,}", lambda m: "&nbsp;" * len(m[0]), escape(line.strip()))
        shown = re.sub(r"^(\d+\. [A-Z][\w -]*\.)", r"<b>\1</b>", shown)
        story.append(Paragraph(shown, total if line.startswith("TOTAL DUE") else body))
    SimpleDocTemplate(str(path), pagesize=LETTER, title=title, leftMargin=68, rightMargin=68, topMargin=64, bottomMargin=60).build(story)


def _printable(c):
    try:
        c.encode("cp1252")
        return True
    except UnicodeEncodeError:
        return False
