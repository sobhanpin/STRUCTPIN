"""PDF export for steel member mechanics and design-readiness reports."""
from structpin.services.steel_design import steel_member_report_text
from structpin.reporting.markdown_pdf import render_markdown_report_pdf


def render_steel_member_pdf(report, path, issues_text=""):
    return render_markdown_report_pdf(
        steel_member_report_text(report, issues_text), path,
        title=f"Steel member report — {report.member}",
        subject="Steel member demand and mechanics; design capacities NOT_VERIFIABLE",
        temp_prefix="structpin-steel-member-",
    )
