"""Reports as Excel and CSV files (P2.12): the same figures the screens show, laid out as a plain table.

A file is for an accountant to open in Excel: amounts are real numbers with two decimals, Arabic names are
kept (CSV gets a byte-order mark so Excel reads UTF-8). Text a spreadsheet would run as a formula (a customer
called ``=HYPERLINK(...)``) is made harmless with a leading apostrophe.
"""

import csv
import io
from collections.abc import Sequence
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Font
from openpyxl.utils import get_column_letter

from app.modules.accounting.schemas import AgeingOut, TrialBalanceOut
from app.modules.reporting.schemas import (
    BalanceSheetOut,
    CashFlowOut,
    DayBookOut,
    DocumentRegisterOut,
    OpenOrdersOut,
    ProfitLossOut,
    SectionOut,
    SummaryOut,
)

Cell = str | int | Decimal | date | None
Table = list[list[Cell]]
FORMULA_STARTS = ("=", "+", "-", "@", "\t", "\r")
CSV_BOM = "﻿"


def safe(value: Cell) -> Cell:
    """Text that starts like a formula is shown as text. Numbers and dates pass through unchanged."""
    if isinstance(value, str) and value.startswith(FORMULA_STARTS):
        return "'" + value
    return value


def _section(table: Table, section: SectionOut, title: str) -> None:
    table.append([title])
    for row in section.rows:
        table.append([row.code, row.name_en, row.name_ar, row.amount])
    table.append(["", f"Total {title.lower()}", "", section.total])
    table.append([])


def trial_balance(report: TrialBalanceOut) -> Table:
    table: Table = [["Code", "Account", "الحساب", "Debit", "Credit"]]
    table += [[r.code, r.name_en, r.name_ar, r.debit, r.credit] for r in report.rows]
    table.append(["", "Total", "", report.total_debit, report.total_credit])
    return table


def profit_loss(report: ProfitLossOut) -> Table:
    table: Table = [["Code", "Account", "الحساب", "Amount"]]
    titles = {
        "sales": "Sales",
        "cogs": "Cost of goods sold",
        "other_income": "Other income",
        "expenses": "Expenses",
    }
    for section in report.sections:
        _section(table, section, titles.get(section.key, section.key))
    table.append(["", "Gross profit", "", report.gross_profit])
    table.append(["", "Net profit", "", report.net_profit])
    return table


def balance_sheet(report: BalanceSheetOut) -> Table:
    table: Table = [["Code", "Account", "الحساب", "Amount"]]
    for section in [*report.assets, *report.liabilities, report.equity]:
        _section(table, section, section.key.replace("_", " ").capitalize())
    table.append(["", "Total assets", "", report.total_assets])
    table.append(["", "Total liabilities", "", report.total_liabilities])
    table.append(["", "Total equity", "", report.total_equity])
    return table


def cash_flow(report: CashFlowOut) -> Table:
    table: Table = [["Code", "Account", "الحساب", "Amount"]]
    for section, title in (
        (report.operating, "Operating"),
        (report.investing, "Investing"),
        (report.financing, "Financing"),
    ):
        _section(table, section, title)
    table.append(["", "Net change in cash", "", report.net_change])
    table.append(["", "Opening cash", "", report.opening_cash])
    table.append(["", "Closing cash", "", report.closing_cash])
    return table


def day_book(report: DayBookOut) -> Table:
    table: Table = [
        ["Date", "Number", "Type", "Narration", "Code", "Account", "Party", "Description", "Debit", "Credit"]
    ]
    for entry in report.entries:
        for line in entry.lines:
            table.append(
                [
                    entry.entry_date,
                    entry.number,
                    entry.doc_type,
                    entry.narration,
                    line.code,
                    line.name_en,
                    line.party_name_en,
                    line.description,
                    line.debit,
                    line.credit,
                ]
            )
    table.append(["", "", "", "", "", "", "", "Total", report.total_debit, report.total_credit])
    return table


def register(report: DocumentRegisterOut) -> Table:
    table: Table = [["Date", "Number", "Type", "Party", "الطرف", "Net", "VAT", "Total"]]
    for r in report.rows:
        table.append(
            [r.doc_date, r.number, r.doc_type, r.party_name_en, r.party_name_ar, r.net, r.vat, r.total]
        )
    table.append(["", "", "", "", "Total", report.net, report.vat, report.total])
    return table


def summary(report: SummaryOut) -> Table:
    by_item = report.by == "item"
    head: list[Cell] = ["SKU"] if by_item else []
    table: Table = [
        [*head, "Name", "الاسم", "Documents", *(["Quantity"] if by_item else []), "Net", "VAT", "Total"]
    ]
    for r in report.rows:
        table.append(
            [
                *([r.sku] if by_item else []),
                r.name_en,
                r.name_ar,
                r.documents,
                *([r.qty_base] if by_item else []),
                r.net,
                r.vat,
                r.total,
            ]
        )
    pad: list[Cell] = [""] if by_item else []
    table.append([*pad, "Total", "", "", *([""] if by_item else []), report.net, report.vat, report.total])
    return table


def open_orders(report: OpenOrdersOut) -> Table:
    table: Table = [
        ["Date", "Number", "Supplier", "المورد", "Status", "Ordered", "Still to receive", "Value"]
    ]
    for o in report.orders:
        table.append(
            [
                o.doc_date,
                o.number,
                o.party_name_en,
                o.party_name_ar,
                o.status,
                o.ordered_qty,
                o.open_qty,
                o.total,
            ]
        )
    return table


def ageing(report: AgeingOut) -> Table:
    table: Table = [
        [
            "Code",
            "Party",
            "الطرف",
            "Not due",
            "1-30",
            "31-60",
            "61-90",
            "Over 90",
            "Advances",
            "Total",
            "PDC",
            "After PDC",
        ]
    ]
    for r in report.rows:
        table.append(
            [
                r.code,
                r.name_en,
                r.name_ar,
                r.not_due,
                r.days_1_30,
                r.days_31_60,
                r.days_61_90,
                r.over_90,
                r.advances,
                r.total,
                r.pdc,
                r.after_pdc,
            ]
        )
    t = report.totals
    table.append(
        [
            "",
            "Total",
            "",
            t.not_due,
            t.days_1_30,
            t.days_31_60,
            t.days_61_90,
            t.over_90,
            t.advances,
            t.total,
            t.pdc,
            t.after_pdc,
        ]
    )
    return table


def to_csv(table: Sequence[Sequence[Cell]]) -> bytes:
    out = io.StringIO()
    writer = csv.writer(out)
    for row in table:
        writer.writerow(["" if c is None else (str(c) if not isinstance(c, str) else safe(c)) for c in row])
    return (CSV_BOM + out.getvalue()).encode("utf-8")


def to_xlsx(table: Sequence[Sequence[Cell]], title: str) -> bytes:
    book = Workbook()
    sheet = book.active
    assert sheet is not None
    sheet.title = title[:31]
    for row in table:
        sheet.append([_excel(safe(c)) for c in row])
    for cell in sheet[1]:
        cell.font = Font(bold=True)
    for index, column in enumerate(sheet.columns, 1):
        width = max((len(str(c.value)) for c in column if c.value is not None), default=8)
        sheet.column_dimensions[get_column_letter(index)].width = min(max(width + 2, 10), 50)
        for cell in column:
            if isinstance(cell.value, Decimal | float):
                cell.number_format = "#,##0.00"
    sheet.freeze_panes = "A2"
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


def _excel(value: Cell) -> Any:
    if isinstance(value, datetime):
        return value.date()
    return value
