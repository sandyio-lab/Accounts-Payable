import argparse
import json
import re
from collections import defaultdict
from decimal import Decimal
from pathlib import Path
from typing import Any

from matching import AMOUNT_TOLERANCE, analyze_invoice


def _normalized_number(value: str | None) -> str:
    return re.sub(r"[^a-z0-9]", "", (value or "").casefold())


def _measure(labels: list[dict[str, Any]], predictions: dict[str, bool]) -> dict[str, Any]:
    true_positive = false_positive = true_negative = false_negative = 0
    for label in labels:
        expected = bool(label["needs_human"])
        predicted = predictions[label["invoice_id"]]
        if expected and predicted:
            true_positive += 1
        elif not expected and predicted:
            false_positive += 1
        elif not expected and not predicted:
            true_negative += 1
        else:
            false_negative += 1
    precision = (
        true_positive / (true_positive + false_positive)
        if true_positive + false_positive
        else 0.0
    )
    recall = (
        true_positive / (true_positive + false_negative)
        if true_positive + false_negative
        else 0.0
    )
    clean_count = true_negative + false_positive
    return {
        "true_positive": true_positive,
        "false_positive": false_positive,
        "true_negative": true_negative,
        "false_negative": false_negative,
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "false_alarm_count": false_positive,
        "false_alarm_rate": round(false_positive / clean_count, 4) if clean_count else 0.0,
    }


def evaluate_dataset(dataset_dir: Path) -> dict[str, Any]:
    try:
        cases = json.loads((dataset_dir / "invoice_cases.json").read_text(encoding="utf-8"))
        labels_doc = json.loads((dataset_dir / "labels.json").read_text(encoding="utf-8"))
        vendors_list = json.loads((dataset_dir / "vendors.json").read_text(encoding="utf-8"))
        purchase_orders_list = json.loads(
            (dataset_dir / "purchase_orders.json").read_text(encoding="utf-8")
        )
        receipts_list = json.loads((dataset_dir / "receipts.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise RuntimeError(f"Generated dataset is incomplete in {dataset_dir}.") from error

    labels = labels_doc["invoices"]
    vendors = {item["vendor_id"]: item for item in vendors_list}
    purchase_orders = {item["po_number"]: item for item in purchase_orders_list}
    receipts = {item["po_number"]: item for item in receipts_list}
    labels_by_id = {item["invoice_id"]: item for item in labels}
    predictions: dict[str, bool] = {}
    baseline_predictions: dict[str, bool] = {}
    prior_by_vendor: dict[str, list[dict[str, Any]]] = defaultdict(list)
    amounts_by_vendor: dict[str, list[Decimal]] = defaultdict(list)
    issue_counts: dict[str, int] = defaultdict(int)

    for case in cases:
        invoice = case["invoice"]
        vendor_id = invoice.get("vendor_id")
        label = labels_by_id[invoice["invoice_id"]]
        vendor = vendors.get(vendor_id)
        po = case.get("purchase_order")
        receipt = case.get("receipt")
        prior = prior_by_vendor[vendor_id] if vendor_id else []
        history = amounts_by_vendor[vendor_id] if vendor_id else []
        analysis = analyze_invoice(invoice, po, receipt, vendor, prior, history)
        predictions[invoice["invoice_id"]] = analysis.status != "approved"
        for reason in analysis.reasons:
            issue_counts[reason["code"]] += 1

        total = Decimal(str(invoice.get("total", 0)))
        subtotal = Decimal(str(invoice.get("subtotal", 0)))
        tax = Decimal(str(invoice.get("tax_amount", 0)))
        baseline_flag = abs(total - subtotal - tax) > AMOUNT_TOLERANCE
        normalized = _normalized_number(invoice.get("invoice_number"))
        for earlier in prior:
            if (
                normalized
                and normalized == _normalized_number(earlier.get("invoice_number"))
            ):
                baseline_flag = True
                break
        baseline_predictions[invoice["invoice_id"]] = baseline_flag

        prior_by_vendor[vendor_id].append(
            {
                "invoice_id": invoice["invoice_id"],
                "invoice_number": invoice.get("invoice_number"),
                "invoice_date": invoice.get("invoice_date"),
                "total": invoice.get("total"),
                "vendor_id": vendor_id,
            }
        )
        if not label["needs_human"] and invoice.get("total") is not None:
            amounts_by_vendor[vendor_id].append(Decimal(str(invoice["total"])))

    return {
        "seed": labels_doc["seed"],
        "invoice_count": len(labels),
        "category_counts": labels_doc["category_counts"],
        "rules_engine": _measure(labels, predictions),
        "plain_rules_baseline": _measure(labels, baseline_predictions),
        "reason_counts": dict(sorted(issue_counts.items())),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate AP matching and risk rules.")
    parser.add_argument("--dataset-dir", type=Path, default=Path("generated_data"))
    parser.add_argument("--output", type=Path, default=None)
    args = parser.parse_args()
    results = evaluate_dataset(args.dataset_dir)
    rendered = json.dumps(results, indent=2)
    output = args.output or args.dataset_dir / "evaluation_results.json"
    output.write_text(rendered + "\n", encoding="utf-8")
    print(f"Saved results to {output}")
    print(rendered)


if __name__ == "__main__":
    main()
