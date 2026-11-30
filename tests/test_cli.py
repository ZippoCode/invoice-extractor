import shutil
from datetime import datetime
from pathlib import Path

import pytest
from openpyxl import load_workbook

from invoice_extractor import cli
from invoice_extractor.cli import main

SAMPLES = Path(__file__).resolve().parent.parent / "samples"


def test_cli_writes_formatted_workbook(tmp_path, capsys, expected):
    out = tmp_path / "out.xlsx"
    assert main([str(SAMPLES), "-o", str(out)]) == 0
    n_ok = sum(e["status"] == "OK" for e in expected.values())
    assert f"{len(expected)} invoices processed, {n_ok} OK, {len(expected) - n_ok} flagged" in capsys.readouterr().out

    wb = load_workbook(out)
    assert wb.sheetnames == ["Invoices", "Line items", "Summary"]

    ws = wb["Invoices"]
    headers = [c.value for c in ws[1]]
    assert headers[:3] == ["File", "Supplier", "Invoice No"]
    assert ws.max_row == 1 + len(expected)
    assert ws.freeze_panes == "B2"
    rows = {r[0]: r for r in ws.iter_rows(min_row=2, values_only=True)}
    status = headers.index("Status")
    assert {f: r[status] for f, r in rows.items()} == {f: e["status"] for f, e in expected.items()}
    assert isinstance(rows["a1_acme_example.pdf"][headers.index("Date")], datetime)
    assert rows["a1_acme_example.pdf"][headers.index("VAT %")] == 8
    assert ws.cell(row=2, column=headers.index("Total") + 1).number_format == "#,##0.00"
    # The file name links to the PDF, relative to the workbook.
    link = ws.cell(row=2, column=1).hyperlink.target
    assert (out.parent / link).resolve() == (SAMPLES / ws.cell(row=2, column=1).value).resolve()

    lines = wb["Line items"]
    assert lines.max_row - 1 == sum(len(e["lines"]) for e in expected.values())


def test_summary_sheet_totals_only_ok_invoices(tmp_path, expected):
    out = tmp_path / "out.xlsx"
    main([str(SAMPLES), "-o", str(out)])
    ws = load_workbook(out)["Summary"]
    rows = list(ws.iter_rows(values_only=True))
    by_status = {r[0]: r[1] for r in rows[2:7]}
    assert by_status == {s: sum(e["status"] == s for e in expected.values()) for s in by_status}
    usd = next(r for r in rows if r[0] == "USD")
    ok_usd = [e for e in expected.values() if e["currency"] == "USD" and e["status"] == "OK"]
    assert usd[1] == len(ok_usd)
    assert usd[4] == pytest.approx(sum(float(e["total"]) for e in ok_usd))


def test_cli_strict_mode_fails_on_flagged_invoices(tmp_path):
    assert main([str(SAMPLES), "-o", str(tmp_path / "out.xlsx"), "--strict"]) == 1


def test_cli_accepts_single_files_and_strict_passes_when_clean(tmp_path, capsys):
    assert (
        main(
            [
                str(SAMPLES / "a1_acme_example.pdf"),
                str(SAMPLES / "c1_example_widgets.pdf"),
                "-o",
                str(tmp_path / "out.xlsx"),
                "--strict",
            ]
        )
        == 0
    )
    assert "2 invoices processed, 2 OK" in capsys.readouterr().out


def test_cli_recursive(tmp_path, capsys):
    nested = tmp_path / "in" / "2026" / "march"
    nested.mkdir(parents=True)
    shutil.copy(SAMPLES / "a1_acme_example.pdf", nested)
    with pytest.raises(SystemExit):  # without -r there are no PDFs at the top level
        main([str(tmp_path / "in"), "-o", str(tmp_path / "out.xlsx")])
    assert main([str(tmp_path / "in"), "-r", "-o", str(tmp_path / "out.xlsx")]) == 0
    assert "1 invoices processed, 1 OK" in capsys.readouterr().out


def test_cli_rejects_missing_path(tmp_path):
    with pytest.raises(SystemExit):
        main([str(tmp_path / "nope"), "-o", str(tmp_path / "out.xlsx")])


def test_cli_reports_locked_output(tmp_path, monkeypatch, capsys):
    def locked(*_):
        raise PermissionError

    monkeypatch.setattr(cli, "write_excel", locked)
    assert main([str(SAMPLES / "a1_acme_example.pdf"), "-o", str(tmp_path / "out.xlsx")]) == 2
    assert "is it open in Excel?" in capsys.readouterr().err
