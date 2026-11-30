"""Generate the fictitious sample invoices used by the demo and the tests.

All companies, people, VAT numbers and addresses below are invented.
Run from the repo root:

    python scripts/generate_samples.py

It writes the PDFs to ``samples/`` together with ``samples/expected.json``,
which holds the values actually printed on each PDF (the ground truth the
tests compare the extractor against). ``tests/test_fuzz.py`` also reuses
``render()`` to build random invoices in the same three layouts.
"""

from __future__ import annotations

import json
from datetime import UTC, date, datetime
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

from fpdf import FPDF
from fpdf.fonts import FontFace

OUT_DIR = Path(__file__).resolve().parent.parent / "samples"
CENT = Decimal("0.01")
FOOTER = "SAMPLE - NOT A REAL INVOICE. All names, numbers and addresses are fictitious."

ACME = {
    "supplier": "Acme Example Supplies Ltd",
    "address": ["123 Example Street", "Faketown, ZZ 00000"],
    "vat_id": "Tax ID: XX-0000000",
    "currency": "USD",
    "vat_rate": "0.08",
}
FITTIZIA = {
    "supplier": "Fittizia Forniture S.r.l.",
    "address": ["Via dell'Esempio 1", "00000 Cittafinta (XX)"],
    "vat_id": "P.IVA IT00000000000",
    "currency": "EUR",
    "vat_rate": "0.22",
}
WIDGETS = {
    "supplier": "Example Widgets Co.",
    "address": ["Unit 0, Fictional Park", "Mocktown, ZZ0 0ZZ"],
    "vat_id": "VAT No. GB000000000",
    "currency": "GBP",
    "vat_rate": "0.20",
}

# Line items are (description, qty, unit price[, VAT rate if different from the default]).
# A "\n" in a description makes it wrap onto a second line (layout C).
# "override" prints totals that do NOT match the line items, to demo validation.
INVOICES = [
    {
        "file": "a1_acme_example.pdf",
        "layout": "A",
        **ACME,
        "customer": ["Placeholder Customer Inc.", "1 Nowhere Road, Sampleville"],
        "number": "INV-2026-0142",
        "date": "2026-03-14",
        "lines": [
            ("Wireless mouse", "4", "24.90"),
            ("USB-C docking station", "2", "189.00"),
            ("Laptop stand, aluminium", "3", "45.50"),
        ],
    },
    {
        "file": "a2_acme_example.pdf",
        "layout": "A",
        **ACME,
        "customer": ["Demo Buyer LLC", "99 Imaginary Avenue, Mocksburg"],
        "number": "INV-2026-0187",
        "date": "2026-04-02",
        "lines": [
            ("27-inch monitor", "5", "219.99"),
            ("HDMI cable 2m", "10", "8.75"),
            ("Ergonomic keyboard", "5", "74.00"),
            ("On-site setup (hours)", "3", "65.00"),
        ],
    },
    {
        "file": "b1_fittizia_forniture.pdf",
        "layout": "B",
        **FITTIZIA,
        "customer": ["Cliente di Prova S.p.A.", "Piazza Inventata 7, 00000 Paesefinto"],
        "number": "2026/0315",
        "date": "2026-03-21",
        "lines": [
            ("Risma carta A4 80g", "40", "4,35"),
            ("Toner stampante laser", "6", "78,90"),
            ("Raccoglitori ad anelli", "25", "3,20"),
        ],
    },
    {
        "file": "b2_fittizia_forniture.pdf",
        "layout": "B",
        **FITTIZIA,
        "customer": ["Studio Esempio Associati", "Corso Immaginario 12, 00000 Borgofalso"],
        "number": "2026/0402",
        "date": "2026-05-08",
        "lines": [
            ("Sedia ergonomica da ufficio", "4", "1.249,00"),
            ("Scrivania regolabile", "2", "689,50"),
            ("Consulenza allestimento (ore)", "2,5", "60,00"),
        ],
    },
    {
        # Two VAT rates, and the date written next to the number ("... del 12/09/2026").
        "file": "b3_fittizia_forniture.pdf",
        "layout": "B",
        **FITTIZIA,
        "customer": ["Bar Immaginario di Prova", "Via Senzanome 3, 00000 Cittafinta"],
        "number": "2026/0518",
        "date": "2026-09-12",
        "inline_date": True,
        "lines": [
            ("Macchina caffe professionale", "1", "1.890,00"),
            ("Caffe in grani 1kg", "20", "14,50", "0.10"),
            ("Zucchero in bustine (conf.)", "10", "6,80", "0.10"),
        ],
    },
    {
        "file": "c1_example_widgets.pdf",
        "layout": "C",
        **WIDGETS,
        "customer": ["Sample Client Ltd", "42 Pretend Lane, Faux City"],
        "number": "EW-1001",
        "date": "2026-03-14",
        "lines": [
            ("Website maintenance (hours)", "7.5", "85.00"),
            ("Hosting plan - annual", "1", "240.00"),
            ("SSL certificate", "1", "49.00"),
        ],
    },
    {
        "file": "c2_example_widgets.pdf",
        "layout": "C",
        **WIDGETS,
        "customer": ["Imaginary Retail Group", "7 Nonexistent Square, Testbury"],
        "number": "EW-1017",
        "date": "2026-06-30",
        "lines": [
            ("Logo redesign", "1", "1,200.00"),
            ("Brand guidelines document", "1", "650.00"),
            ("Social media templates", "12", "35.00"),
            ("Revision rounds (hours)", "4", "70.00"),
        ],
    },
    {
        # A description wrapping onto two lines and a negative discount line.
        "file": "c3_example_widgets.pdf",
        "layout": "C",
        **WIDGETS,
        "customer": ["Sample Client Ltd", "42 Pretend Lane, Faux City"],
        "number": "EW-1032",
        "date": "2026-10-05",
        "lines": [
            ("Annual support contract,\nincluding monthly reports", "1", "1,800.00"),
            ("Training workshop (half day)", "2", "450.00"),
            ("Loyalty discount", "1", "-120.00"),
        ],
    },
    {
        # Deliberately wrong: printed subtotal includes 150.00 not backed by any line.
        "file": "x1_wrong_subtotal.pdf",
        "layout": "A",
        **ACME,
        "customer": ["Placeholder Customer Inc.", "1 Nowhere Road, Sampleville"],
        "number": "INV-2026-0199",
        "date": "2026-04-20",
        "lines": [
            ("Webcam HD", "6", "59.00"),
            ("Headset with microphone", "6", "42.50"),
        ],
        "override": {"net_delta": "150.00"},
    },
    {
        # Deliberately wrong: printed total is 18.00 lower than net + VAT (a typo).
        "file": "x2_wrong_total.pdf",
        "layout": "B",
        **FITTIZIA,
        "customer": ["Cliente di Prova S.p.A.", "Piazza Inventata 7, 00000 Paesefinto"],
        "number": "2026/0420",
        "date": "2026-06-03",
        "lines": [
            ("Monitor 24 pollici", "3", "189,00"),
            ("Tastiera e mouse wireless", "3", "36,90"),
            ("Cavo di rete 5m", "11", "4,00"),
        ],
        "override": {"total_delta": "-18.00"},
    },
]
# Deliberately wrong: the same invoice as a1 received twice under another file name.
INVOICES.append({**INVOICES[0], "file": "x3_duplicate_of_a1.pdf", "duplicate_of": "a1_acme_example.pdf"})


# ---------------------------------------------------------------- number helpers


def to_dec(text: str) -> Decimal:
    """Parse the human-written numbers in INVOICES (either 1,234.56 or 1.234,56)."""
    if "," in text and ("." not in text or text.rfind(",") > text.rfind(".")):
        text = text.replace(".", "").replace(",", ".")
    else:
        text = text.replace(",", "")
    return Decimal(text)


def fmt(value: Decimal, decimal_sep: str, symbol: str = "") -> str:
    """1234.5 -> '1,234.50' (or '1.234,50'); the sign goes before the symbol: '-£50.00'."""
    s = f"{abs(value):,.2f}"
    if decimal_sep == ",":
        s = s.replace(",", "_").replace(".", ",").replace("_", ".")
    return ("-" if value < 0 else "") + symbol + s


def fmt_qty(value: Decimal, decimal_sep: str) -> str:
    s = f"{value.normalize():f}"
    return s.replace(".", ",") if decimal_sep == "," else s


def pct(rate: Decimal) -> str:
    return f"{(rate * 100).normalize():f}"


def compute(inv: dict) -> dict:
    """Compute line amounts, VAT per rate and totals; apply deliberate errors if requested."""
    default_rate = Decimal(inv["vat_rate"])
    lines, bases = [], {}
    for desc, qty, price, *rate in inv["lines"]:
        q, p = to_dec(qty), to_dec(price)
        amount = (q * p).quantize(CENT, ROUND_HALF_UP)
        lines.append((desc, q, p, amount))
        r = Decimal(rate[0]) if rate else default_rate
        bases[r] = bases.get(r, Decimal("0")) + amount
    override = inv.get("override", {})
    bases[default_rate] = bases.get(default_rate, Decimal("0")) + Decimal(override.get("net_delta", "0"))
    vat_lines = [(r, (base * r).quantize(CENT, ROUND_HALF_UP)) for r, base in sorted(bases.items(), reverse=True)]
    net = sum(bases.values(), Decimal("0"))
    vat = sum((v for _, v in vat_lines), Decimal("0"))
    total = net + vat + Decimal(override.get("total_delta", "0"))
    return {"lines": lines, "vat_lines": vat_lines, "net": net, "vat": vat, "total": total}


# ---------------------------------------------------------------- PDF layouts


def new_pdf() -> FPDF:
    pdf = FPDF(format="A4")
    pdf.set_creation_date(datetime(2026, 1, 1, tzinfo=UTC))  # reproducible files
    pdf.set_auto_page_break(auto=True, margin=20)
    pdf.add_page()
    return pdf


def footer(pdf: FPDF) -> None:
    pdf.set_auto_page_break(auto=False)
    pdf.set_y(-18)
    pdf.set_font("Helvetica", "I", 8)
    pdf.set_text_color(150, 150, 150)
    pdf.cell(0, 5, FOOTER, align="C")
    pdf.set_text_color(0, 0, 0)


def totals_row(pdf: FPDF, label: str, value: str, bold: bool = False) -> None:
    pdf.set_font("Helvetica", "B" if bold else "", 11)
    pdf.set_x(110)
    pdf.cell(50, 7, label)
    pdf.cell(40, 7, value, align="R", new_x="LMARGIN", new_y="NEXT")


def layout_a(inv: dict, calc: dict) -> FPDF:
    """Classic English invoice: USD, full-grid table, ISO dates."""
    pdf = new_pdf()
    pdf.set_font("Helvetica", "B", 16)
    pdf.cell(0, 8, inv["supplier"], new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 10)
    for line in inv["address"] + [inv["vat_id"]]:
        pdf.cell(0, 5, line, new_x="LMARGIN", new_y="NEXT")
    pdf.ln(6)
    pdf.set_font("Helvetica", "B", 22)
    pdf.set_text_color(30, 60, 120)
    pdf.cell(0, 10, "INVOICE", new_x="LMARGIN", new_y="NEXT")
    pdf.set_text_color(0, 0, 0)
    pdf.set_font("Helvetica", "", 11)
    pdf.cell(0, 6, f"Invoice #: {inv['number']}", new_x="LMARGIN", new_y="NEXT")
    pdf.cell(0, 6, f"Date: {inv['date']}", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(4)
    pdf.set_font("Helvetica", "B", 11)
    pdf.cell(0, 6, "Bill to", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 11)
    for line in inv["customer"]:
        pdf.cell(0, 5, line, new_x="LMARGIN", new_y="NEXT")
    pdf.ln(6)

    pdf.set_font("Helvetica", "", 10)
    with pdf.table(col_widths=(90, 20, 40, 40), text_align=("LEFT", "RIGHT", "RIGHT", "RIGHT")) as table:
        table.row(["Description", "Qty", "Unit Price", "Amount"])
        for desc, qty, price, amount in calc["lines"]:
            table.row([desc, fmt_qty(qty, "."), fmt(price, ".", "$"), fmt(amount, ".", "$")])
    pdf.ln(4)
    totals_row(pdf, "Subtotal", fmt(calc["net"], ".", "$"))
    for rate, vat in calc["vat_lines"]:
        totals_row(pdf, f"Tax ({pct(rate)}%)", fmt(vat, ".", "$"))
    totals_row(pdf, "Total", f"USD {fmt(calc['total'], '.')}", bold=True)
    pdf.ln(6)
    pdf.set_font("Helvetica", "", 9)
    pdf.cell(0, 5, "All amounts in USD. Payment due within 30 days.", new_x="LMARGIN", new_y="NEXT")
    footer(pdf)
    return pdf


def layout_b(inv: dict, calc: dict) -> FPDF:
    """Italian invoice: EUR, comma decimals, dd/mm/yyyy, extra code column."""
    pdf = new_pdf()
    pdf.set_font("Helvetica", "B", 18)
    pdf.cell(0, 10, "FATTURA", align="R", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 10)
    pdf.cell(0, 5, f"Fornitore: {inv['supplier']}", new_x="LMARGIN", new_y="NEXT")
    for line in inv["address"] + [inv["vat_id"]]:
        pdf.cell(0, 5, line, new_x="LMARGIN", new_y="NEXT")
    pdf.ln(4)
    pdf.cell(0, 5, f"Cliente: {inv['customer'][0]}", new_x="LMARGIN", new_y="NEXT")
    pdf.cell(0, 5, inv["customer"][1], new_x="LMARGIN", new_y="NEXT")
    pdf.ln(4)
    day = date.fromisoformat(inv["date"]).strftime("%d/%m/%Y")
    pdf.set_font("Helvetica", "B", 11)
    if inv.get("inline_date"):
        pdf.cell(0, 6, f"Fattura n. {inv['number']} del {day}", new_x="LMARGIN", new_y="NEXT")
    else:
        pdf.cell(0, 6, f"Fattura n. {inv['number']}", new_x="LMARGIN", new_y="NEXT")
        pdf.cell(0, 6, f"Data: {day}", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(5)

    pdf.set_font("Helvetica", "", 10)
    with pdf.table(
        col_widths=(20, 80, 20, 35, 35),
        text_align=("LEFT", "LEFT", "RIGHT", "RIGHT", "RIGHT"),
        headings_style=FontFace(emphasis="BOLD", fill_color=(225, 235, 225)),
    ) as table:
        table.row(["Cod.", "Descrizione", "Q.tà", "Prezzo unit.", "Importo"])
        for i, (desc, qty, price, amount) in enumerate(calc["lines"], start=1):
            table.row([f"ART{i:03d}", desc, fmt_qty(qty, ","), fmt(price, ","), fmt(amount, ",")])
    pdf.ln(4)
    totals_row(pdf, "Imponibile", f"{fmt(calc['net'], ',')} EUR")
    for rate, vat in calc["vat_lines"]:
        totals_row(pdf, f"IVA {pct(rate)}%", f"{fmt(vat, ',')} EUR")
    totals_row(pdf, "Totale fattura", f"{fmt(calc['total'], ',')} EUR", bold=True)
    pdf.ln(6)
    pdf.set_font("Helvetica", "", 9)
    pdf.cell(0, 5, "Pagamento: bonifico bancario a 30 giorni data fattura.", new_x="LMARGIN", new_y="NEXT")
    footer(pdf)
    return pdf


def layout_c(inv: dict, calc: dict) -> FPDF:
    """Minimal invoice: GBP, no table grid, long-form dates."""
    pdf = new_pdf()
    pdf.set_font("Helvetica", "", 26)
    pdf.cell(0, 12, "Invoice", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(2)
    pdf.set_font("Helvetica", "", 10)
    issued = date.fromisoformat(inv["date"])
    pdf.cell(0, 5, f"From: {inv['supplier']}", new_x="LMARGIN", new_y="NEXT")
    for line in inv["address"] + [inv["vat_id"]]:
        pdf.cell(0, 5, line, new_x="LMARGIN", new_y="NEXT")
    pdf.ln(3)
    pdf.cell(0, 5, f"To: {inv['customer'][0]}", new_x="LMARGIN", new_y="NEXT")
    pdf.cell(0, 5, inv["customer"][1], new_x="LMARGIN", new_y="NEXT")
    pdf.ln(3)
    pdf.cell(0, 5, f"Invoice number: {inv['number']}", new_x="LMARGIN", new_y="NEXT")
    pdf.cell(0, 5, f"Issue date: {issued.day} {issued:%B %Y}", new_x="LMARGIN", new_y="NEXT")
    pdf.cell(0, 5, "Due date: 30 days from issue", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(8)

    widths = (95, 20, 35, 40)
    aligns = ("L", "R", "R", "R")
    pdf.set_font("Helvetica", "B", 10)
    for text, w, a in zip(("Item", "Quantity", "Rate", "Amount"), widths, aligns, strict=True):
        pdf.cell(w, 7, text, align=a)
    pdf.ln(9)
    pdf.set_font("Helvetica", "", 10)
    for desc, qty, price, amount in calc["lines"]:
        first, *rest = desc.split("\n")
        cells = (first, fmt_qty(qty, "."), fmt(price, ".", "£"), fmt(amount, ".", "£"))
        for text, w, a in zip(cells, widths, aligns, strict=True):
            pdf.cell(w, 7, text, align=a)
        pdf.ln(7)
        for continuation in rest:
            pdf.set_text_color(90, 90, 90)
            pdf.cell(widths[0], 5, continuation)
            pdf.set_text_color(0, 0, 0)
            pdf.ln(6)
    pdf.ln(6)
    totals_row(pdf, "Net", fmt(calc["net"], ".", "£"))
    for rate, vat in calc["vat_lines"]:
        totals_row(pdf, f"VAT {pct(rate)}%", fmt(vat, ".", "£"))
    totals_row(pdf, "Amount due", fmt(calc["total"], ".", "£"), bold=True)
    footer(pdf)
    return pdf


LAYOUTS = {"A": layout_a, "B": layout_b, "C": layout_c}


def render(inv: dict) -> tuple[FPDF, dict]:
    """Build the PDF for one invoice and return it with the values it prints."""
    calc = compute(inv)
    pdf = LAYOUTS[inv["layout"]](inv, calc)
    lines_sum = sum((amount for *_, amount in calc["lines"]), Decimal("0"))
    if inv.get("duplicate_of"):
        status = "DUPLICATE"
    elif lines_sum == calc["net"] and calc["net"] + calc["vat"] == calc["total"]:
        status = "OK"
    else:
        status = "MISMATCH"
    expected = {
        "supplier": inv["supplier"],
        "number": inv["number"],
        "date": inv["date"],
        "currency": inv["currency"],
        "net": str(calc["net"]),
        "vat": str(calc["vat"]),
        "total": str(calc["total"]),
        "vat_rate": pct(calc["vat_lines"][0][0]) if len(calc["vat_lines"]) == 1 else None,
        "lines": [
            {"description": d.replace("\n", " "), "quantity": str(q), "unit_price": str(p), "amount": str(a)}
            for d, q, p, a in calc["lines"]
        ],
        "status": status,
    }
    return pdf, expected


def main() -> None:
    OUT_DIR.mkdir(exist_ok=True)
    expected = {}
    for inv in INVOICES:
        pdf, expected[inv["file"]] = render(inv)
        pdf.output(str(OUT_DIR / inv["file"]))
        print(f"wrote samples/{inv['file']}")
    (OUT_DIR / "expected.json").write_text(json.dumps(expected, indent=2, ensure_ascii=False) + "\n")
    print("wrote samples/expected.json")


if __name__ == "__main__":
    main()
