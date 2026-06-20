"""
Professional PDF report generator for EcoPrompt+.

Uses ReportLab to produce a multi-section sustainability analysis
report complete with tables, colour-coded scores, and page footers.
"""

import io
from datetime import datetime
from typing import Any

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import (
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from utils.helpers import score_to_grade

# ---------------------------------------------------------------------------
# Colour palette
# ---------------------------------------------------------------------------
DARK_BLUE = colors.HexColor("#1a1a2e")
GREEN = colors.HexColor("#10b981")
RED = colors.HexColor("#ef4444")
LIGHT_GREY = colors.HexColor("#f3f4f6")
WHITE = colors.white

# ---------------------------------------------------------------------------
# Reusable paragraph styles
# ---------------------------------------------------------------------------
_BASE_STYLES = getSampleStyleSheet()

TITLE_STYLE = ParagraphStyle(
    "ReportTitle",
    parent=_BASE_STYLES["Title"],
    fontName="Helvetica-Bold",
    fontSize=22,
    textColor=DARK_BLUE,
    spaceAfter=6,
)

SECTION_STYLE = ParagraphStyle(
    "SectionHeader",
    parent=_BASE_STYLES["Heading2"],
    fontName="Helvetica-Bold",
    fontSize=14,
    textColor=DARK_BLUE,
    spaceBefore=16,
    spaceAfter=8,
)

BODY_STYLE = ParagraphStyle(
    "BodyText",
    parent=_BASE_STYLES["BodyText"],
    fontName="Helvetica",
    fontSize=10,
    leading=14,
    spaceAfter=4,
)

BOLD_BODY_STYLE = ParagraphStyle(
    "BoldBody",
    parent=BODY_STYLE,
    fontName="Helvetica-Bold",
)

GRADE_STYLE = ParagraphStyle(
    "GradeStyle",
    parent=_BASE_STYLES["Title"],
    fontName="Helvetica-Bold",
    fontSize=48,
    alignment=1,  # centre
    textColor=GREEN,
    spaceBefore=12,
    spaceAfter=12,
)


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _safe_get(data: dict, *keys: str, default: Any = None) -> Any:
    """Walk nested dicts safely, returning *default* on any missing key."""
    current = data
    for key in keys:
        if not isinstance(current, dict):
            return default
        current = current.get(key, default)
    return current


def _wrap(text: str, style: ParagraphStyle | None = None) -> Paragraph:
    """Wrap *text* in a ReportLab ``Paragraph`` with proper XML escaping."""
    safe = (
        str(text)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )
    return Paragraph(safe, style or BODY_STYLE)


def _score_color(score: float) -> colors.HexColor:
    """Return green for good scores, red for poor ones."""
    if score >= 70:
        return GREEN
    if score >= 50:
        return colors.HexColor("#f59e0b")  # amber
    return RED


def _build_table(
    data_rows: list[list[str]],
    col_widths: list[float] | None = None,
) -> Table:
    """Build a ReportLab ``Table`` with alternating row shading."""
    wrapped: list[list[Paragraph]] = []
    for i, row in enumerate(data_rows):
        style = BOLD_BODY_STYLE if i == 0 else BODY_STYLE
        wrapped.append([_wrap(cell, style) for cell in row])

    table = Table(wrapped, colWidths=col_widths, hAlign="LEFT")
    base_style: list[tuple] = [
        ("BACKGROUND", (0, 0), (-1, 0), DARK_BLUE),
        ("TEXTCOLOR", (0, 0), (-1, 0), WHITE),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 10),
        ("BOTTOMPADDING", (0, 0), (-1, 0), 8),
        ("TOPPADDING", (0, 0), (-1, 0), 8),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
    ]
    # Alternating row colours
    for idx in range(1, len(data_rows)):
        bg = LIGHT_GREY if idx % 2 == 0 else WHITE
        base_style.append(("BACKGROUND", (0, idx), (-1, idx), bg))

    table.setStyle(TableStyle(base_style))
    return table


def _section_header(title: str) -> list:
    """Return flowables for a coloured section header with underline."""
    line_table = Table(
        [[""]],
        colWidths=[6.5 * inch],
        rowHeights=[2],
    )
    line_table.setStyle(
        TableStyle([("BACKGROUND", (0, 0), (-1, -1), DARK_BLUE)])
    )
    return [Paragraph(title, SECTION_STYLE), line_table, Spacer(1, 6)]


# ---------------------------------------------------------------------------
# Footer callback
# ---------------------------------------------------------------------------

def _footer(canvas, doc) -> None:  # type: ignore[override]
    """Draw a footer with branding and page number on every page."""
    canvas.saveState()
    canvas.setFont("Helvetica", 8)
    canvas.setFillColor(colors.grey)
    canvas.drawString(
        inch,
        0.5 * inch,
        f"Generated by EcoPrompt+ | Page {doc.page}",
    )
    canvas.restoreState()


# ---------------------------------------------------------------------------
# Section builders — each returns a list[Flowable] (or empty list)
# ---------------------------------------------------------------------------

def _build_header(data: dict) -> list:
    """Title, date, and horizontal rule."""
    elements: list = []
    elements.append(Paragraph("EcoPrompt+ Analysis Report", TITLE_STYLE))
    date_str = datetime.now().strftime("%B %d, %Y at %I:%M %p")
    elements.append(_wrap(f"Report generated on {date_str}"))
    elements.append(Spacer(1, 4))
    line = Table([[""]],  colWidths=[6.5 * inch], rowHeights=[2])
    line.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), DARK_BLUE)]))
    elements.append(line)
    elements.append(Spacer(1, 12))
    return elements


def _build_executive_summary(data: dict) -> list:
    """High-level overview: scores, finding count, short narrative."""
    elements: list = _section_header("Executive Summary")

    ai = _safe_get(data, "ai_review", default={})
    analysis = _safe_get(data, "analysis_result", default={})

    quality_score = _safe_get(ai, "quality_score", default=None)
    sustainability_score = _safe_get(ai, "sustainability_score", default=None)

    findings = _safe_get(analysis, "findings", default=[])
    finding_count = len(findings) if isinstance(findings, list) else 0

    rows = [["Metric", "Value"]]
    if quality_score is not None:
        rows.append(["Overall Quality Score", f"{quality_score}/100"])
    if sustainability_score is not None:
        rows.append(["Sustainability Score", f"{sustainability_score}/100"])
    rows.append(["Key Findings", str(finding_count)])

    if rows:
        elements.append(_build_table(rows, col_widths=[3 * inch, 3.5 * inch]))
        elements.append(Spacer(1, 8))

    # Short narrative
    summary_parts: list[str] = []
    if quality_score is not None:
        grade = score_to_grade(quality_score)
        summary_parts.append(
            f"The analysed code received an overall quality grade of {grade}."
        )
    if finding_count:
        summary_parts.append(
            f"A total of {finding_count} finding(s) were identified during static analysis."
        )
    if sustainability_score is not None:
        if sustainability_score >= 70:
            summary_parts.append(
                "The code demonstrates good sustainability practices."
            )
        else:
            summary_parts.append(
                "There is significant room to improve the code's sustainability footprint."
            )

    if summary_parts:
        elements.append(_wrap(" ".join(summary_parts)))
    elements.append(Spacer(1, 6))
    return elements


def _build_code_analysis(data: dict) -> list:
    """Findings grouped by severity, pylint score, maintainability index."""
    analysis = _safe_get(data, "analysis_result")
    if not analysis:
        return []

    elements: list = _section_header("Code Analysis")

    # Pylint score & maintainability
    pylint_score = _safe_get(analysis, "pylint_score")
    mi = _safe_get(analysis, "maintainability_index")

    if pylint_score is not None or mi is not None:
        rows = [["Metric", "Value"]]
        if pylint_score is not None:
            rows.append(["Pylint Score", f"{pylint_score}/10"])
        if mi is not None:
            rows.append(["Maintainability Index", f"{mi}/100"])
        elements.append(_build_table(rows, col_widths=[3 * inch, 3.5 * inch]))
        elements.append(Spacer(1, 8))

    # Findings list sorted by severity
    findings = _safe_get(analysis, "findings", default=[])
    if isinstance(findings, list) and findings:
        severity_order = {"error": 0, "warning": 1, "info": 2}
        sorted_findings = sorted(
            findings,
            key=lambda f: severity_order.get(
                str(_safe_get(f, "severity", default="info")).lower(), 3
            ),
        )
        rows = [["Severity", "Line", "Message"]]
        for finding in sorted_findings:
            sev = str(_safe_get(finding, "severity", default="info")).upper()
            line = str(_safe_get(finding, "line", default="-"))
            msg = str(_safe_get(finding, "message", default=""))
            rows.append([sev, line, msg])
        elements.append(
            _build_table(rows, col_widths=[1.2 * inch, 0.8 * inch, 4.5 * inch])
        )

    elements.append(Spacer(1, 6))
    return elements


def _build_runtime_metrics(data: dict) -> list:
    """Table with runtime, memory usage, and execution status."""
    execution = _safe_get(data, "execution_result")
    if not execution:
        return []

    elements: list = _section_header("Runtime Metrics")

    rows = [["Metric", "Value"]]
    runtime = _safe_get(execution, "runtime")
    if runtime is not None:
        rows.append(["Runtime", f"{runtime:.4f} s"])

    memory = _safe_get(execution, "memory_usage")
    if memory is not None:
        rows.append(["Memory Usage", f"{memory:.2f} MB"])

    status = _safe_get(execution, "status", default="Unknown")
    rows.append(["Execution Status", str(status)])

    error = _safe_get(execution, "error")
    if error:
        rows.append(["Error", str(error)[:200]])

    elements.append(_build_table(rows, col_widths=[3 * inch, 3.5 * inch]))
    elements.append(Spacer(1, 6))
    return elements


def _build_carbon_metrics(data: dict) -> list:
    """Emissions, energy, duration, and sustainability rating."""
    carbon = _safe_get(data, "carbon_metrics")
    if not carbon:
        return []

    elements: list = _section_header("Carbon Metrics")

    rows = [["Metric", "Value"]]
    emissions = _safe_get(carbon, "emissions")
    if emissions is not None:
        rows.append(["Emissions", f"{emissions:.6f} gCO2"])

    energy = _safe_get(carbon, "energy")
    if energy is not None:
        rows.append(["Energy Consumed", f"{energy:.6f} kWh"])

    duration = _safe_get(carbon, "duration")
    if duration is not None:
        rows.append(["Duration", f"{duration:.4f} s"])

    rating = _safe_get(carbon, "sustainability_rating")
    if rating is not None:
        rows.append(["Sustainability Rating", str(rating)])

    elements.append(_build_table(rows, col_widths=[3 * inch, 3.5 * inch]))
    elements.append(Spacer(1, 6))
    return elements


def _build_ai_review(data: dict) -> list:
    """Scores, issues, and recommendations from the AI review."""
    ai = _safe_get(data, "ai_review")
    if not ai:
        return []

    elements: list = _section_header("AI Review")

    # Score table
    score_keys = [
        ("quality_score", "Quality"),
        ("maintainability_score", "Maintainability"),
        ("security_score", "Security"),
        ("sustainability_score", "Sustainability"),
    ]
    rows = [["Category", "Score"]]
    for key, label in score_keys:
        val = _safe_get(ai, key)
        if val is not None:
            rows.append([label, f"{val}/100"])
    if len(rows) > 1:
        elements.append(_build_table(rows, col_widths=[3 * inch, 3.5 * inch]))
        elements.append(Spacer(1, 8))

    # Issues
    issues = _safe_get(ai, "issues", default=[])
    if isinstance(issues, list) and issues:
        elements.append(Paragraph("Issues Identified:", BOLD_BODY_STYLE))
        for issue in issues:
            elements.append(_wrap(f"  \u2022  {issue}"))
        elements.append(Spacer(1, 6))

    # Recommendations
    recs = _safe_get(ai, "recommendations", default=[])
    if isinstance(recs, list) and recs:
        elements.append(Paragraph("Recommendations:", BOLD_BODY_STYLE))
        for rec in recs:
            elements.append(_wrap(f"  \u2022  {rec}"))

    elements.append(Spacer(1, 6))
    return elements


def _build_optimization(data: dict) -> list:
    """Improvements list, before/after comparison, and savings."""
    opt = _safe_get(data, "optimization_result")
    if not opt:
        return []

    elements: list = _section_header("Optimization Results")

    # Improvements list
    improvements = _safe_get(opt, "improvements", default=[])
    if isinstance(improvements, list) and improvements:
        elements.append(Paragraph("Improvements Applied:", BOLD_BODY_STYLE))
        for item in improvements:
            elements.append(_wrap(f"  \u2022  {item}"))
        elements.append(Spacer(1, 8))

    # Before / after comparison
    before = _safe_get(opt, "before", default={})
    after = _safe_get(opt, "after", default={})
    if before and after:
        rows = [["Metric", "Before", "After", "Savings"]]
        all_keys = set(list(before.keys()) + list(after.keys()))
        for key in sorted(all_keys):
            b_val = before.get(key)
            a_val = after.get(key)
            if b_val is not None and a_val is not None:
                try:
                    b_num = float(b_val)
                    a_num = float(a_val)
                    if b_num != 0:
                        saving = ((b_num - a_num) / b_num) * 100
                        rows.append([
                            key,
                            f"{b_num:.4f}",
                            f"{a_num:.4f}",
                            f"{saving:.1f}%",
                        ])
                    else:
                        rows.append([key, str(b_val), str(a_val), "N/A"])
                except (ValueError, TypeError):
                    rows.append([key, str(b_val), str(a_val), "-"])

        if len(rows) > 1:
            elements.append(
                _build_table(
                    rows,
                    col_widths=[1.8 * inch, 1.5 * inch, 1.5 * inch, 1.2 * inch],
                )
            )

    elements.append(Spacer(1, 6))
    return elements


def _build_final_score(data: dict) -> list:
    """Large overall sustainability grade."""
    ai = _safe_get(data, "ai_review", default={})
    quality = _safe_get(ai, "quality_score")
    sustainability = _safe_get(ai, "sustainability_score")

    if quality is None and sustainability is None:
        return []

    # Average available scores for a combined grade
    scores = [s for s in (quality, sustainability) if s is not None]
    overall = sum(scores) / len(scores) if scores else 0
    grade = score_to_grade(overall)

    color = _score_color(overall)
    grade_style = ParagraphStyle(
        "DynamicGrade",
        parent=GRADE_STYLE,
        textColor=color,
    )

    elements: list = _section_header("Final Sustainability Grade")
    elements.append(Paragraph(grade, grade_style))
    elements.append(
        _wrap(f"Overall score: {overall:.1f}/100")
    )
    elements.append(Spacer(1, 6))
    return elements


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def generate_report(data: dict) -> io.BytesIO:
    """Generate a professional PDF report from analysis results.

    Args:
        data: Dictionary containing analysis results.  Expected keys
            (all optional): ``code``, ``execution_result``,
            ``analysis_result``, ``ai_review``, ``carbon_metrics``,
            ``optimization_result``.

    Returns:
        An ``io.BytesIO`` buffer containing the finished PDF, seeked
        back to position 0 and ready for download.
    """
    buffer = io.BytesIO()

    doc = SimpleDocTemplate(
        buffer,
        pagesize=letter,
        topMargin=0.75 * inch,
        bottomMargin=0.75 * inch,
        leftMargin=0.75 * inch,
        rightMargin=0.75 * inch,
        title="EcoPrompt+ Analysis Report",
        author="EcoPrompt+",
    )

    # Assemble all sections
    story: list = []
    story.extend(_build_header(data))
    story.extend(_build_executive_summary(data))
    story.extend(_build_code_analysis(data))
    story.extend(_build_runtime_metrics(data))
    story.extend(_build_carbon_metrics(data))
    story.extend(_build_ai_review(data))
    story.extend(_build_optimization(data))
    story.extend(_build_final_score(data))

    doc.build(story, onFirstPage=_footer, onLaterPages=_footer)
    buffer.seek(0)
    return buffer
