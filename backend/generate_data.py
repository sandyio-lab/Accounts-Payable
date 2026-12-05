import argparse
import copy
import json
import random
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFilter, ImageFont
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

DEFAULT_SEED = 20261130
COUNTS = {
    "clean": 140,
    "duplicate": 15,
    "quantity_mismatch": 12,
    "price_mismatch": 12,
    "total_error": 8,
    "unknown_vendor": 7,
    "bank_change": 6,
}
VENDORS = [
    ("V-01", "Asha Stationers", "2481"),
    ("V-02", "Metro Office Supply", "7310"),
    ("V-03", "Lotus Paper Traders", "5092"),
    ("V-04", "Pioneer Business Goods", "1843"),
    ("V-05", "Cedar Print House", "6620"),
    ("V-06", "Bluebird Stationery", "3907"),
    ("V-07", "Summit Office Mart", "8215"),
    ("V-08", "Brightline Supplies", "4168"),
]
PRODUCTS = [
    ("NB-100", "Notebook", Decimal("50.00")),
    ("PN-050", "Ball pen", Decimal("10.00")),
    ("FL-020", "Document folder", Decimal("25.00")),
]
START_DATE = date(2026, 3, 1)


def _money(value: Decimal) -> float:
    return float(value.quantize(Decimal("0.01")))


def _invoice_number(vendor_id: str, sequence: int) -> str:
    prefix = {
        "V-01": "AS",
        "V-02": "MO",
        "V-03": "LP",
        "V-04": "PB",
        "V-05": "CP",
        "V-06": "BS",
        "V-07": "SM",
        "V-08": "BL",
    }.get(vendor_id, "UV")
    return f"{prefix}-{sequence:04d}"


def _make_base_case(
    index: int,
    vendor: dict[str, str],
    rng: random.Random,
) -> dict[str, Any]:
    invoice_id = f"INV-{index:04d}"
    po_number = f"PO-{index:04d}"
    invoice_date = START_DATE + timedelta(days=rng.randint(0, 270))
    lines: list[dict[str, Any]] = []
    po_lines: list[dict[str, Any]] = []
    receipt_lines: list[dict[str, Any]] = []

    for line_no, (sku, description, unit_price) in enumerate(PRODUCTS[:2], start=1):
        quantity = rng.randint(8, 75)
        line_total = unit_price * quantity
        lines.append(
            {
                "line_no": line_no,
                "sku": sku,
                "description": description,
                "qty": quantity,
                "unit_price": _money(unit_price),
                "line_total": _money(line_total),
            }
        )
        po_lines.append(
            {
                "line_no": line_no,
                "sku": sku,
                "description": description,
                "qty": quantity,
                "unit_price": _money(unit_price),
            }
        )
        receipt_lines.append({"sku": sku, "qty_received": quantity})

    subtotal = sum(
        (Decimal(str(line["line_total"])) for line in lines), Decimal("0.00")
    )
    tax = (subtotal * Decimal("0.18")).quantize(Decimal("0.01"))
    total = subtotal + tax
    invoice = {
        "invoice_id": invoice_id,
        "vendor_id": vendor["vendor_id"],
        "vendor_name": vendor["vendor_name"],
        "invoice_number": _invoice_number(vendor["vendor_id"], index),
        "invoice_date": invoice_date.isoformat(),
        "due_date": (invoice_date + timedelta(days=30)).isoformat(),
        "currency": "INR",
        "po_number": po_number,
        "lines": lines,
        "subtotal": _money(subtotal),
        "tax_amount": _money(tax),
        "total": _money(total),
        "bank_account_last4": vendor["bank_account_last4"],
        "source_file": f"{invoice_id}.pdf",
        "received_at": datetime.combine(
            invoice_date, datetime.min.time(), tzinfo=timezone.utc
        ).isoformat(),
        "extraction": {"model": "synthetic-generator", "confidence": 1.0, "warnings": []},
    }
    po = {
        "po_number": po_number,
        "vendor_id": vendor["vendor_id"],
        "order_date": (invoice_date - timedelta(days=7)).isoformat(),
        "currency": "INR",
        "total_amount": _money(subtotal),
        "lines": po_lines,
    }
    receipt = {
        "receipt_id": f"RCPT-{index:04d}",
        "po_number": po_number,
        "received_date": (invoice_date - timedelta(days=2)).isoformat(),
        "lines": receipt_lines,
    }
    return {
        "invoice": invoice,
        "purchase_order": po,
        "receipt": receipt,
    }


def _render_pdf(case: dict[str, Any], path: Path, messy: bool) -> None:
    invoice = case["invoice"]
    doc = canvas.Canvas(str(path), pagesize=A4, invariant=1)
    doc.setTitle(invoice["invoice_id"])
    doc.setFont("Helvetica-Bold", 18)
    doc.drawString(48, 800, invoice["vendor_name"])
    doc.setFont("Helvetica", 11)
    rows = [
        f"Invoice: {invoice['invoice_number']}",
        f"Date: {invoice['invoice_date']}",
        f"Due date: {invoice['due_date']}",
        f"PO: {invoice['po_number']}",
        f"Currency: {invoice['currency']}",
        "",
        "SKU       Description              Qty     Unit price     Line total",
    ]
    for line in invoice["lines"]:
        rows.append(
            f"{line['sku']}   {line['description']}   {line['qty']}   "
            f"{line['unit_price']:.2f}   {line['line_total']:.2f}"
        )
    rows.extend(
        [
            "",
            f"Subtotal: {invoice['subtotal']:.2f}",
            f"Tax: {invoice['tax_amount']:.2f}",
            f"Total: {invoice['total']:.2f}",
            f"Bank account ending: {invoice['bank_account_last4']}",
        ]
    )
    y = 770
    step = 25 if not messy else 23
    for row in rows:
        doc.drawString(48, y, row)
        y -= step
    doc.save()


def _render_image(case: dict[str, Any], path: Path, messy: bool) -> None:
    invoice = case["invoice"]
    image = Image.new("RGB", (1240, 1754), "white")
    draw = ImageDraw.Draw(image)
    font = ImageFont.load_default(size=30)
    heading_font = ImageFont.load_default(size=42)
    rows = [
        (invoice["vendor_name"], heading_font),
        (f"Invoice: {invoice['invoice_number']}", font),
        (f"Date: {invoice['invoice_date']}", font),
        (f"Due date: {invoice['due_date']}", font),
        (f"PO: {invoice['po_number']}  Currency: {invoice['currency']}", font),
        ("SKU | Description | Qty | Unit price | Line total", font),
    ]
    rows.extend(
        (
            f"{line['sku']} | {line['description']} | {line['qty']} | "
            f"{line['unit_price']:.2f} | {line['line_total']:.2f}",
            font,
        )
        for line in invoice["lines"]
    )
    rows.extend(
        [
            (f"Subtotal: {invoice['subtotal']:.2f}", font),
            (f"Tax: {invoice['tax_amount']:.2f}", font),
            (f"Total: {invoice['total']:.2f}", font),
            (f"Bank account ending: {invoice['bank_account_last4']}", font),
        ]
    )
    x = 70 if not messy else 90
    y = 120 if not messy else 170
    gap = 82 if not messy else 92
    for text, text_font in rows:
        draw.text((x, y), text, fill="black", font=text_font)
        y += gap
    if messy:
        image = image.rotate(1.2, expand=False, fillcolor="white")
        image = image.filter(ImageFilter.GaussianBlur(radius=0.35))
    image.save(path, format="PNG")


def generate_dataset(output_dir: Path, seed: int = DEFAULT_SEED) -> dict[str, Any]:
    rng = random.Random(seed)
    vendors = [
        {
            "vendor_id": vendor_id,
            "vendor_name": name,
            "tax_id": f"GSTIN-SYN-{index:04d}",
            "bank_account_last4": bank_last4,
        }
        for index, (vendor_id, name, bank_last4) in enumerate(VENDORS, start=1)
    ]
    vendor_by_id = {vendor["vendor_id"]: vendor for vendor in vendors}
    cases: list[dict[str, Any]] = []
    labels: list[dict[str, Any]] = []
    next_index = 1
    clean_cases: list[dict[str, Any]] = []

    def append_case(
        case: dict[str, Any],
        label: str,
        issue_codes: list[str],
        needs_human: bool,
    ) -> None:
        cases.append(case)
        labels.append(
            {
                "invoice_id": case["invoice"]["invoice_id"],
                "label": label,
                "needs_human": needs_human,
                "expected_issue_codes": issue_codes,
            }
        )

    for _ in range(COUNTS["clean"]):
        vendor = rng.choice(vendors)
        case = _make_base_case(next_index, vendor, rng)
        next_index += 1
        clean_cases.append(case)
        append_case(case, "clean", [], False)

    for duplicate_number in range(COUNTS["duplicate"]):
        original = clean_cases[duplicate_number]
        case = copy.deepcopy(original)
        new_id = f"INV-{next_index:04d}"
        next_index += 1
        invoice = case["invoice"]
        invoice["invoice_id"] = new_id
        invoice["source_file"] = f"{new_id}.pdf"
        invoice["invoice_number"] = invoice["invoice_number"].replace("-", "")
        invoice["invoice_date"] = (
            date.fromisoformat(invoice["invoice_date"]) + timedelta(days=1)
        ).isoformat()
        invoice["received_at"] = datetime.combine(
            date.fromisoformat(invoice["invoice_date"]),
            datetime.min.time(),
            tzinfo=timezone.utc,
        ).isoformat()
        invoice["total"] = _money(Decimal(str(invoice["total"])) + Decimal("0.50"))
        append_case(case, "duplicate", ["DUPLICATE_INVOICE"], True)

    for _ in range(COUNTS["quantity_mismatch"]):
        vendor = rng.choice(vendors)
        case = _make_base_case(next_index, vendor, rng)
        next_index += 1
        first_line = case["invoice"]["lines"][0]
        case["receipt"]["lines"][0]["qty_received"] = first_line["qty"] - 1
        append_case(case, "quantity_mismatch", ["QTY_MISMATCH"], True)

    for _ in range(COUNTS["price_mismatch"]):
        vendor = rng.choice(vendors)
        case = _make_base_case(next_index, vendor, rng)
        next_index += 1
        invoice = case["invoice"]
        line = invoice["lines"][0]
        line["unit_price"] = _money(Decimal(str(line["unit_price"])) + Decimal("5.00"))
        line["line_total"] = _money(
            Decimal(str(line["unit_price"])) * Decimal(str(line["qty"]))
        )
        invoice["subtotal"] = _money(
            sum((Decimal(str(item["line_total"])) for item in invoice["lines"]), Decimal())
        )
        invoice["tax_amount"] = _money(
            Decimal(str(invoice["subtotal"])) * Decimal("0.18")
        )
        invoice["total"] = _money(
            Decimal(str(invoice["subtotal"])) + Decimal(str(invoice["tax_amount"]))
        )
        append_case(case, "price_mismatch", ["PRICE_MISMATCH"], True)

    for _ in range(COUNTS["total_error"]):
        vendor = rng.choice(vendors)
        case = _make_base_case(next_index, vendor, rng)
        next_index += 1
        invoice = case["invoice"]
        invoice["total"] = _money(Decimal(str(invoice["total"])) + Decimal("25.00"))
        append_case(case, "total_error", ["INVOICE_TOTAL_MISMATCH"], True)

    for unknown_number in range(COUNTS["unknown_vendor"]):
        unknown_vendor = {
            "vendor_id": f"V-UNKNOWN-{unknown_number + 1:02d}",
            "vendor_name": f"Unlisted Supplier {unknown_number + 1:02d}",
            "bank_account_last4": f"{rng.randint(0, 9999):04d}",
        }
        case = _make_base_case(next_index, unknown_vendor, rng)
        next_index += 1
        case["purchase_order"] = None
        case["receipt"] = None
        append_case(case, "unknown_vendor", ["UNKNOWN_VENDOR"], True)

    for _ in range(COUNTS["bank_change"]):
        vendor = rng.choice(vendors)
        case = _make_base_case(next_index, vendor, rng)
        next_index += 1
        changed = vendor["bank_account_last4"]
        while changed == vendor["bank_account_last4"]:
            changed = f"{rng.randint(0, 9999):04d}"
        case["invoice"]["bank_account_last4"] = changed
        append_case(case, "bank_change", ["BANK_ACCOUNT_CHANGED"], True)

    invoices_dir = output_dir / "invoices"
    invoices_dir.mkdir(parents=True, exist_ok=True)
    purchase_orders_by_number = {
        case["purchase_order"]["po_number"]: case["purchase_order"]
        for case in cases
        if case["purchase_order"] is not None
    }
    receipts_by_number = {
        case["receipt"]["receipt_id"]: case["receipt"]
        for case in cases
        if case["receipt"] is not None
    }
    purchase_orders = list(purchase_orders_by_number.values())
    receipts = list(receipts_by_number.values())

    for index, case in enumerate(cases, start=1):
        invoice = case["invoice"]
        extension = ".png" if index % 10 == 0 else ".pdf"
        invoice["source_file"] = f"{invoice['invoice_id']}{extension}"
        path = invoices_dir / invoice["source_file"]
        messy = index % 7 == 0
        if extension == ".png":
            _render_image(case, path, messy)
        else:
            _render_pdf(case, path, messy)

    labels_doc = {
        "seed": seed,
        "invoice_count": len(labels),
        "category_counts": dict(sorted(Counter(label["label"] for label in labels).items())),
        "invoices": labels,
    }
    all_data = {
        "vendors": vendors,
        "purchase_orders": purchase_orders,
        "receipts": receipts,
        "invoice_cases": cases,
        "labels": labels_doc,
    }
    for name, data in all_data.items():
        (output_dir / f"{name}.json").write_text(
            json.dumps(data, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
    return all_data


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate deterministic AP test data.")
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("generated_data"),
    )
    args = parser.parse_args()
    result = generate_dataset(args.output_dir, args.seed)
    print(
        f"Generated {result['labels']['invoice_count']} invoices in "
        f"{args.output_dir.resolve()}"
    )
    print(json.dumps(result["labels"]["category_counts"], indent=2))


if __name__ == "__main__":
    main()
