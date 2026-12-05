import argparse
import json
from datetime import date
from pathlib import Path
from typing import Any

from sqlalchemy import select

from database import get_session_factory
from models import PurchaseOrder, Receipt, Vendor


def _date(value: str | None) -> date | None:
    return date.fromisoformat(value) if value else None


def _read_json(path: Path) -> list[dict[str, Any]]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise RuntimeError(f"Could not read generated dataset file: {path}") from error
    if not isinstance(value, list):
        raise RuntimeError(f"Expected a JSON array in {path}.")
    return value


def seed_reference_data(dataset_dir: Path) -> dict[str, int]:
    vendors = _read_json(dataset_dir / "vendors.json")
    purchase_orders = _read_json(dataset_dir / "purchase_orders.json")
    receipts = _read_json(dataset_dir / "receipts.json")
    factory = get_session_factory()
    inserted = {"vendors": 0, "purchase_orders": 0, "receipts": 0}

    with factory() as db:
        for item in vendors:
            vendor = db.get(Vendor, item["vendor_id"])
            if vendor is None:
                vendor = Vendor(id=item["vendor_id"], name=item["vendor_name"])
                db.add(vendor)
                inserted["vendors"] += 1
            vendor.name = item["vendor_name"]
            vendor.tax_id = item.get("tax_id")
            vendor.bank_account_last4 = item.get("bank_account_last4")

        db.flush()
        for item in purchase_orders:
            vendor = db.get(Vendor, item["vendor_id"])
            if vendor is None:
                raise RuntimeError(
                    f"PO {item['po_number']} references missing vendor {item['vendor_id']}."
                )
            order = db.scalar(
                select(PurchaseOrder).where(
                    PurchaseOrder.vendor_id == vendor.id,
                    PurchaseOrder.po_number == item["po_number"],
                )
            )
            if order is None:
                order = PurchaseOrder(
                    vendor_id=vendor.id,
                    po_number=item["po_number"],
                    total_amount=item["total_amount"],
                    currency=item["currency"],
                    lines=item["lines"],
                )
                db.add(order)
                inserted["purchase_orders"] += 1
            order.issue_date = _date(item.get("order_date"))
            order.currency = item["currency"]
            order.total_amount = item["total_amount"]
            order.lines = item["lines"]

        db.flush()
        for item in receipts:
            order = db.scalar(
                select(PurchaseOrder).where(
                    PurchaseOrder.po_number == item["po_number"]
                )
            )
            if order is None:
                raise RuntimeError(
                    f"Receipt {item['receipt_id']} references missing PO {item['po_number']}."
                )
            receipt = db.scalar(
                select(Receipt).where(Receipt.receipt_number == item["receipt_id"])
            )
            if receipt is None:
                receipt = Receipt(
                    purchase_order_id=order.id,
                    receipt_number=item["receipt_id"],
                    lines=item["lines"],
                )
                db.add(receipt)
                inserted["receipts"] += 1
            receipt.purchase_order_id = order.id
            receipt.received_date = _date(item.get("received_date"))
            receipt.lines = item["lines"]
        db.commit()
    return inserted


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed vendors, POs, and receipts.")
    parser.add_argument("--dataset-dir", type=Path, default=Path("generated_data"))
    args = parser.parse_args()
    counts = seed_reference_data(args.dataset_dir)
    print("Reference data seeded:", json.dumps(counts, sort_keys=True))


if __name__ == "__main__":
    main()
