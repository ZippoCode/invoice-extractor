"""Write extracted invoices to a formatted Excel workbook."""

from __future__ import annotations

import os
from decimal import Decimal
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.worksheet import Worksheet

from .extract import Invoice
from .validate import DUPLICATE, ERROR, INCOMPLETE, MISMATCH, OK, STATUSES

MONEY = "#,##0.00"
QTY = "#,##0.##"
DATE = "yyyy-mm-dd"
HEADER_FILL = PatternFill("solid", fgColor="1F3864")
STATUS_FILLS = {
    OK: PatternFill("solid", fgColor="C6EFCE"),  # green
    MISMATCH: PatternFill("solid", fgColor="FFC7CE"),  # red
    DUPLICATE: PatternFill("solid", fgColor="F8CBAD"),  # orange
    INCOMPLETE: PatternFill("solid", fgColor="FFEB9C"),  # yellow
    ERROR: PatternFill("solid", fgColor="FFEB9C"),
}

# (header, width, number format)
INVOICE_COLUMNS = [
    ("File", 28, None),
    ("Supplier", 30, None),
    ("Invoice No", 16, None),
    ("Date", 12, DATE),
    ("Currency", 10, None),
    ("Net", 14, MONEY),
    ("VAT %", 8, None),
    ("VAT", 12, MONEY),
    ("Total", 14, MONEY),
    ("Lines sum", 14, MONEY),
    ("Status", 13, None),
    ("Issues", 70, None),
]
LINE_COLUMNS = [
    ("File", 28, None),
    ("Invoice No", 16, None),
    ("Description", 45, None),
    ("Qty", 8, QTY),
    ("Unit price", 14, MONEY),
    ("Amount", 14, MONEY),
    ("Currency", 10, None),
    ("Status", 13, None),
]
SUMMARY_COLUMNS = [
    ("Currency", 12, None),
    ("Invoices OK", 13, None),
    ("Net", 16, MONEY),
    ("VAT", 16, MONEY),
    ("Total", 16, MONEY),
    ("Flagged", 10, None),
]


def _num(value: Decimal | None) -> float | None:
    # Excel stores numbers as floats; amounts have two decimals so this is exact enough.
    return float(value) if value is not None else None


def _style_header(ws: Worksheet, row: int, columns: list) -> None:
    for idx, (header, width, _) in enumerate(columns, start=1):
        cell = ws.cell(row=row, column=idx, value=header)
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = HEADER_FILL
        cell.alignment = Alignment(horizontal="center", vertical="center")
        ws.column_dimensions[cell.column_letter].width = max(width, ws.column_dimensions[cell.column_letter].width or 0)


def _apply_formats(ws: Worksheet, columns: list, min_row: int = 2) -> None:
    for idx, (_, _, number_format) in enumerate(columns, start=1):
        if number_format:
            for (cell,) in ws.iter_rows(min_row=min_row, min_col=idx, max_col=idx):
                cell.number_format = number_format


def _style_status(cell) -> None:
    cell.fill = STATUS_FILLS.get(cell.value, PatternFill())
    cell.font = Font(bold=True)
    cell.alignment = Alignment(horizontal="center")


def _link_to_pdf(cell, inv: Invoice, output: Path) -> None:
    """Make the file name clickable: relative link, so it keeps working if the folder is moved."""
    if inv.path is None:
        return
    try:
        target = os.path.relpath(inv.path.resolve(), output.resolve().parent)
    except ValueError:  # different drives on Windows
        target = str(inv.path.resolve())
    cell.hyperlink = Path(target).as_posix()
    cell.style = "Hyperlink"


def _invoices_sheet(ws: Worksheet, invoices: list[Invoice], output: Path) -> None:
    ws.title = "Invoices"
    _style_header(ws, 1, INVOICE_COLUMNS)
    for inv in invoices:
        lines_sum = sum((line.amount for line in inv.lines), Decimal("0")) if inv.lines else None
        ws.append(
            [
                inv.file,
                inv.supplier,
                inv.number,
                inv.date,
                inv.currency,
                _num(inv.net),
                _num(inv.vat_rate),
                _num(inv.vat),
                _num(inv.total),
                _num(lines_sum),
                inv.status,
                "; ".join(inv.issues),
            ]
        )
        row = ws.max_row
        _link_to_pdf(ws.cell(row=row, column=1), inv, output)
        _style_status(ws.cell(row=row, column=11))
        ws.cell(row=row, column=12).alignment = Alignment(wrap_text=True, vertical="top")
    _apply_formats(ws, INVOICE_COLUMNS)
    ws.freeze_panes = "B2"  # keep header and file name visible while scrolling
    ws.auto_filter.ref = ws.dimensions


def _lines_sheet(ws: Worksheet, invoices: list[Invoice]) -> None:
    _style_header(ws, 1, LINE_COLUMNS)
    for inv in invoices:
        for line in inv.lines:
            ws.append(
                [
                    inv.file,
                    inv.number,
                    line.description,
                    _num(line.quantity),
                    _num(line.unit_price),
                    _num(line.amount),
                    inv.currency,
                    inv.status,
                ]
            )
            _style_status(ws.cell(row=ws.max_row, column=8))
    _apply_formats(ws, LINE_COLUMNS)
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions


def _summary_sheet(ws: Worksheet, invoices: list[Invoice]) -> None:
    ws["A1"] = "Invoices by status"
    ws["A1"].font = Font(bold=True, size=12)
    _style_header(ws, 2, [("Status", 12, None), ("Invoices", 13, None)])
    for status in STATUSES:
        ws.append([status, sum(inv.status == status for inv in invoices)])
        _style_status(ws.cell(row=ws.max_row, column=1))

    start = ws.max_row + 2
    ws.cell(row=start, column=1, value="Totals by currency (only invoices with status OK)").font = Font(
        bold=True, size=12
    )
    _style_header(ws, start + 1, SUMMARY_COLUMNS)
    currencies = sorted({inv.currency or "?" for inv in invoices if not inv.error})
    for currency in currencies:
        same = [inv for inv in invoices if (inv.currency or "?") == currency and not inv.error]
        ok = [inv for inv in same if inv.status == OK]
        ws.append(
            [
                currency,
                len(ok),
                _num(sum((inv.net for inv in ok), Decimal("0"))),
                _num(sum((inv.vat for inv in ok), Decimal("0"))),
                _num(sum((inv.total for inv in ok), Decimal("0"))),
                len(same) - len(ok),
            ]
        )
    _apply_formats(ws, SUMMARY_COLUMNS, min_row=start + 2)


def write_excel(invoices: list[Invoice], path: str | Path) -> None:
    """Write the "Invoices", "Line items" and "Summary" sheets to ``path``."""
    path = Path(path)
    wb = Workbook()
    _invoices_sheet(wb.active, invoices, path)
    _lines_sheet(wb.create_sheet("Line items"), invoices)
    _summary_sheet(wb.create_sheet("Summary"), invoices)
    wb.save(path)
