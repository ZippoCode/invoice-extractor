"""Consistency checks on extracted invoices.

Invoices are never dropped: each one gets a ``status`` and a list of
human-readable ``issues`` that end up in the Excel report.
"""

from __future__ import annotations

from decimal import Decimal

from .extract import Invoice

TOLERANCE = Decimal("0.01")  # allow one cent of rounding difference

OK = "OK"
MISMATCH = "MISMATCH"  # numbers were read but do not add up
DUPLICATE = "DUPLICATE"  # same supplier + invoice number already seen in this batch
INCOMPLETE = "INCOMPLETE"  # required fields not found
ERROR = "ERROR"  # the PDF could not be read
STATUSES = (OK, MISMATCH, DUPLICATE, INCOMPLETE, ERROR)

REQUIRED = ("supplier", "number", "date", "currency", "net", "vat", "total")


def _differs(a: Decimal, b: Decimal) -> bool:
    return abs(a - b) > TOLERANCE


def validate(inv: Invoice) -> Invoice:
    """Check one invoice: set ``inv.status`` and ``inv.issues``; returns the same invoice."""
    inv.issues = []
    if inv.error:
        inv.status, inv.issues = ERROR, [inv.error]
        return inv

    missing = [name for name in REQUIRED if getattr(inv, name) is None]
    if not inv.lines:
        missing.append("line items")
    if missing:
        inv.issues.append("Missing: " + ", ".join(missing))

    mismatches = []
    for i, line in enumerate(inv.lines, start=1):
        if _differs(line.quantity * line.unit_price, line.amount):
            mismatches.append(
                f"Line {i}: {line.quantity} x {line.unit_price} = {line.quantity * line.unit_price}, "
                f"but amount is {line.amount}"
            )
    if inv.lines and inv.net is not None:
        lines_sum = sum((line.amount for line in inv.lines), Decimal("0"))
        if _differs(lines_sum, inv.net):
            mismatches.append(f"Sum of lines {lines_sum} != net {inv.net} (diff {inv.net - lines_sum})")
    if inv.vat_rate is not None and inv.net is not None and inv.vat is not None:
        expected_vat = inv.net * inv.vat_rate / 100
        if _differs(expected_vat, inv.vat):
            mismatches.append(
                f"VAT {inv.vat} is not {inv.vat_rate.normalize():f}% of net {inv.net} "
                f"(expected {expected_vat.quantize(TOLERANCE)})"
            )
    if None not in (inv.net, inv.vat, inv.total) and _differs(inv.net + inv.vat, inv.total):
        mismatches.append(
            f"Net {inv.net} + VAT {inv.vat} = {inv.net + inv.vat} != total {inv.total} "
            f"(diff {inv.total - inv.net - inv.vat})"
        )
    inv.issues.extend(mismatches)

    if mismatches:
        inv.status = MISMATCH
    elif missing:
        inv.status = INCOMPLETE
    else:
        inv.status = OK
    return inv


def flag_duplicates(invoices: list[Invoice]) -> list[Invoice]:
    """Flag invoices whose supplier + number already appeared earlier in the list."""
    seen: dict[tuple[str, str], str] = {}
    for inv in invoices:
        if not inv.supplier or not inv.number:
            continue
        key = (" ".join(inv.supplier.lower().split()), inv.number.lower())
        if key in seen:
            inv.issues.append(f"Duplicate of {seen[key]} (same supplier and invoice number)")
            if inv.status in (OK, INCOMPLETE):
                inv.status = DUPLICATE
        else:
            seen[key] = inv.file
    return invoices


def validate_all(invoices: list[Invoice]) -> list[Invoice]:
    """Validate each invoice, then look for duplicates across the batch."""
    return flag_duplicates([validate(inv) for inv in invoices])
