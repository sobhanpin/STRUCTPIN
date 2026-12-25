"""Standalone PDF rendering for a concrete-section mechanics report.

This renderer formats an existing mechanics report; it does not calculate capacity.
"""

import os
import tempfile
from xml.sax.saxutils import escape

from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from reportlab.lib import colors

from structpin.reporting.pdf_report import (
    FONT_BOLD, FONT_NAME, _Styles, _check_shaping_dependencies, _find_fonts, _shape,
)
from structpin.services.concrete_section_analysis import (
    ConcreteSectionAnalysisReport, concrete_section_report_text,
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


def render_concrete_section_pdf(report, path):
    """Render a concrete mechanics report atomically to a PDF file."""
    if not isinstance(report, ConcreteSectionAnalysisReport):
        raise TypeError("report باید ConcreteSectionAnalysisReport باشد")
    if not isinstance(path, (str, os.PathLike)) or not os.fspath(path):
        raise ValueError("مسیر فایل PDF معتبر نیست")
    _check_shaping_dependencies()
    regular, bold = _find_fonts()
    pdfmetrics.registerFont(TTFont(FONT_NAME, regular))
    pdfmetrics.registerFont(TTFont(FONT_BOLD, bold))
    styles = _Styles()
    markdown = concrete_section_report_text(report)
    story = []
    pending_table = []

    def flush_table():
        if pending_table:
            table = _table_from_markdown_row(pending_table, styles)
            if table is not None:
                story.append(table)
                story.append(Spacer(1, 2 * mm))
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
    fd, temporary = tempfile.mkstemp(prefix=".structpin-concrete-", suffix=".pdf", dir=folder)
    os.close(fd)
    try:
        doc = SimpleDocTemplate(
            temporary, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm,
            topMargin=16 * mm, bottomMargin=18 * mm,
            title=f"Concrete section mechanics — {report.section_name}",
            author="STRUCTPIN", subject="Concrete section mechanics; design capacity NOT_VERIFIABLE",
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
