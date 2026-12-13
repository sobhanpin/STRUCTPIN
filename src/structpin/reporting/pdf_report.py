"""رندر گزارش مهندسی به PDF (reportlab). فقط محتوای ReportModel را می‌چیند؛ هیچ محاسبه‌ای ندارد.

- متن فارسی با arabic_reshaper و python-bidi شکل‌دهی و جهت‌دهی می‌شود (فونت DejaVu Sans).
- اگر فونت یونیکد پیدا نشود، رندر رد می‌شود (گزارش ناخوانا تولید نمی‌شود).
- هر نتیجهٔ غیر-verified فقط وضعیت و علت را نشان می‌دهد؛ هیچ عددی.
"""

import os

from reportlab.graphics.charts.lineplots import LinePlot
from reportlab.graphics.shapes import Drawing, String
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    KeepTogether, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle,
)

from structpin.services.engineering_report import REPORT_SCHEMA
from structpin.unit_names import FORCE, MOMENT

def _font_candidates():
    """ترتیب جست‌وجو: فونت همراه بسته (همیشه در دسترس)، سپس متغیر محیطی، سپس فونت‌های سیستم."""
    from structpin.resources import bundled_fonts_dir
    return (
        str(bundled_fonts_dir()),
        os.environ.get("STRUCTPIN_FONT_DIR", ""),
        "/usr/share/fonts/truetype/dejavu",
        "C:/Windows/Fonts",
    )


FONT_CANDIDATES = None   # جایگزین آزمون‌ها؛ None یعنی _font_candidates()
FONT_NAME = "STRUCTPIN-Sans"
FONT_BOLD = "STRUCTPIN-Sans-Bold"
RTL_MARK = "\u200f"


class ReportRenderError(RuntimeError):
    pass


def _find_fonts():
    candidates = _font_candidates() if FONT_CANDIDATES is None else FONT_CANDIDATES
    for folder in candidates:
        if not folder:
            continue
        regular = os.path.join(folder, "DejaVuSans.ttf")
        bold = os.path.join(folder, "DejaVuSans-Bold.ttf")
        if os.path.isfile(regular) and os.path.isfile(bold):
            return regular, bold
    raise ReportRenderError(
        "فونت یونیکد DejaVuSans پیدا نشد. متغیر STRUCTPIN_FONT_DIR را به پوشهٔ DejaVu تنظیم کنید."
    )


def _shape(text):
    """شکل‌دهی و جهت‌دهی متن فارسی برای نمایش صحیح در PDF؛ عدد و متن لاتین بدون تغییر می‌مانند."""
    import arabic_reshaper
    from bidi.algorithm import get_display
    return get_display(arabic_reshaper.reshape(str(text)))


class _Styles:
    def __init__(self):
        self.title = ParagraphStyle("title", fontName=FONT_BOLD, fontSize=20, leading=26, alignment=TA_CENTER,
                                    spaceAfter=8)
        self.subtitle = ParagraphStyle("sub", fontName=FONT_NAME, fontSize=11, leading=15, alignment=TA_CENTER,
                                       textColor=colors.HexColor("#333333"))
        self.h1 = ParagraphStyle("h1", fontName=FONT_BOLD, fontSize=13, leading=18, alignment=TA_RIGHT,
                                 spaceBefore=10, spaceAfter=6, textColor=colors.HexColor("#0b3c5d"))
        self.h2 = ParagraphStyle("h2", fontName=FONT_BOLD, fontSize=10.5, leading=14, alignment=TA_RIGHT,
                                 spaceBefore=6, spaceAfter=4)
        self.body = ParagraphStyle("body", fontName=FONT_NAME, fontSize=9, leading=13, alignment=TA_RIGHT)
        self.body_ltr = ParagraphStyle("bodyltr", fontName=FONT_NAME, fontSize=9, leading=13, alignment=TA_LEFT)
        self.small = ParagraphStyle("small", fontName=FONT_NAME, fontSize=7.5, leading=10, alignment=TA_LEFT)
        self.cell = ParagraphStyle("cell", fontName=FONT_NAME, fontSize=7.5, leading=9.5, alignment=TA_LEFT)
        self.cell_head = ParagraphStyle("cellh", fontName=FONT_BOLD, fontSize=7.5, leading=9.5, alignment=TA_CENTER)
        self.warning = ParagraphStyle("warn", fontName=FONT_BOLD, fontSize=8.5, leading=12, alignment=TA_RIGHT,
                                      textColor=colors.HexColor("#8a1c1c"))


def _num(value, digits=6):
    if value is None:
        return "—"
    return f"{value:.{digits}g}"


def _table(headers, rows, styles, col_widths=None):
    data = [[Paragraph(_shape(h), styles.cell_head) for h in headers]]
    for row in rows:
        data.append([Paragraph(_shape(c) if isinstance(c, str) else str(c), styles.cell) for c in row])
    table = Table(data, colWidths=col_widths, repeatRows=1, hAlign="LEFT")
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#dfe8f1")),
        ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#8aa0b4")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f5f8fb")]),
        ("LEFTPADDING", (0, 0), (-1, -1), 3), ("RIGHTPADDING", (0, 0), (-1, -1), 3),
    ]))
    return table


def _diagram(values, x_label, y_label, title):
    """نمودار خطی برداری از سری (x, مقدار). بدون داده، رسم نمی‌شود."""
    drawing = Drawing(170 * mm, 52 * mm)
    drawing.add(String(4, 44 * mm, _shape(title), fontName=FONT_BOLD, fontSize=8))
    plot = LinePlot()
    plot.x, plot.y = 14 * mm, 9 * mm
    plot.width, plot.height = 150 * mm, 30 * mm
    xs = [v[0] for v in values]
    ys = [v[1] for v in values]
    plot.data = [list(zip(xs, ys))]
    plot.lines[0].strokeColor = colors.HexColor("#0b3c5d")
    plot.lines[0].strokeWidth = 1.2
    plot.xValueAxis.valueMin = min(xs)
    plot.xValueAxis.valueMax = max(xs) if max(xs) > min(xs) else min(xs) + 1
    lo, hi = min(ys + [0.0]), max(ys + [0.0])
    span = (hi - lo) or 1.0
    plot.yValueAxis.valueMin = lo - 0.1 * span
    plot.yValueAxis.valueMax = hi + 0.1 * span
    plot.xValueAxis.labels.fontName = FONT_NAME
    plot.yValueAxis.labels.fontName = FONT_NAME
    plot.xValueAxis.labels.fontSize = 6
    plot.yValueAxis.labels.fontSize = 6
    plot.xValueAxis.labelTextFormat = "%.2f"
    plot.yValueAxis.labelTextFormat = "%.3g"
    drawing.add(plot)
    drawing.add(String(4, 2, _shape(f"{x_label} (m)  •  {y_label}"), fontName=FONT_NAME, fontSize=6))
    return drawing


def _check_shaping_dependencies():
    try:
        import arabic_reshaper  # noqa: F401
        import bidi.algorithm  # noqa: F401
    except ImportError as exc:
        raise ReportRenderError(
            "کتابخانه‌های شکل‌دهی فارسی نصب نیست (arabic-reshaper و python-bidi). "
            "با requirements-gui.txt نصب کنید."
        ) from exc


def render_pdf(model, path):
    """ساخت PDF از ReportModel در مسیر path. فونت یا مدل نامعتبر خطا می‌دهد؛ خروجی ناقص نوشته نمی‌شود."""
    if not hasattr(model, "results") or not hasattr(model, "summary"):
        raise ReportRenderError("ورودی گزارش معتبر نیست؛ ابتدا build_report را اجرا کنید")
    _check_shaping_dependencies()
    regular, bold = _find_fonts()
    pdfmetrics.registerFont(TTFont(FONT_NAME, regular))
    pdfmetrics.registerFont(TTFont(FONT_BOLD, bold))
    st = _Styles()
    story = []
    width = A4[0] - 36 * mm

    # ---- عنوان و هویت
    story += [Paragraph(_shape(model.title), st.title),
              Paragraph(_shape(f"پروژه: {model.project_name}"), st.subtitle),
              Spacer(1, 4 * mm)]
    ident = [
        ("پروژه", model.project_name),
        ("دیجست کامل تعریف", model.digest),
        ("دیجست ورودی‌های تحلیل", model.analysis_digest),
        ("دیجست ثبت واحد", model.unit_registry_sha256),
        ("زمان تولید", str(model.generated_at) if model.generated_at else "ثبت نشده (گزارش تکرارپذیر)"),
        ("موتور تحلیل", model.solver),
    ]
    story.append(_table(["مورد", "مقدار"], ident, st, [45 * mm, width - 45 * mm]))
    s = model.summary
    story.append(Spacer(1, 3 * mm))
    story.append(Paragraph(_shape(
        f"خلاصه: {s['verified']} نتیجهٔ معتبر و جاری از {s['verified'] + s['not_verified']}؛ "
        f"{s['not_verified']} نتیجهٔ غیرمعتبر (بدون عدد)"), st.body))

    # ---- واحدها و قرارداد علامت
    story.append(Paragraph(_shape("۱. واحدها و قرارداد علامت"), st.h1))
    story.append(Paragraph(_shape(
        f"واحدها: طول {model.units['length']}، نیرو {model.units['force']}، تنش {model.units['stress']}، "
        f"لنگر {model.units['force']}·{model.units['length']}."), st.body))
    for line in model.sign_conventions:
        story.append(Paragraph(_shape("• " + line), st.body))

    # ---- خلاصهٔ مدل
    story.append(Paragraph(_shape("۲. خلاصهٔ مدل"), st.h1))
    summary_rows = [("گره", s["nodes"]), ("عضو", s["members"]), ("تکیه‌گاه", s["supports"]),
                    ("مصالح", s["materials"]), ("مقطع", s["sections"]), ("الگوی بار", s["cases"]),
                    ("ترکیب بار", s["combinations"]), ("رکورد فولاد", s["steel_records"])]
    story.append(_table(["موجودیت", "تعداد"], summary_rows, st, [60 * mm, 40 * mm]))
    if model.validation:
        story.append(Paragraph(_shape("اعتبارسنجی مدل:"), st.h2))
        for sev, code, msg in model.validation:
            story.append(Paragraph(_shape(f"[{sev}] {msg}"), st.body))

    # ---- مصالح و مقاطع (داده‌های ورودی کاربر)
    story.append(Paragraph(_shape("۳. مصالح و مقاطع (ورودی کاربر؛ منبع رسمی ندارد)"), st.h1))
    story.append(_table(["مصالح", "E (Pa)", "ν", "α (1/K)", "ρ (kg/m³)"],
                        [(n, _num(e), _num(v), _num(a), _num(r)) for n, e, v, a, r in model.materials] or
                        [("—", "—", "—", "—", "—")], st))
    story.append(Spacer(1, 2 * mm))
    story.append(_table(["مقطع", "A (m²)", "Iy (m⁴)", "Iz (m⁴)", "J (m⁴)"],
                        [(n, _num(a), _num(y), _num(z), _num(j)) for n, a, y, z, j in model.sections] or
                        [("—", "—", "—", "—", "—")], st))

    # ---- گره، عضو، تکیه‌گاه
    story.append(Paragraph(_shape("۴. گره‌ها، اعضا و تکیه‌گاه‌ها"), st.h1))
    story.append(_table(["گره", "X (m)", "Y (m)", "Z (m)"],
                        [(n, _num(x), _num(y), _num(z)) for n, x, y, z in model.nodes], st))
    story.append(Spacer(1, 2 * mm))
    story.append(_table(["عضو", "گره i", "گره j", "طول (m)", "مصالح", "مقطع"],
                        [(m, i, j, _num(L), mat, sec) for m, i, j, L, mat, sec in model.members] or
                        [("—", "—", "—", "—", "—", "—")], st))
    story.append(Spacer(1, 2 * mm))
    flag_names = ("ux", "uy", "uz", "rx", "ry", "rz")
    story.append(_table(["گره", *flag_names],
                        [(n, *["✓" if b else "—" for b in f]) for n, f in model.supports] or
                        [("—", *["—"] * 6)], st))

    # ---- بارگذاری
    story.append(Paragraph(_shape("۵. الگوهای بار و ترکیب‌ها"), st.h1))
    story.append(_table(["الگوی بار", "بار گرهی", "بار گسترده عضو", "بار متمرکز عضو"],
                        [(c, n, u, p) for c, n, u, p in model.cases] or [("—", "—", "—", "—")], st))
    if model.combinations:
        story.append(Spacer(1, 2 * mm))
        rows = [(c, " + ".join(f"{f:g}×{case}" for case, f in fs)) for c, fs in model.combinations]
        story.append(_table(["ترکیب", "تعریف (ضرایب عددی کاربر؛ ضرایب آیین‌نامه‌ای نیست)"], rows, st))

    # ---- وضعیت تحلیل و تازگی
    story.append(Paragraph(_shape("۶. وضعیت تحلیل، تازگی و سابقه"), st.h1))
    story.append(_table(["نتیجه", "نوع", "وضعیت", "سابقه و علت"],
                        [(r.name, r.kind, r.status, r.reason) for r in model.results] or
                        [("—", "—", "—", "—")], st))
    story.append(Paragraph(_shape(model.solver), st.small))

    # ---- نتایج معتبر
    story.append(Paragraph(_shape("۷. نتایج تحلیل (فقط معتبر و جاری)"), st.h1))
    verified = [r for r in model.results if r.status == "verified"]
    if not verified:
        story.append(Paragraph(_shape("هیچ نتیجهٔ معتبر و جاری برای نمایش وجود ندارد."), st.warning))
    for r in model.results:
        block = [Paragraph(_shape(f"{r.name} ({r.kind}) — {r.status}: {r.reason}"), st.h2)]
        if r.status == "verified":
            block.append(Paragraph(_shape(
                f"بیشینهٔ قدر مطلق تغییرمکان: {_num(r.max_displacement[0])} "
                f"در گره {r.max_displacement[1]} مؤلفهٔ {r.max_displacement[2]} "
                f"(m برای انتقال، rad برای دوران)."), st.body))
            block.append(_table(["گره", "ux (m)", "uy (m)", "uz (m)", "rx (rad)", "ry (rad)", "rz (rad)"],
                                [(n, *[_num(v) for v in vals]) for n, vals in r.displacements], st))
            if r.reactions:
                block.append(Paragraph(_shape("واکنش تکیه‌گاهی (N و N·m؛ جهت سراسری):"), st.h2))
                block.append(_table(["گره", "Fx (N)", "Fy (N)", "Fz (N)", "Mx (N·m)", "My (N·m)", "Mz (N·m)"],
                                    [(n, *[_num(v) for v in vals]) for n, vals in r.reactions], st))
            ends = []
            for m, qi, qj in r.end_actions:
                ends.append((m, "i", *[_num(v) for v in qi]))
                ends.append((m, "j", *[_num(v) for v in qj]))
            block.append(Paragraph(_shape("نیروهای انتهای عضو (دستگاه محلی؛ N و N·m):"), st.h2))
            block.append(_table(["عضو", "انتها", FORCE, "Vy", "Vz", "T", "My", "Mz"], ends, st))
            for w in r.warnings:
                block.append(Paragraph(_shape("هشدار موتور: " + w), st.warning))
        else:
            block.append(Paragraph(_shape("هیچ عددی از این نتیجه گزارش نمی‌شود."), st.warning))
        story.append(KeepTogether(block[:2]))
        story.extend(block[2:])

    # ---- نمودار برش و لنگر
    story.append(PageBreak())
    story.append(Paragraph(_shape("۸. نمودار نیروهای داخلی (فقط نتیجه‌های معتبر)"), st.h1))
    story.append(Paragraph(_shape(
        "برش V = Vy یا Vz؛ لنگر M با قرارداد کشش پایین مثبت (+Mz در صفحهٔ xy، −My در صفحهٔ xz). "
        "مقادیر روی ایستگاه‌ها محاسبه شده‌اند؛ بیشینهٔ قدر مطلق و محل آن زیر هر نمودار آمده است."), st.body))
    if not model.diagrams:
        story.append(Paragraph(_shape("نمودار قابل نمایش نیست: نتیجهٔ معتبر و جاری وجود ندارد."), st.warning))
    for d in model.diagrams:
        for label, key in (("برش V", 2), ("لنگر M", 3)):
            series = [(row[0], row[key]) for row in d.stations]
            g = d.governing
            gval = g["max_abs_shear"] if key == 2 else g["max_abs_moment"]
            gx = g["shear_at_x"] if key == 2 else g["moment_at_x"]
            gside = g["shear_side"] if key == 2 else g["moment_side"]
            title = f"{d.result} — عضو {d.member} — {label} — {d.label}"
            chart = _diagram(series, "x", FORCE if key == 2 else MOMENT, title)
            caption = Paragraph(_shape(
                f"بیشینهٔ قدر مطلق {label}: {_num(gval)} "
                f"{'N' if key == 2 else 'N·m'} در x = {_num(gx, 4)} m ({gside})."), st.small)
            story.append(KeepTogether([chart, caption]))

    # ---- پوشش نیاز
    story.append(Paragraph(_shape("۹. پوشش نیاز اعضا (Demand Envelope)"), st.h1))
    for e in model.envelopes:
        block = [Paragraph(_shape(f"عضو {e.member}: {e.reason}"), st.h2)]
        if e.complete:
            rows = [(lbl, _num(v), u, c or "—", _num(x, 4) if x is not None else "—", sd or "—")
                    for lbl, v, u, c, x, sd in e.rows]
            block.append(_table(["کمیت", "مقدار", "واحد", "حالت بار/ترکیب حاکم", "x (m)", "حد"], rows, st))
            block.append(Paragraph(_shape("علامت N: کشش مثبت. |V| و |M| قدر مطلق‌اند."), st.small))
        story.append(KeepTogether(block))

    # ---- فولاد: رکورد و تقاضا-ظرفیت
    story.append(PageBreak())
    story.append(Paragraph(_shape("۱۰. عضو فولادی: رکورد و وضعیت تقاضا-ظرفیت"), st.h1))
    story.append(Paragraph(_shape(
        "ظرفیت‌ها از منبع رسمی و Verified خوانده می‌شوند. این گزارش هیچ ضابطهٔ آیین‌نامه‌ای را اجرا نمی‌کند. "
        "هر حالت حدی بدون منبع رسمی NOT_VERIFIABLE است و هرگز PASS یا FAIL نیست."), st.body))
    for sr in model.steel:
        block = [Paragraph(_shape(f"عضو {sr.member}"), st.h2)]
        if sr.record:
            rec = sr.record
            block.append(_table(["مقطع", "مصالح", "L_eff,y (m)", "L_eff,z (m)", "مهار y", "مهار z", "مهار پیچشی", "محور"],
                                [(rec["section"], rec["material"], _num(rec["effective_length_y"]),
                                  _num(rec["effective_length_z"]), "✓" if rec["lateral_brace_y"] else "—",
                                  "✓" if rec["lateral_brace_z"] else "—",
                                  "✓" if rec["end_torsion_restraint"] else "—", rec["reference"])], st))
        else:
            block.append(Paragraph(_shape("رکورد فولاد برای این عضو ثبت نشده است."), st.warning))
        for issue in sr.record_issues:
            block.append(Paragraph(_shape(issue), st.warning))
        block.append(Paragraph(_shape(f"حکم کلی: {sr.verdict}"), st.h2))
        for reason in sr.reasons:
            block.append(Paragraph(_shape("• " + reason), st.body))
        rows = [(title, _num(dem), du, dc or "—", "NOT_VERIFIABLE" if cap is None else _num(cap),
                 status, reason) for title, dem, du, dc, cap, status, reason in sr.rows]
        block.append(_table(["حالت حدی", "تقاضا", "واحد", "حالت بار", "ظرفیت", "وضعیت", "دلیل"], rows, st))
        if sr.slenderness:
            srows = [(axis, _num(v["radius_of_gyration_m"]), _num(v["effective_length_m"]),
                      _num(v["slenderness"]), "NOT_VERIFIABLE") for axis, v in sr.slenderness.items()]
            block.append(Paragraph(_shape("ابعاد هندسی مشتق‌شده (مکانیک محض؛ حد مجاز از مدرک رسمی است):"), st.h2))
            block.append(_table(["محور", "r (m)", "L_eff (m)", "L_eff / r", "حد مجاز"], srows, st))
        for trace in sr.traces:
            if trace:
                block.append(Paragraph(_shape(
                    f"ردیابی تقاضا: نتیجه {trace['result']}؛ اثر انگشت تحلیل {trace['analysis_fingerprint']}؛ "
                    f"x = {_num(trace['x_m'], 4)} m ({trace['side']}؛ {trace['sign_convention']})"), st.small))
                break
        if sr.provision_note:
            block.append(Paragraph(_shape("وضعیت مدرک رسمی: " + sr.provision_note), st.warning))
        story.append(KeepTogether(block[:3]))
        story.extend(block[3:])

    # ---- هشدارها و محدودیت‌ها
    story.append(Paragraph(_shape("۱۱. هشدارها، محدودیت‌ها و محدودهٔ اعتبار"), st.h1))
    for w in model.warnings:
        story.append(Paragraph(_shape("• " + w), st.warning))
    for line in model.limitations:
        story.append(Paragraph(_shape("• " + line), st.body))

    def _footer(canvas, doc):
        canvas.saveState()
        canvas.setFont(FONT_NAME, 7)
        canvas.drawString(18 * mm, 10 * mm, _shape(f"{model.project_name} — دیجست {model.analysis_digest[:12]}…"))
        canvas.drawRightString(A4[0] - 18 * mm, 10 * mm, _shape(f"صفحه {doc.page}"))
        canvas.restoreState()

    doc = SimpleDocTemplate(path, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm,
                            topMargin=16 * mm, bottomMargin=18 * mm,
                            title=model.title, author="STRUCTPIN", subject=REPORT_SCHEMA)
    doc.build(story, onFirstPage=_footer, onLaterPages=_footer)
    return path
