"""Command line entry point: ``invoice-extract <pdf_folder> -o output.xlsx``."""

from __future__ import annotations

import argparse
import sys
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

from .excel import write_excel
from .extract import extract_invoice
from .validate import OK, validate_all


def _version() -> str:
    try:
        return version("invoice-extractor")
    except PackageNotFoundError:  # running from a source checkout without install
        return "unknown"


def collect_pdfs(paths: list[Path], recursive: bool) -> list[Path]:
    """PDF files from the given files and folders, sorted and without duplicates."""
    found: set[Path] = set()
    for path in paths:
        if path.is_dir():
            pattern = "**/*" if recursive else "*"
            found.update(p for p in path.glob(pattern) if p.is_file() and p.suffix.lower() == ".pdf")
        elif path.is_file() and path.suffix.lower() == ".pdf":
            found.add(path)
    return sorted(found)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="invoice-extract",
        description="Extract data from text-based PDF invoices, validate it and export it to Excel.",
    )
    parser.add_argument("paths", nargs="+", type=Path, metavar="PATH", help="PDF files and/or folders containing PDFs")
    parser.add_argument(
        "-o", "--output", type=Path, default=Path("invoices.xlsx"), help="Excel file to write (default: invoices.xlsx)"
    )
    parser.add_argument("-r", "--recursive", action="store_true", help="also look for PDFs in subfolders")
    parser.add_argument("--strict", action="store_true", help="exit with code 1 if any invoice is not OK")
    parser.add_argument("--version", action="version", version=f"%(prog)s {_version()}")
    args = parser.parse_args(argv)

    missing = [str(p) for p in args.paths if not p.exists()]
    if missing:
        parser.error(f"not found: {', '.join(missing)}")
    pdfs = collect_pdfs(args.paths, args.recursive)
    if not pdfs:
        parser.error("no PDF files found")

    invoices = validate_all([extract_invoice(pdf) for pdf in pdfs])
    try:
        write_excel(invoices, args.output)
    except PermissionError:
        print(f"error: cannot write {args.output} - is it open in Excel?", file=sys.stderr)
        return 2

    for inv in invoices:
        print(f"{inv.status:<11} {inv.file}")
        for issue in inv.issues:
            print(f"{'':<11}   - {issue}")
    not_ok = sum(inv.status != OK for inv in invoices)
    print(f"\n{len(invoices)} invoices processed, {len(invoices) - not_ok} OK, {not_ok} flagged -> {args.output}")
    return 1 if args.strict and not_ok else 0


if __name__ == "__main__":
    sys.exit(main())
