"""PDF export for steel bolted-connection mechanics reports."""

from structpin.services.steel_connection_analysis import (
    SteelConnectionAnalysisReport, steel_connection_report_text,
)
from structpin.reporting.markdown_pdf import render_markdown_report_pdf


def render_steel_connection_pdf(report, path):
    if not isinstance(report, SteelConnectionAnalysisReport):
        raise TypeError("report باید SteelConnectionAnalysisReport باشد")
    return render_markdown_report_pdf(
        steel_connection_report_text(report), path,
        title=f"Steel connection mechanics — {report.connection_name}",
        subject="Steel connection mechanics; design capacity NOT_VERIFIABLE",
        temp_prefix="structpin-steel-connection-",
    )
