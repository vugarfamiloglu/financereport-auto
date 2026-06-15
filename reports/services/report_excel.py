"""Excel report rendering with openpyxl."""

from __future__ import annotations

import io

from openpyxl import Workbook
from openpyxl.drawing.image import Image as XLImage
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from reports.services.finance import Report

INK = "13203A"
GREEN = "1F6F5C"
GOLD = "B8893B"
PAPER = "F4EFE3"
MONEY = "#,##0.00"

_title_font = Font(name="Calibri", size=16, bold=True, color=INK)
_h_font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
_h_fill = PatternFill("solid", fgColor=GREEN)
_total_font = Font(name="Calibri", size=11, bold=True, color=INK)
_total_fill = PatternFill("solid", fgColor=PAPER)
_thin = Side(style="thin", color="D9D2C2")
_border = Border(left=_thin, right=_thin, top=_thin, bottom=_thin)


def _header_row(ws, row: int, labels: list[str]) -> None:
    for col, label in enumerate(labels, start=1):
        c = ws.cell(row=row, column=col, value=label)
        c.font = _h_font
        c.fill = _h_fill
        c.border = _border
        c.alignment = Alignment(horizontal="left" if col == 1 else "right")


def _money_cell(ws, row: int, col: int, value: float, bold: bool = False) -> None:
    c = ws.cell(row=row, column=col, value=round(float(value or 0), 2))
    c.number_format = MONEY
    c.alignment = Alignment(horizontal="right")
    if bold:
        c.font = _total_font
        c.fill = _total_fill


def build_excel(report: Report) -> bytes:
    wb = Workbook()
    cur = report.currency

    # --- Summary ---
    ws = wb.active
    ws.title = "Summary"
    ws.column_dimensions["A"].width = 34
    ws.column_dimensions["B"].width = 20
    if report.company.logo and getattr(report.company.logo, "path", None):
        try:
            img = XLImage(report.company.logo.path)
            img.height, img.width = 46, 46
            ws.add_image(img, "C1")
        except Exception:
            pass
    ws["A1"] = report.company.name
    ws["A1"].font = _title_font
    ws["A2"] = f"Financial Report — {report.period.label}"
    ws["A2"].font = Font(size=12, italic=True, color=GOLD)
    ws["A3"] = f"Base currency: {cur}"
    ws["A3"].font = Font(size=10, color=INK)

    k = report.kpis
    rows = [
        ("Total income", k["total_income"]), ("Total expense", k["total_expense"]),
        ("Net profit (before tax)", k["net_before_tax"]), ("Tax", k["tax"]),
        ("Net profit (after tax)", k["net_after_tax"]), ("Net margin %", k["net_margin"]),
        ("Cash net change", k["cash_net_change"]), ("Transactions", k["transactions"]),
    ]
    _header_row(ws, 5, ["Metric", f"Value ({cur})"])
    for idx, (label, value) in enumerate(rows, start=6):
        ws.cell(row=idx, column=1, value=label).border = _border
        bold = "Net profit" in label
        _money_cell(ws, idx, 2, value, bold=bold)

    # --- Income Statement ---
    ws2 = wb.create_sheet("Income Statement")
    ws2.column_dimensions["A"].width = 34
    ws2.column_dimensions["B"].width = 20
    r = 1
    ws2.cell(row=r, column=1, value="INCOME").font = _total_font
    r += 1
    _header_row(ws2, r, ["Category", f"Amount ({cur})"])
    r += 1
    for item in report.statement["income"]:
        ws2.cell(row=r, column=1, value=item["category"]).border = _border
        _money_cell(ws2, r, 2, item["amount"])
        r += 1
    ws2.cell(row=r, column=1, value="Total income").font = _total_font
    _money_cell(ws2, r, 2, report.statement["total_income"], bold=True)
    r += 2
    ws2.cell(row=r, column=1, value="EXPENSES").font = _total_font
    r += 1
    _header_row(ws2, r, ["Category", f"Amount ({cur})"])
    r += 1
    for item in report.statement["expense"]:
        ws2.cell(row=r, column=1, value=item["category"]).border = _border
        _money_cell(ws2, r, 2, item["amount"])
        r += 1
    ws2.cell(row=r, column=1, value="Total expense").font = _total_font
    _money_cell(ws2, r, 2, report.statement["total_expense"], bold=True)
    r += 2
    for label, value in [("Net profit before tax", k["net_before_tax"]), ("Tax", k["tax"]), ("Net profit after tax", k["net_after_tax"])]:
        ws2.cell(row=r, column=1, value=label).font = _total_font
        _money_cell(ws2, r, 2, value, bold=True)
        r += 1

    # --- Cash Flow ---
    ws3 = wb.create_sheet("Cash Flow")
    ws3.column_dimensions["A"].width = 34
    ws3.column_dimensions["B"].width = 20
    _header_row(ws3, 1, ["Activity", f"Net cash ({cur})"])
    cf = report.cash
    for idx, key in enumerate(["operating", "investing", "financing"], start=2):
        ws3.cell(row=idx, column=1, value=key.capitalize()).border = _border
        _money_cell(ws3, idx, 2, cf[key])
    ws3.cell(row=5, column=1, value="Net change in cash").font = _total_font
    _money_cell(ws3, 5, 2, cf["net_change"], bold=True)

    # --- Balance Sheet ---
    ws4 = wb.create_sheet("Balance Sheet")
    ws4.column_dimensions["A"].width = 34
    ws4.column_dimensions["B"].width = 20
    bs = report.balance
    r = 1
    for title, items, total in [
        ("ASSETS", bs["assets"], bs["total_assets"]),
        ("LIABILITIES", bs["liabilities"], bs["total_liabilities"]),
        ("EQUITY", bs["equity"], bs["total_equity"]),
    ]:
        ws4.cell(row=r, column=1, value=title).font = _total_font
        r += 1
        _header_row(ws4, r, ["Item", f"Amount ({cur})"])
        r += 1
        for item in items:
            ws4.cell(row=r, column=1, value=item["name"]).border = _border
            _money_cell(ws4, r, 2, item["amount"])
            r += 1
        ws4.cell(row=r, column=1, value=f"Total {title.lower()}").font = _total_font
        _money_cell(ws4, r, 2, total, bold=True)
        r += 2

    # --- Trend ---
    ws5 = wb.create_sheet("Trend")
    for col, w in [("A", 14), ("B", 16), ("C", 16), ("D", 16)]:
        ws5.column_dimensions[col].width = w
    _header_row(ws5, 1, ["Month", "Income", "Expense", "Net"])
    for idx, point in enumerate(report.trend, start=2):
        ws5.cell(row=idx, column=1, value=point["label"]).border = _border
        _money_cell(ws5, idx, 2, point["income"])
        _money_cell(ws5, idx, 3, point["expense"])
        _money_cell(ws5, idx, 4, point["net"])

    buffer = io.BytesIO()
    wb.save(buffer)
    return buffer.getvalue()
