"""Turn a text-based PDF invoice into an ``Invoice`` object.

The extractor is label-based rather than template-based: it looks for common
labels (``Total``, ``Totale``, ``Amount due``...) in the page text, so it can
handle layouts it has never seen as long as they use familiar wording.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

import pdfplumber


@dataclass
class LineItem:
    description: str
    quantity: Decimal
    unit_price: Decimal
    amount: Decimal


@dataclass
class Invoice:
    file: str
    path: Path | None = None
    supplier: str | None = None
    number: str | None = None
    date: date | None = None
    currency: str | None = None
    net: Decimal | None = None  # taxable amount / subtotal
    vat: Decimal | None = None
    vat_rate: Decimal | None = None  # percent, e.g. 22; None if absent or several rates
    total: Decimal | None = None
    lines: list[LineItem] = field(default_factory=list)
    error: str | None = None  # set when the PDF could not be read at all
    status: str = ""  # filled in by validate()
    issues: list[str] = field(default_factory=list)


# ---------------------------------------------------------------- label synonyms
# Each pattern is matched at the start of a line (case-insensitive).

SUPPLIER_LABELS = r"(?:from|supplier|seller|vendor|fornitore|cedente)"
NUMBER_LABELS = r"(?:invoice\s*(?:#|no\.?|number)|fattura\s*(?:n\.?|nr\.?|numero)|n\.\s*fattura)"
DATE_LABELS = r"(?:invoice\s+date|issue\s+date|date|data\s+fattura|data(?!\s+(?:scadenza|consegna)))"
NET_LABELS = r"(?:subtotal|sub-total|net(?:\s+amount)?|taxable\s+amount|totale\s+imponibile|imponibile)"
VAT_LABELS = r"(?:vat|tax|iva|sales\s+tax)"
TOTAL_VAT_LABELS = r"(?:total|totale)\s+(?:vat|tax|iva)"
# "Totale imponibile" / "Total VAT" are not the invoice total.
TOTAL_LABELS = (
    r"(?:total\s+due|amount\s+due|grand\s+total|totale\s+fattura|totale\s+documento|total|totale)"
    r"(?!\s+(?:imponibile|iva|vat|tax|net))"
)

# Column headers for line-item tables.
DESC_HEADERS = ("description", "item", "descrizione", "product", "service")
QTY_HEADERS = ("qty", "quantity", "q.tà", "qtà", "quantità", "qta")
PRICE_HEADERS = ("unit price", "price", "rate", "prezzo unit.", "prezzo unitario", "prezzo")
AMOUNT_HEADERS = ("amount", "importo", "line total", "total")

CURRENCY_SYMBOLS = {"€": "EUR", "$": "USD", "£": "GBP"}
CURRENCY_CODES = ("EUR", "USD", "GBP", "CHF")

# A money amount always has two decimals: 1,234.56 / 1.234,56 / 99.60 / -£150.00
MONEY_RE = re.compile(r"(?<![\d.,])(?:-\s*[€$£]?\s*)?(?:\d{1,3}(?:[.,]\d{3})+[.,]\d{2}|\d+[.,]\d{2})(?!\d)")
PERCENT_RE = re.compile(r"(\d+(?:[.,]\d+)?)\s*%")
QTY_RE = r"\d+(?:[.,]\d+)?"
DATE_RE = re.compile(
    r"\d{4}-\d{2}-\d{2}|\d{1,2}[/.-]\d{1,2}[/.-]\d{4}|\d{1,2}\s+[A-Za-z]+\s+\d{4}|[A-Za-z]+\s+\d{1,2},\s*\d{4}"
)
DATE_FORMATS = ("%Y-%m-%d", "%d/%m/%Y", "%d.%m.%Y", "%d-%m-%Y", "%d %B %Y", "%d %b %Y", "%B %d, %Y")
ITALIAN_MONTHS = {
    "gennaio": "January",
    "febbraio": "February",
    "marzo": "March",
    "aprile": "April",
    "maggio": "May",
    "giugno": "June",
    "luglio": "July",
    "agosto": "August",
    "settembre": "September",
    "ottobre": "October",
    "novembre": "November",
    "dicembre": "December",
}


# ---------------------------------------------------------------- small parsers


def detect_decimal_sep(text: str) -> str:
    """Guess whether the document writes 1,234.56 (".") or 1.234,56 (",")."""
    commas = len(re.findall(r"\d,\d{2}(?!\d)", text))
    dots = len(re.findall(r"\d\.\d{2}(?!\d)", text))
    return "," if commas > dots else "."


def parse_number(text: str, decimal_sep: str = ".") -> Decimal | None:
    """Parse '1.234,56', '$1,234.56', '-£150.00', '2,5'... into a Decimal (None if not a number)."""
    cleaned = re.sub(r"[^\d.,-]", "", text)
    thousands = "." if decimal_sep == "," else ","
    cleaned = cleaned.replace(thousands, "").replace(decimal_sep, ".")
    try:
        return Decimal(cleaned) if cleaned else None
    except InvalidOperation:
        return None


def parse_date(text: str) -> date | None:
    """Parse the first date found in ``text`` (day-first for numeric formats)."""
    for month_it, month_en in ITALIAN_MONTHS.items():
        text = re.sub(rf"\b{month_it}\b", month_en, text, flags=re.IGNORECASE)
    for candidate in DATE_RE.findall(text):
        for fmt in DATE_FORMATS:
            try:
                return datetime.strptime(candidate, fmt).date()
            except ValueError:
                continue
    return None


def detect_currency(text: str) -> str | None:
    """Most frequent currency symbol or ISO code in the document."""
    counts: dict[str, int] = {}
    for symbol, code in CURRENCY_SYMBOLS.items():
        counts[code] = counts.get(code, 0) + text.count(symbol)
    for code in CURRENCY_CODES:
        counts[code] = counts.get(code, 0) + len(re.findall(rf"\b{code}\b", text))
    best = max(counts, key=counts.get)
    return best if counts[best] > 0 else None


def find_label_value(text: str, labels: str) -> str | None:
    """Return the rest of the first line that starts with one of ``labels``."""
    match = re.search(rf"^\s*{labels}(?![a-z])\s*[:.]?\s*(.+)$", text, re.IGNORECASE | re.MULTILINE)
    return match.group(1).strip() if match else None


def labelled_amounts(text: str, labels: str, decimal_sep: str) -> list[tuple[int, str, Decimal]]:
    """All (position, line, last amount on the line) for lines starting with one of ``labels``.

    Lines without a money amount are skipped (e.g. "Tax ID: XX-0000000").
    """
    pattern = re.compile(rf"^\s*{labels}(?![a-z])(.*)$", re.IGNORECASE | re.MULTILINE)
    found = []
    for match in pattern.finditer(text):
        amounts = MONEY_RE.findall(match.group(1))
        if amounts:
            found.append((match.start(), match.group(0), parse_number(amounts[-1], decimal_sep)))
    return found


def find_amount(text: str, labels: str, decimal_sep: str) -> Decimal | None:
    """Last money amount on the first line starting with one of ``labels``."""
    found = labelled_amounts(text, labels, decimal_sep)
    return found[0][2] if found else None


def find_vat(text: str, decimal_sep: str) -> tuple[Decimal | None, Decimal | None]:
    """Return (VAT amount, VAT rate %).

    Uses a "Total VAT" line if present, otherwise sums every VAT line, so
    invoices with several rates (e.g. 22% and 10%) are handled. The rate is
    returned only when the invoice uses a single one.
    """
    vat_lines = labelled_amounts(text, VAT_LABELS, decimal_sep)
    rates = {Decimal(m.group(1).replace(",", ".")) for _, line, _ in vat_lines if (m := PERCENT_RE.search(line))}
    rate = rates.pop() if len(rates) == 1 else None
    total_vat = find_amount(text, TOTAL_VAT_LABELS, decimal_sep)
    if total_vat is not None:
        return total_vat, rate
    if not vat_lines:
        return None, None
    return sum((amount for *_, amount in vat_lines), Decimal("0")), rate


def find_date(text: str) -> date | None:
    """Date from a date label, else from the invoice-number line ("n. 12 del 03/05/2026"), else the first one."""
    for candidate in (find_label_value(text, DATE_LABELS), find_label_value(text, NUMBER_LABELS), text):
        if candidate and (found := parse_date(candidate)):
            return found
    return None


# ---------------------------------------------------------------- line items


def _column_index(header: list[str | None], names: tuple[str, ...]) -> int | None:
    cells = [(c or "").strip().lower() for c in header]
    for name in names:  # names are in priority order
        if name in cells:
            return cells.index(name)
    return None


def lines_from_tables(tables: list[list[list[str | None]]], decimal_sep: str) -> list[LineItem]:
    """Line items from ruled tables, mapping columns by their header names."""
    items: list[LineItem] = []
    for table in tables:
        if not table:
            continue
        header = table[0]
        cols = [_column_index(header, names) for names in (DESC_HEADERS, QTY_HEADERS, PRICE_HEADERS, AMOUNT_HEADERS)]
        if None in cols:
            continue  # not a line-item table
        d, q, p, a = cols
        for row in table[1:]:
            qty, price, amount = (parse_number(row[i] or "", decimal_sep) for i in (q, p, a))
            if qty is None or price is None or amount is None:
                continue
            description = " ".join((row[d] or "").split())  # wrapped cells contain "\n"
            items.append(LineItem(description, qty, price, amount))
    return items


def lines_from_text(text: str, decimal_sep: str) -> list[LineItem]:
    """Fallback for layouts without table borders.

    Reads the lines between the column header (a line containing both a
    description-like and an amount-like word) and the first totals line,
    keeping those that end with ``quantity  unit-price  amount``. A line
    without numbers right after an item is treated as the continuation of
    its description.
    """
    row_re = re.compile(rf"^(?P<desc>.+?)\s+(?P<qty>{QTY_RE})\s+(?P<price>\S*\d\S*)\s+(?P<amount>\S*\d\S*)$")
    items: list[LineItem] = []
    in_table = False
    for line in text.splitlines():
        line = line.strip()
        lower = line.lower()
        if not in_table:
            in_table = any(h in lower for h in DESC_HEADERS) and any(h in lower for h in AMOUNT_HEADERS)
            continue
        match = row_re.match(line)
        if match and MONEY_RE.search(match["amount"]):
            qty = parse_number(match["qty"], decimal_sep)
            price = parse_number(match["price"], decimal_sep)
            amount = parse_number(match["amount"], decimal_sep)
            if None not in (qty, price, amount):
                items.append(LineItem(match["desc"].strip(), qty, price, amount))
                continue
        # Checked after the item pattern, so an item like "Net cabling 2 £10.00 £20.00" is kept.
        if re.match(rf"^(?:{NET_LABELS}|{TOTAL_LABELS})(?![a-z])", line, re.IGNORECASE):
            break
        if items and line and not MONEY_RE.search(line):
            items[-1].description += " " + line
    return items


# ---------------------------------------------------------------- main entry point


def parse_text(text: str, tables: list | None = None, file: str = "") -> Invoice:
    """Extract all fields from already-extracted page text (and optional tables)."""
    inv = Invoice(file=file)
    sep = detect_decimal_sep(text)
    first_line = next((ln.strip() for ln in text.splitlines() if ln.strip()), None)
    inv.supplier = find_label_value(text, SUPPLIER_LABELS) or first_line
    number = find_label_value(text, NUMBER_LABELS)
    inv.number = number.split()[0].rstrip(",;") if number else None
    inv.date = find_date(text)
    inv.currency = detect_currency(text)
    # The totals block starts at the last "net" line: VAT and total are searched only
    # from there, so an item such as "Tax advisory 1 100.00 100.00" is not read as VAT.
    net_lines = labelled_amounts(text, NET_LABELS, sep)
    totals_text = text[net_lines[-1][0] :] if net_lines else text
    inv.net = net_lines[-1][2] if net_lines else None
    inv.vat, inv.vat_rate = find_vat(totals_text, sep)
    inv.total = find_amount(totals_text, TOTAL_LABELS, sep)
    inv.lines = lines_from_tables(tables or [], sep) or lines_from_text(text, sep)
    return inv


def extract_invoice(path: str | Path) -> Invoice:
    """Read a PDF and return an Invoice. Never raises: problems go in ``error``."""
    path = Path(path)
    try:
        with pdfplumber.open(path) as pdf:
            text = "\n".join(page.extract_text() or "" for page in pdf.pages)
            tables = [t for page in pdf.pages for t in page.extract_tables()]
    except Exception as exc:  # corrupted file, not a PDF, encrypted...
        return Invoice(file=path.name, path=path, error=f"Cannot read PDF: {exc}")
    if not text.strip():
        return Invoice(file=path.name, path=path, error="No text layer found (scanned PDF?); OCR is not supported")
    inv = parse_text(text, tables, file=path.name)
    inv.path = path
    return inv
