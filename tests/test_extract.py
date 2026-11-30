import json
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from invoice_extractor.extract import detect_decimal_sep, extract_invoice, parse_date, parse_number, parse_text

D = Decimal
SAMPLES = Path(__file__).resolve().parent.parent / "samples"
EXPECTED = json.loads((SAMPLES / "expected.json").read_text())


@pytest.mark.parametrize("filename", sorted(EXPECTED))
def test_sample_invoice_matches_expected(filename):
    exp = EXPECTED[filename]
    inv = extract_invoice(SAMPLES / filename)

    assert inv.error is None
    assert inv.supplier == exp["supplier"]
    assert inv.number == exp["number"]
    assert inv.date == date.fromisoformat(exp["date"])
    assert inv.currency == exp["currency"]
    assert inv.net == Decimal(exp["net"])
    assert inv.vat == Decimal(exp["vat"])
    assert inv.total == Decimal(exp["total"])
    assert inv.vat_rate == (Decimal(exp["vat_rate"]) if exp["vat_rate"] else None)
    assert len(inv.lines) == len(exp["lines"])
    for got, want in zip(inv.lines, exp["lines"], strict=True):
        assert got.description == want["description"]
        assert got.quantity == Decimal(want["quantity"])
        assert got.unit_price == Decimal(want["unit_price"])
        assert got.amount == Decimal(want["amount"])


def test_samples_cover_at_least_three_layouts():
    layouts = {name[0] for name in EXPECTED}
    assert len(EXPECTED) >= 6
    assert {"a", "b", "c"} <= layouts


@pytest.mark.parametrize(
    "text, sep, value",
    [
        ("$1,234.56", ".", "1234.56"),
        ("1.234,56 EUR", ",", "1234.56"),
        ("£99.60", ".", "99.60"),
        ("2,5", ",", "2.5"),
        ("-£150.00", ".", "-150.00"),
        ("12", ".", "12"),
    ],
)
def test_parse_number(text, sep, value):
    assert parse_number(text, sep) == Decimal(value)


def test_parse_number_rejects_text():
    assert parse_number("n/a") is None


@pytest.mark.parametrize(
    "text, value",
    [
        ("2026-03-14", date(2026, 3, 14)),
        ("14/03/2026", date(2026, 3, 14)),
        ("14 March 2026", date(2026, 3, 14)),
        ("March 14, 2026", date(2026, 3, 14)),
        ("14 marzo 2026", date(2026, 3, 14)),
        ("no date here", None),
    ],
)
def test_parse_date(text, value):
    assert parse_date(text) == value


def test_detect_decimal_sep():
    assert detect_decimal_sep("Totale 1.234,56 EUR\nIVA 271,60") == ","
    assert detect_decimal_sep("Total $1,234.56\nTax $98.76") == "."


def test_pdf_without_text_is_reported_not_skipped(tmp_path):
    from fpdf import FPDF

    pdf = FPDF()
    pdf.add_page()
    pdf.rect(20, 20, 100, 50)  # only graphics, like a scanned page with no text layer
    path = tmp_path / "scan.pdf"
    pdf.output(str(path))

    inv = extract_invoice(path)
    assert inv.file == "scan.pdf"
    assert "No text layer" in inv.error


def test_corrupted_pdf_is_reported_not_raised(tmp_path):
    path = tmp_path / "broken.pdf"
    path.write_bytes(b"this is not a pdf")
    inv = extract_invoice(path)
    assert inv.error.startswith("Cannot read PDF")


def test_totals_are_read_from_the_totals_block_not_from_items():
    text = """Some Supplier Ltd
Invoice #: T-1
Date: 2026-01-10
Description Qty Unit Price Amount
Tax advisory 1 $100.00 $100.00
Net cabling 2 $50.00 $100.00
Total station rental 1 $300.00 $300.00
Subtotal $500.00
Tax (10%) $50.00
Total $550.00
"""
    inv = parse_text(text)
    assert [line.description for line in inv.lines] == ["Tax advisory", "Net cabling", "Total station rental"]
    assert (inv.net, inv.vat, inv.vat_rate, inv.total) == (D("500.00"), D("50.00"), D("10"), D("550.00"))


def test_several_vat_rates_are_summed():
    text = (
        "Fornitore: X S.r.l.\n"
        "Imponibile 1.000,00 EUR\nIVA 22% 110,00 EUR\nIVA 10% 50,00 EUR\nTotale fattura 1.160,00 EUR"
    )
    inv = parse_text(text)
    assert inv.vat == D("160.00")
    assert inv.vat_rate is None


def test_total_vat_line_wins_over_single_rates():
    text = "Net 1,000.00\nVAT 20% 100.00\nVAT 5% 25.00\nTotal VAT 125.00\nTotal 1,125.00"
    inv = parse_text(text)
    assert (inv.vat, inv.total) == (D("125.00"), D("1125.00"))


def test_date_on_the_number_line():
    inv = parse_text("Fattura n. 2026/7 del 03/05/2026\nScadenza 02/06/2026")
    assert inv.number == "2026/7"
    assert inv.date == date(2026, 5, 3)


def test_wrapped_description_in_text_layout():
    text = """Item Quantity Rate Amount
Annual support contract, 1 £1,800.00 £1,800.00
including monthly reports
Net £1,800.00"""
    inv = parse_text(text)
    assert [line.description for line in inv.lines] == ["Annual support contract, including monthly reports"]
