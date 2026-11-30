# invoice-extractor

[![tests](https://github.com/ZippoCode/invoice-extractor/actions/workflows/tests.yml/badge.svg)](https://github.com/ZippoCode/invoice-extractor/actions/workflows/tests.yml)

Turn a folder of PDF invoices — from different suppliers, with different layouts — into
**one clean Excel file**, with every invoice **checked for errors**.

```
invoice-extract invoices/ -o invoices.xlsx
```

| What you get | |
|---|---|
| **Invoices** sheet | one row per invoice: supplier, number, date, currency, net, VAT %, VAT, total, validation status; the file name links to the PDF |
| **Line items** sheet | every line of every invoice: description, quantity, unit price, amount |
| **Summary** sheet | invoices per status, and totals per currency |
| **Validation** | lines add up to the net, VAT matches its rate, net + VAT = total, no duplicates. Problems are **flagged, never silently dropped** |

> All sample invoices in this repo are fictitious: companies, VAT numbers and addresses are invented.

## Quickstart

Requires Python 3.11+.

```bash
git clone <this-repo> && cd invoice-extractor
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"

invoice-extract samples -o output.xlsx   # run on the 11 sample invoices
pytest                                   # run the tests
```

More options:

```bash
invoice-extract a.pdf b.pdf more_invoices/ -o out.xlsx   # mix files and folders
invoice-extract archive/ -r -o out.xlsx                  # include subfolders
invoice-extract inbox/ --strict                          # exit code 1 if anything is flagged
python -m invoice_extractor --help
```

## Example

`samples/` contains 11 invoices in 3 deliberately different layouts:

| Layout | Language | Currency | Number format | Date format | Line items |
|---|---|---|---|---|---|
| A (`a*.pdf`) | English | USD | `1,234.56` | `2026-03-14` | ruled table |
| B (`b*.pdf`) | Italian | EUR | `1.234,56` | `14/03/2026`, or next to the number (`n. 2026/0518 del 12/09/2026`) | ruled table, extra "code" column; `b3` has two VAT rates |
| C (`c*.pdf`) | English | GBP | `£1,234.56` | `14 March 2026` | plain text, no borders; `c3` has a wrapped description and a discount |

Three of them (`x1`, `x2`, `x3`) contain deliberate problems. Console output:

```
OK          a1_acme_example.pdf
OK          a2_acme_example.pdf
OK          b1_fittizia_forniture.pdf
OK          b2_fittizia_forniture.pdf
OK          b3_fittizia_forniture.pdf
OK          c1_example_widgets.pdf
OK          c2_example_widgets.pdf
OK          c3_example_widgets.pdf
MISMATCH    x1_wrong_subtotal.pdf
              - Sum of lines 609.00 != net 759.00 (diff 150.00)
MISMATCH    x2_wrong_total.pdf
              - Net 721.70 + VAT 158.77 = 880.47 != total 862.47 (diff -18.00)
DUPLICATE   x3_duplicate_of_a1.pdf
              - Duplicate of a1_acme_example.pdf (same supplier and invoice number)

11 invoices processed, 8 OK, 3 flagged -> output.xlsx
```

The resulting **Invoices** sheet (File and Issues columns omitted here):

| Supplier | Invoice No | Date | Cur. | Net | VAT % | VAT | Total | Lines sum | Status |
|---|---|---|---|---:|---:|---:|---:|---:|---|
| Acme Example Supplies Ltd | INV-2026-0142 | 2026-03-14 | USD | 614.10 | 8 | 49.13 | 663.23 | 614.10 | OK |
| Acme Example Supplies Ltd | INV-2026-0187 | 2026-04-02 | USD | 1,752.45 | 8 | 140.20 | 1,892.65 | 1,752.45 | OK |
| Fittizia Forniture S.r.l. | 2026/0315 | 2026-03-21 | EUR | 727.40 | 22 | 160.03 | 887.43 | 727.40 | OK |
| Fittizia Forniture S.r.l. | 2026/0402 | 2026-05-08 | EUR | 6,525.00 | 22 | 1,435.50 | 7,960.50 | 6,525.00 | OK |
| Fittizia Forniture S.r.l. | 2026/0518 | 2026-09-12 | EUR | 2,248.00 | *(mixed)* | 451.60 | 2,699.60 | 2,248.00 | OK |
| Example Widgets Co. | EW-1001 | 2026-03-14 | GBP | 926.50 | 20 | 185.30 | 1,111.80 | 926.50 | OK |
| Example Widgets Co. | EW-1017 | 2026-06-30 | GBP | 2,550.00 | 20 | 510.00 | 3,060.00 | 2,550.00 | OK |
| Example Widgets Co. | EW-1032 | 2026-10-05 | GBP | 2,580.00 | 20 | 516.00 | 3,096.00 | 2,580.00 | OK |
| Acme Example Supplies Ltd | INV-2026-0199 | 2026-04-20 | USD | 759.00 | 8 | 60.72 | 819.72 | **609.00** | **MISMATCH** |
| Fittizia Forniture S.r.l. | 2026/0420 | 2026-06-03 | EUR | 721.70 | 22 | 158.77 | **862.47** | 721.70 | **MISMATCH** |
| Acme Example Supplies Ltd | INV-2026-0142 | 2026-03-14 | USD | 614.10 | 8 | 49.13 | 663.23 | 614.10 | **DUPLICATE** |

(*mixed*: `b3` has two VAT rates, so the cell is left empty and the VAT is the sum of both lines.)

The **Summary** sheet then totals only the invoices that passed every check:

| Currency | Invoices OK | Net | VAT | Total | Flagged |
|---|---:|---:|---:|---:|---:|
| EUR | 3 | 9,500.40 | 2,047.13 | 11,547.53 | 1 |
| GBP | 3 | 6,056.50 | 1,211.30 | 7,267.80 | 0 |
| USD | 2 | 2,366.55 | 189.33 | 2,555.88 | 2 |

In Excel the headers are styled and frozen, columns are sized, amounts use `#,##0.00`, dates are
real Excel dates, filters are on, and the status cell is green (OK), red (MISMATCH), orange
(DUPLICATE) or yellow (INCOMPLETE / ERROR).

**Invoices** sheet in Excel (shown with Italian regional settings, hence `1.234,56`):

![Invoices sheet in Excel](docs/excel-invoices.png)

**Summary** sheet:

![Summary sheet in Excel](docs/excel-summary.png)

## How it works

```
PDF ──pdfplumber──▶ text + tables ──extract.py──▶ Invoice ──validate.py──▶ status ──excel.py──▶ .xlsx
```

1. **Read** the text layer and any ruled tables with [pdfplumber](https://github.com/jsvine/pdfplumber).
2. **Find fields by label**, not by fixed position: e.g. the total is the amount on the line
   starting with `Total`, `Totale fattura`, `Amount due`... so new layouts with familiar wording
   work without new code. VAT and total are searched only in the totals block (after the net
   line), so an item called "Tax advisory" is never mistaken for the VAT.
3. **Normalise** numbers (`1,234.56` vs `1.234,56`, detected per document; negative discounts),
   dates (ISO, day-first, English or Italian month names) and currency (`€ $ £` or ISO code).
   Amounts are `Decimal`, not float.
4. **Line items** come from the ruled table (columns matched by header name, in any order);
   if there is no table, from text lines ending in `quantity  unit price  amount`, joining
   descriptions that wrap onto the next line.
5. **Validate** each invoice (1 cent tolerance):

   | Status | Meaning |
   |---|---|
   | `OK` | all fields found, all checks pass |
   | `MISMATCH` | numbers found but they don't add up: lines vs net, qty × price vs amount, VAT vs its rate, net + VAT vs total |
   | `DUPLICATE` | same supplier and invoice number as an earlier file in the batch |
   | `INCOMPLETE` | some required field was not found |
   | `ERROR` | the PDF could not be read (corrupted, or scanned without a text layer) |

## Tests

```bash
pytest          # 115 tests, ~2 seconds
ruff check .    # lint
```

- every sample invoice is compared field by field with `samples/expected.json`;
- validation is tested on hand-written cases and on the three deliberately wrong samples;
- a **fuzz test** renders 60 random invoices in the three layouts (amounts up to millions,
  several VAT rates, discounts, wrapped and tricky descriptions such as "Tax advisory" or
  "Net cabling") and checks that the extractor returns exactly what was printed;
- the CLI is tested end to end, reading the generated workbook back.

CI runs lint and tests on Python 3.11, 3.12 and 3.13 (`.github/workflows/tests.yml`).

## Project layout

```
src/invoice_extractor/
  extract.py    PDF -> Invoice (labels, number/date parsing, line items)
  validate.py   consistency and duplicate checks -> status + issues
  excel.py      formatted workbook: "Invoices", "Line items", "Summary"
  cli.py        the invoice-extract command
scripts/generate_samples.py   regenerates samples/*.pdf and samples/expected.json
tests/                        pytest suite (samples, validation, fuzz, CLI)
```

To regenerate the sample invoices: `python scripts/generate_samples.py`.

## Limitations

- **No OCR.** Only PDFs with a text layer (generated by software) are supported. Scanned
  invoices are reported as `ERROR`, not skipped. *Extension:* add an OCR step
  (e.g. Tesseract via `ocrmypdf`) before extraction.
- **Label-based heuristics.** Fields are found through a list of common English and Italian
  labels. Unusual wording needs a new synonym (one line in `extract.py`); for a client with a
  few fixed suppliers, a dedicated per-supplier template is the more robust option.
- **Numeric dates are read day-first** (`03/04/2026` = 3 April). US month-first dates would
  need a per-supplier setting.
- **Line items** must have quantity, unit price and amount on the same row.
- **Supplier** is taken from a label (`From:`, `Fornitore:`...) or, failing that, the first line
  of the page; the customer's VAT number and due date are not extracted.
- Tested on the included synthetic samples and on random synthetic invoices in the same
  three layouts; real-world invoices typically need a short tuning round on a handful of examples.

## License

MIT — see [LICENSE](LICENSE).
