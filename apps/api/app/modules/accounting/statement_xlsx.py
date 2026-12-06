"""The party statement sheet as an Excel or CSV file, laid out like the sheet traders keep by hand: a yellow
band with the total balance on top, a black header row, then one line per bill, payment or discount.

The file has exactly the columns chosen on screen and the same rows, so what was previewed is what is
downloaded. Text a spreadsheet would run as a formula is made harmless, as in every other export.
"""

import io
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from app.modules.accounting.statement_sheet import Sheet, SheetRow
from app.modules.reporting import export as exporting

TITLES: dict[str, dict[str, str]] = {
    "en": {
        "date": "DATE",
        "invoice": "INVOICE NO.",
        "paid_for": "PAID FOR",
        "type": "TYPE",
        "narration": "NOTES",
        "bill": "BILL",
        "paid": "PAID",
        "balance": "BALANCE",
        "pending": "PENDING",
        "due": "DUE DATE",
        "days": "DAYS OVERDUE",
        "total": "Total Balance",
        "opening": "OPENING",
        "on_account": "ON ACCOUNT",
        "customer": "Customer",
        "supplier": "Supplier",
        "as_of": "As of",
    },
    "ar": {
        "date": "التاريخ",
        "invoice": "رقم الفاتورة",
        "paid_for": "المدفوع عن",
        "type": "النوع",
        "narration": "ملاحظات",
        "bill": "الفاتورة",
        "paid": "المدفوع",
        "balance": "الرصيد",
        "pending": "المتبقي",
        "due": "الاستحقاق",
        "days": "أيام التأخير",
        "total": "إجمالي الرصيد",
        "opening": "رصيد افتتاحي",
        "on_account": "دفعة على الحساب",
        "customer": "العميل",
        "supplier": "المورد",
        "as_of": "حتى تاريخ",
    },
}
DOC_TYPES = {
    "en": {
        "receipt": "Receipt",
        "payment": "Payment",
        "contra": "Transfer",
        "credit_note": "Credit note / discount",
        "debit_note": "Debit note / discount",
        "sales_return": "Return",
        "purchase_return": "Return",
        "sales_invoice": "Invoice",
        "purchase_bill": "Bill",
        "journal": "Journal",
    },
    "ar": {
        "receipt": "سند قبض",
        "payment": "سند دفع",
        "contra": "تحويل",
        "credit_note": "إشعار دائن / خصم",
        "debit_note": "إشعار مدين / خصم",
        "sales_return": "مرتجع",
        "purchase_return": "مرتجع",
        "sales_invoice": "فاتورة",
        "purchase_bill": "فاتورة مورد",
        "journal": "قيد",
    },
}
MONEY = {"bill", "paid", "balance"}
DATES = {"date", "due"}

YELLOW = PatternFill("solid", fgColor="FFFF00")
GREEN = PatternFill("solid", fgColor="92D050")
BLACK = PatternFill("solid", fgColor="000000")
THIN = Side(style="thin", color="808080")
BOX = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)


def _heading(lang: str, column: str, view: str) -> str:
    key = "pending" if column == "balance" and view == "pending" else column
    return TITLES[lang][key]


def _cell(row: SheetRow, column: str, lang: str) -> Any:
    if column == "invoice" and row.kind == "opening":
        return TITLES[lang]["opening"]
    if column == "invoice" and row.kind == "on_account" and not row.invoice:
        return TITLES[lang]["on_account"]
    if column == "type":
        return DOC_TYPES[lang].get(row.doc_type or "", row.doc_type or "")
    value = {
        "date": row.day,
        "invoice": row.invoice,
        "paid_for": row.paid_for,
        "narration": row.narration,
        "bill": row.bill,
        "paid": row.paid,
        "balance": row.balance,
        "due": row.due,
        "days": row.days,
    }.get(column)
    return exporting.safe(value) if isinstance(value, str) else value


def as_table(sheet: Sheet, columns: list[str], lang: str) -> exporting.Table:
    """The rows as a plain table: headings then lines (the CSV, and what the workbook is filled from)."""
    table: exporting.Table = [[_heading(lang, c, sheet.view) for c in columns]]
    for row in sheet.rows:
        table.append([_cell(row, c, lang) for c in columns])
    return table


def to_csv(sheet: Sheet, columns: list[str], lang: str) -> bytes:
    table = as_table(sheet, columns, lang)
    total_at = columns.index("balance") if "balance" in columns else len(columns) - 1
    footer: list[Any] = [""] * len(columns)
    footer[0] = TITLES[lang]["total"]
    footer[total_at] = sheet.total_balance
    table.append(footer)
    return exporting.to_csv(table)


def to_xlsx(sheet: Sheet, columns: list[str], lang: str) -> bytes:
    """The styled workbook: total band, black header, then the lines."""
    wb = Workbook()
    ws = wb.active
    assert ws is not None
    ws.title = (sheet.name_ar if lang == "ar" and sheet.name_ar else sheet.name_en)[:28].replace(
        "/", "-"
    ) or "Statement"
    if lang == "ar":
        ws.sheet_view.rightToLeft = True
    last = len(columns)
    total_at = columns.index("balance") + 1 if "balance" in columns else last
    name = sheet.name_ar if lang == "ar" and sheet.name_ar else sheet.name_en
    side_label = TITLES[lang][sheet.side]

    # Row 1: who it is, the total balance band in yellow, the figure in green.
    for col in range(1, last + 1):
        cell = ws.cell(row=1, column=col)
        cell.fill = GREEN if col == total_at else YELLOW if col > 1 else PatternFill()
        cell.font = Font(bold=True, size=14)
        cell.border = BOX
    ws.cell(row=1, column=1, value=exporting.safe(f"{side_label}: {name}")).font = Font(bold=True, size=12)
    label_at = 2 if total_at > 2 else last
    if label_at != total_at:
        ws.cell(row=1, column=label_at, value=TITLES[lang]["total"])
    total = ws.cell(row=1, column=total_at, value=sheet.total_balance)
    total.number_format = "#,##0.00"
    total.alignment = Alignment(horizontal="right")

    # Row 2: the header, white on black.
    for col, key in enumerate(columns, start=1):
        cell = ws.cell(row=2, column=col, value=_heading(lang, key, sheet.view))
        cell.fill = BLACK
        cell.font = Font(bold=True, color="FFFFFF")
        cell.border = BOX
        cell.alignment = Alignment(horizontal="right" if key in MONEY | {"days"} else "left")

    for r, row in enumerate(sheet.rows, start=3):
        for col, key in enumerate(columns, start=1):
            cell = ws.cell(row=r, column=col, value=_cell(row, key, lang))
            cell.border = BOX
            if key in MONEY:
                cell.number_format = "#,##0.00"
                cell.alignment = Alignment(horizontal="right")
            elif key in DATES:
                cell.number_format = "dd-mm-yyyy"
                cell.alignment = Alignment(horizontal="left")
            if row.kind == "opening":
                cell.font = Font(bold=True)

    foot = len(sheet.rows) + 4
    ws.cell(
        row=foot, column=1, value=f"{sheet.currency} · {TITLES[lang]['as_of']} {sheet.as_of.isoformat()}"
    ).font = Font(italic=True, color="666666")
    for col, key in enumerate(columns, start=1):
        width = {"narration": 34, "invoice": 22, "paid_for": 22, "type": 22}.get(key, 15)
        ws.column_dimensions[get_column_letter(col)].width = width
    ws.freeze_panes = "A3"
    buffer = io.BytesIO()
    wb.save(buffer)
    return buffer.getvalue()


def file_name(sheet: Sheet, extension: str) -> str:
    stamp = (sheet.date_to or sheet.as_of).isoformat()
    safe = "".join(ch if ch.isalnum() else "-" for ch in sheet.name_en)[:30].strip("-") or "party"
    return f"statement-{safe}-{stamp}.{extension}"
