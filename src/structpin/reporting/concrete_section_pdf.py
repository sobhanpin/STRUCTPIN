"""PDF export for concrete-section mechanics reports."""

from structpin.services.concrete_section_analysis import (
    ConcreteSectionAnalysisReport, concrete_section_report_text,
)
from structpin.reporting.markdown_pdf import render_markdown_report_pdf


def render_concrete_section_pdf(report, path):
    if not isinstance(report, ConcreteSectionAnalysisReport):
        raise TypeError("report باید ConcreteSectionAnalysisReport باشد")
    return render_markdown_report_pdf(
        concrete_section_report_text(report), path,
        title=f"Concrete section mechanics — {report.section_name}",
        subject="Concrete section mechanics; design capacity NOT_VERIFIABLE",
        temp_prefix="structpin-concrete-",
    )
