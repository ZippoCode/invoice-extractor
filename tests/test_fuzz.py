"""Random invoices in the three sample layouts: extraction must return exactly what was printed.

Each seed builds a different invoice (amounts up to millions, several VAT rates,
discounts, wrapped descriptions, descriptions starting with words like "Tax" or
"Net" that look like totals labels). A failing seed can be replayed alone with
``pytest tests/test_fuzz.py -k "seed-17"``.
"""

import random
from datetime import date, timedelta
from decimal import Decimal

import generate_samples as gen
import pytest

from invoice_extractor.extract import extract_invoice
from invoice_extractor.validate import OK, validate

STARTERS = [
    "Wireless mouse",
    "USB-C hub",
    "Tax advisory",
    "Net cabling",
    "Total station rental",
    "Data migration",
    "Item 4 spare part",
    "27-inch monitor",
    "Consulenza tecnica",
    "Licenza software annuale",
    "Setup fee",
    "Toner nero",
    "Paper A4, 80g",
]
EXTRA_WORDS = ["(hours)", "premium", "kit", "2m", "Q3", "remote", "on-site", "v2", "bundle", "extended"]
SUPPLIERS = {"A": gen.ACME, "B": gen.FITTIZIA, "C": gen.WIDGETS}
OTHER_RATES = {"A": ["0.05"], "B": ["0.10", "0.04"], "C": ["0.05"]}


def random_invoice(seed: int) -> dict:
    rnd = random.Random(seed)
    layout = "ABC"[seed % 3]
    issued = date(2020, 1, 1) + timedelta(days=rnd.randint(0, 3650))
    lines = []
    for _ in range(rnd.randint(1, 8)):
        desc = " ".join([rnd.choice(STARTERS)] + rnd.sample(EXTRA_WORDS, rnd.randint(0, 2)))
        if layout == "C" and rnd.random() < 0.2:
            desc += "\nincluding " + " ".join(rnd.sample(EXTRA_WORDS, 2))
        qty = str(rnd.randint(1, 50)) if rnd.random() < 0.8 else f"{rnd.randint(1, 40) / 4}"
        price = f"{Decimal(rnd.randint(1, 1_500_000)) / 100:.2f}"
        line = (desc, qty, price)
        if rnd.random() < 0.2:
            line += (rnd.choice(OTHER_RATES[layout]),)
        lines.append(line)
    if rnd.random() < 0.3:
        lines.append(("Discount", "1", f"-{rnd.randint(100, 5000)}.00"))
    return {
        "file": f"fuzz_{seed}.pdf",
        "layout": layout,
        **SUPPLIERS[layout],
        "customer": ["Random Test Customer", "1 Random Road, Nowhere"],
        "number": {"A": f"INV-{issued.year}-{seed:04d}", "B": f"{issued.year}/{seed:04d}", "C": f"EW-{seed}"}[layout],
        "date": issued.isoformat(),
        "inline_date": rnd.random() < 0.5,
        "lines": lines,
    }


@pytest.mark.parametrize("seed", range(60), ids=lambda s: f"seed-{s}")
def test_random_invoice_round_trip(seed, tmp_path):
    inv_data = random_invoice(seed)
    pdf, exp = gen.render(inv_data)
    path = tmp_path / inv_data["file"]
    pdf.output(str(path))

    inv = validate(extract_invoice(path))

    assert inv.number == exp["number"]
    assert inv.date == date.fromisoformat(exp["date"])
    assert inv.currency == exp["currency"]
    assert (inv.net, inv.vat, inv.total) == (Decimal(exp["net"]), Decimal(exp["vat"]), Decimal(exp["total"]))
    assert [line.description for line in inv.lines] == [line["description"] for line in exp["lines"]]
    assert [(line.quantity, line.unit_price, line.amount) for line in inv.lines] == [
        (Decimal(e["quantity"]), Decimal(e["unit_price"]), Decimal(e["amount"])) for e in exp["lines"]
    ]
    assert inv.status == OK, inv.issues
