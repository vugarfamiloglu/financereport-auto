"""PDF report rendering with ReportLab.

ReportLab is used (rather than the named pdfkit/wkhtmltopdf, which needs a system
binary) because it is pure-Python, dependency-free and purpose-built for the
precise tabular layout financial statements need — with embedded company logo
and an authorised signature block.
"""

from __future__ import annotations

import io
from datetime import date

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from reports.services.finance import Report

INK = colors.HexColor("#13203A")
GREEN = colors.HexColor("#1F6F5C")
GOLD = colors.HexColor("#B8893B")
PAPER = colors.HexColor("#F4EFE3")
LINE = colors.HexColor("#D9D2C2")
OXBLOOD = colors.HexColor("#7B2D3A")


def _money(value: float, symbol: str) -> str:
    value = float(value or 0)
    sign = "-" if value < 0 else ""
    return f"{sign}{symbol}{abs(value):,.2f}"


def _styles():
    ss = getSampleStyleSheet()
    return {
        "company": ParagraphStyle("company", parent=ss["Title"], fontName="Helvetica-Bold", fontSize=20, textColor=INK, spaceAfter=2),
        "subtitle": ParagraphStyle("subtitle", parent=ss["Normal"], fontName="Helvetica-Oblique", fontSize=11, textColor=GOLD),
        "meta": ParagraphStyle("meta", parent=ss["Normal"], fontSize=9, textColor=INK),
        "section": ParagraphStyle("section", parent=ss["Heading2"], fontName="Helvetica-Bold", fontSize=12.5, textColor=GREEN, spaceBefore=12, spaceAfter=4),
        "sign": ParagraphStyle("sign", parent=ss["Normal"], fontSize=10, textColor=INK),
    }


def _statement_table(rows: list[tuple[str, float]], symbol: str, total_rows: set[int]) -> Table:
    data = [[label, _money(value, symbol)] for label, value in rows]
    table = Table(data, colWidths=[110 * mm, 55 * mm])
    style = [
        ("FONTNAME", (0, 0), (-1, -1), "Helvetica"),
        ("FONTSIZE", (0, 0), (-1, -1), 9.5),
        ("ALIGN", (1, 0), (1, -1), "RIGHT"),
        ("TEXTCOLOR", (0, 0), (-1, -1), INK),
        ("LINEBELOW", (0, 0), (-1, -2), 0.4, LINE),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]
    for r in total_rows:
        style += [
            ("FONTNAME", (0, r), (-1, r), "Helvetica-Bold"),
            ("BACKGROUND", (0, r), (-1, r), PAPER),
            ("LINEABOVE", (0, r), (-1, r), 0.8, GREEN),
        ]
    table.setStyle(TableStyle(style))
    return table


def _section_header(title: str, currency: str) -> Table:
    t = Table([[title, currency]], colWidths=[110 * mm, 55 * mm])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), GREEN),
        ("TEXTCOLOR", (0, 0), (-1, -1), colors.white),
        ("FONTNAME", (0, 0), (-1, -1), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("ALIGN", (1, 0), (1, -1), "RIGHT"),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
    ]))
    return t


def build_pdf(report: Report) -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, topMargin=18 * mm, bottomMargin=18 * mm,
                            leftMargin=20 * mm, rightMargin=20 * mm, title=f"{report.company.name} — {report.period.label}")
    st = _styles()
    sym = _currency_symbol(report.currency)
    flow = []

    # Header with optional logo
    header_left = []
    header_left.append(Paragraph(report.company.name, st["company"]))
    header_left.append(Paragraph(f"Financial Report · {report.period.label}", st["subtitle"]))
    meta = report.company.legal_name or report.company.name
    if report.company.tax_id:
        meta += f" · Tax ID {report.company.tax_id}"
    header_left.append(Paragraph(f"{meta} · Base currency {report.currency}", st["meta"]))

    logo_cell = ""
    if report.company.logo and getattr(report.company.logo, "path", None):
        try:
            logo_cell = Image(report.company.logo.path, width=22 * mm, height=22 * mm)
        except Exception:
            logo_cell = ""
    header = Table([[header_left, logo_cell]], colWidths=[135 * mm, 30 * mm])
    header.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("ALIGN", (1, 0), (1, 0), "RIGHT")]))
    flow.append(header)
    flow.append(Spacer(1, 6 * mm))

    # Income statement
    flow.append(Paragraph("Income Statement", st["section"]))
    inc_rows = [(i["category"], i["amount"]) for i in report.statement["income"]]
    inc_rows.append(("Total income", report.statement["total_income"]))
    exp_rows = [(e["category"], e["amount"]) for e in report.statement["expense"]]
    exp_rows.append(("Total expense", report.statement["total_expense"]))
    summary_rows = [
        ("Net profit before tax", report.statement["net_before_tax"]),
        (f"Tax ({report.tax['effective_rate']}% effective)", report.tax["amount"]),
        ("Net profit after tax", report.net_after_tax),
    ]
    combined = inc_rows + exp_rows + summary_rows
    totals = {len(inc_rows) - 1, len(inc_rows) + len(exp_rows) - 1, len(combined) - 1}
    flow.append(_section_header("Income & Expenses", report.currency))
    flow.append(_statement_table(combined, sym, totals))

    # Cash flow
    flow.append(Paragraph("Cash Flow Statement", st["section"]))
    cf = report.cash
    cf_rows = [("Operating activities", cf["operating"]), ("Investing activities", cf["investing"]),
               ("Financing activities", cf["financing"]), ("Net change in cash", cf["net_change"])]
    flow.append(_section_header("Activity", report.currency))
    flow.append(_statement_table(cf_rows, sym, {3}))

    # Balance sheet
    bs = report.balance
    if bs["assets"] or bs["liabilities"] or bs["equity"]:
        flow.append(Paragraph("Balance Sheet", st["section"]))
        bs_rows = []
        bs_rows += [(a["name"], a["amount"]) for a in bs["assets"]]
        bs_rows.append(("Total assets", bs["total_assets"]))
        bs_rows += [(x["name"], x["amount"]) for x in bs["liabilities"]]
        bs_rows.append(("Total liabilities", bs["total_liabilities"]))
        bs_rows += [(x["name"], x["amount"]) for x in bs["equity"]]
        bs_rows.append(("Total equity", bs["total_equity"]))
        ai = len(bs["assets"])
        li = ai + 1 + len(bs["liabilities"])
        ei = li + 1 + len(bs["equity"])
        flow.append(_section_header("Balance Sheet", report.currency))
        flow.append(_statement_table(bs_rows, sym, {ai, li, ei}))

    # Signature block
    flow.append(Spacer(1, 14 * mm))
    sig_img = ""
    if report.company.signature and getattr(report.company.signature, "path", None):
        try:
            sig_img = Image(report.company.signature.path, width=44 * mm, height=18 * mm)
        except Exception:
            sig_img = ""
    name = report.company.signatory_name or "Authorised Signatory"
    title = report.company.signatory_title or "Chief Financial Officer"
    sig_block = [
        [sig_img],
        [Paragraph(f"<b>{name}</b>", st["sign"])],
        [Paragraph(title, st["sign"])],
        [Paragraph(f"Issued {date.today():%d %b %Y}", st["meta"])],
    ]
    sig = Table(sig_block, colWidths=[60 * mm])
    sig.setStyle(TableStyle([("LINEABOVE", (0, 1), (0, 1), 0.6, INK), ("TOPPADDING", (0, 1), (0, 1), 4)]))
    flow.append(Table([["", sig]], colWidths=[105 * mm, 60 * mm]))

    doc.build(flow)
    return buf.getvalue()


def _currency_symbol(code: str) -> str:
    from reports.services.currency import symbol_for
    try:
        return symbol_for(code)
    except Exception:
        return "$"
