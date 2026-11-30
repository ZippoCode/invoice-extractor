from datetime import date
from decimal import Decimal
from pathlib import Path

from invoice_extractor.extract import Invoice, LineItem, extract_invoice, parse_text
from invoice_extractor.validate import (
    DUPLICATE,
    ERROR,
    INCOMPLETE,
    MISMATCH,
    OK,
    flag_duplicates,
    validate,
    validate_all,
)

SAMPLES = Path(__file__).resolve().parent.parent / "samples"
D = Decimal


def make_invoice(**overrides) -> Invoice:
    fields = dict(
        file="test.pdf",
        supplier="Test Supplier",
        number="T-1",
        date=date(2026, 1, 1),
        currency="EUR",
        net=D("150.00"),
        vat=D("33.00"),
        total=D("183.00"),
        lines=[LineItem("A", D("1"), D("100.00"), D("100.00")), LineItem("B", D("2"), D("25.00"), D("50.00"))],
    )
    fields.update(overrides)
    return Invoice(**fields)


def test_consistent_invoice_is_ok():
    inv = validate(make_invoice())
    assert inv.status == OK
    assert inv.issues == []


def test_one_cent_rounding_is_tolerated():
    assert validate(make_invoice(total=D("183.01"))).status == OK


def test_lines_not_matching_net_is_flagged():
    inv = validate(make_invoice(net=D("160.00"), total=D("193.00")))
    assert inv.status == MISMATCH
    assert any("Sum of lines" in issue for issue in inv.issues)


def test_net_plus_vat_not_matching_total_is_flagged():
    inv = validate(make_invoice(total=D("200.00")))
    assert inv.status == MISMATCH
    assert any("!= total" in issue for issue in inv.issues)


def test_wrong_line_amount_is_flagged():
    lines = [LineItem("A", D("3"), D("10.00"), D("40.00"))]
    inv = validate(make_invoice(lines=lines, net=D("40.00"), vat=D("0.00"), total=D("40.00")))
    assert inv.status == MISMATCH
    assert any(issue.startswith("Line 1") for issue in inv.issues)


def test_missing_fields_are_incomplete():
    inv = validate(parse_text("Some Company\nTotal 100.00\n"))
    assert inv.status == INCOMPLETE
    assert "number" in inv.issues[0] and "line items" in inv.issues[0]


def test_unreadable_pdf_is_error():
    inv = validate(Invoice(file="x.pdf", error="Cannot read PDF: boom"))
    assert inv.status == ERROR
    assert inv.issues == ["Cannot read PDF: boom"]


def test_sample_with_wrong_subtotal_is_flagged():
    inv = validate(extract_invoice(SAMPLES / "x1_wrong_subtotal.pdf"))
    assert inv.status == MISMATCH
    assert inv.issues == ["Sum of lines 609.00 != net 759.00 (diff 150.00)"]


def test_sample_with_wrong_total_is_flagged():
    inv = validate(extract_invoice(SAMPLES / "x2_wrong_total.pdf"))
    assert inv.status == MISMATCH
    assert inv.issues == ["Net 721.70 + VAT 158.77 = 880.47 != total 862.47 (diff -18.00)"]


def test_vat_not_matching_printed_rate_is_flagged():
    inv = validate(make_invoice(vat_rate=D("10")))  # 33.00 is 22% of 150.00, not 10%
    assert inv.status == MISMATCH
    assert inv.issues == ["VAT 33.00 is not 10% of net 150.00 (expected 15.00)"]


def test_vat_matching_printed_rate_is_ok():
    assert validate(make_invoice(vat_rate=D("22"))).status == OK


def test_duplicates_are_flagged_after_the_first():
    first, second, other = (
        make_invoice(file="1.pdf"),
        make_invoice(file="2.pdf"),
        make_invoice(file="3.pdf", number="T-2"),
    )
    second.supplier = "  test   SUPPLIER "  # same supplier, different spacing/case
    validate_all([first, second, other])
    assert [first.status, second.status, other.status] == [OK, DUPLICATE, OK]
    assert second.issues == ["Duplicate of 1.pdf (same supplier and invoice number)"]


def test_duplicate_keeps_a_more_serious_status():
    first = validate(make_invoice(file="1.pdf"))
    second = validate(make_invoice(file="2.pdf", total=D("999.00")))
    flag_duplicates([first, second])
    assert second.status == MISMATCH
    assert any(issue.startswith("Duplicate of") for issue in second.issues)


def test_sample_duplicate_is_flagged():
    invoices = validate_all([extract_invoice(SAMPLES / f) for f in ("a1_acme_example.pdf", "x3_duplicate_of_a1.pdf")])
    assert [inv.status for inv in invoices] == [OK, DUPLICATE]


def test_sample_statuses_match_expected(expected):
    invoices = validate_all([extract_invoice(SAMPLES / filename) for filename in sorted(expected)])
    assert {inv.file: inv.status for inv in invoices} == {f: e["status"] for f, e in expected.items()}
