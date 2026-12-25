"""Shared PDF rendering for standalone Markdown engineering reports."""

import os
import tempfile
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from structpin.reporting.pdf_report import (
    FONT_BOLD, FONT_NAME, _Styles, _check_shaping_dependencies, _find_fonts, _shape,
)


def _table_from_markdown_row(lines, styles):
    rows = []
    for line in lines:
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if cells and all(set(cell) <= set("-:") for cell in cells):
            continue
        rows.append([Paragraph(_shape(escape(cell)), styles.cell) for cell in cells])
    if not rows:
        return None
    table = Table(rows, repeatRows=1, hAlign="LEFT")
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#dfe8f1")),
        ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#8aa0b4")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f5f8fb")]),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
    ]))
    return table


def render_markdown_report_pdf(markdown, path, *, title, subject, temp_prefix="structpin-report-"):
    """Render a UTF-8 Markdown engineering report atomically to a PDF."""
    if not isinstance(markdown, str) or not markdown.strip():
        raise ValueError("متن گزارش Markdown خالی یا نامعتبر است")
    if not isinstance(path, (str, os.PathLike)) or not os.fspath(path):
        raise ValueError("مسیر فایل PDF معتبر نیست")
    if not isinstance(title, str) or not title.strip() or not isinstance(subject, str):
        raise ValueError("عنوان یا موضوع گزارش معتبر نیست")
    _check_shaping_dependencies()
    regular, bold = _find_fonts()
    pdfmetrics.registerFont(TTFont(FONT_NAME, regular))
    pdfmetrics.registerFont(TTFont(FONT_BOLD, bold))
    styles = _Styles()
    story, pending_table = [], []

    def flush_table():
        if pending_table:
            table = _table_from_markdown_row(pending_table, styles)
            if table is not None:
                story.extend((table, Spacer(1, 2 * mm)))
            pending_table.clear()

    for raw_line in markdown.splitlines():
        line = raw_line.strip()
        if line.startswith("|"):
            pending_table.append(line)
            continue
        flush_table()
        if not line:
            story.append(Spacer(1, 1.5 * mm))
        elif line.startswith("# "):
            story.append(Paragraph(_shape(escape(line[2:])), styles.title))
        elif line.startswith("## "):
            story.append(Paragraph(_shape(escape(line[3:])), styles.h1))
        elif line.startswith("### "):
            story.append(Paragraph(_shape(escape(line[4:])), styles.h2))
        elif line.startswith("- "):
            story.append(Paragraph(_shape("• " + escape(line[2:])), styles.body))
        else:
            story.append(Paragraph(_shape(escape(line)), styles.body))
    flush_table()

    destination = os.path.abspath(os.fspath(path))
    folder = os.path.dirname(destination) or os.curdir
    os.makedirs(folder, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=f".{temp_prefix}", suffix=".pdf", dir=folder)
    os.close(fd)
    try:
        doc = SimpleDocTemplate(
            temporary, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm,
            topMargin=16 * mm, bottomMargin=18 * mm,
            title=title, author="STRUCTPIN", subject=subject,
        )
        doc.build(story)
        os.replace(temporary, destination)
    except Exception:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise
    return destination
