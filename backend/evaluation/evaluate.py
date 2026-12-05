"""Step 9: evaluation. Runs the labelled invoices through the engine and a naive baseline.

Usage (from the repo root):
    python -m backend.evaluation.evaluate --data-dir data --out data/engine_metrics.json

Reads from the data directory (contract section 5), plus one extra file:
    vendors.json, purchase_orders.json, receipts.json, labels.json
    invoices.json   <- a JSON array of Invoice objects (contract shape), one per label.
                       Use the generator's ground-truth invoices so the engine is
                       measured on its own, separate from LLM extraction.
Writes the `detection`, `false_alarm_rate`, `baseline` and `totals` parts of the metrics
shape from GET /api/metrics. `extraction` and `timing` stay null (measured elsewhere).
"""
import argparse
import json
import re
import sys
from pathlib import Path

from backend.engine import config
from backend.engine.audit import Store
from backend.engine.pipeline import process
from backend.engine.validation import find_unreadable_fields
from backend.engine.utils import money, to_number


# ---------------------------------------------------------------------------
# Baseline: exact-match rules only (no tolerances, no cleaning, no fuzzy, no z-score)
# ---------------------------------------------------------------------------
def baseline_codes(invoice, po, receipt, vendor, history):
    codes = set()
    if find_unreadable_fields(invoice):
        return {config.UNREADABLE}
    subtotal, tax, total = to_number(invoice.get("subtotal")), to_number(invoice.get("tax_amount")), to_number(invoice["total"])
    if subtotal is not None and tax is not None and money(subtotal + tax) != money(total):
        codes.add(config.TOTAL_MISMATCH)
    for line in invoice["lines"]:
        if money(to_number(line["qty"]) * to_number(line["unit_price"])) != money(to_number(line["line_total"])):
            codes.add(config.TOTAL_MISMATCH)
    po_lines = {l.get("sku"): l for l in (po or {}).get("lines", [])}
    rc_lines = {l.get("sku"): l for l in (receipt or {}).get("lines", [])}
    for line in invoice["lines"]:
        po_line, rc_line = po_lines.get(line.get("sku")), rc_lines.get(line.get("sku"))
        if po_line is None or rc_line is None or to_number(line["qty"]) != to_number(rc_line.get("qty_received")) \
                or to_number(line["qty"]) != to_number(po_line.get("qty")):
            codes.add(config.QTY_MISMATCH)
        if po_line is not None and to_number(line["unit_price"]) != to_number(po_line.get("unit_price")):
            codes.add(config.PRICE_MISMATCH)
    for past in history:
        if past.get("vendor_id") == invoice.get("vendor_id") and invoice.get("vendor_id") is not None \
                and past.get("invoice_number") == invoice.get("invoice_number"):
            codes.add(config.DUPLICATE)
    if invoice.get("vendor_id") is None:
        codes.add(config.UNKNOWN_VENDOR)
    elif vendor and invoice.get("bank_account_last4") and vendor.get("bank_account_last4") \
            and invoice["bank_account_last4"] != vendor["bank_account_last4"]:
        codes.add(config.BANK_CHANGED)
    return codes


# ---------------------------------------------------------------------------
# Running both systems
# ---------------------------------------------------------------------------
def _id_number(invoice_id):
    digits = re.findall(r"\d+", str(invoice_id))
    return int(digits[-1]) if digits else 0


def run(invoices, vendors, purchase_orders, receipts):
    """Return (engine_predictions, baseline_predictions): {invoice_id: {"status", "codes"}}."""
    vendors_by_id = {v["vendor_id"]: v for v in vendors}
    po_by_number = {p["po_number"]: p for p in purchase_orders}
    receipt_by_po = {r["po_number"]: r for r in receipts}

    ordered = sorted(invoices, key=lambda i: (i.get("received_at") or "", _id_number(i["invoice_id"])))
    store, history = Store(), []
    engine, baseline = {}, {}
    for invoice in ordered:
        po = po_by_number.get(invoice.get("po_number"))
        receipt = receipt_by_po.get(invoice.get("po_number"))
        vendor = vendors_by_id.get(invoice.get("vendor_id"))

        result = process(invoice, po, receipt, vendor, history, store)
        decision = result["decision"]
        engine[invoice["invoice_id"]] = {"status": decision["status"],
                                         "codes": {r["code"] for r in decision["reasons"]}}

        codes = baseline_codes(invoice, po, receipt, vendor, history)
        baseline[invoice["invoice_id"]] = {
            "status": config.STATUS_FLAGGED if codes else config.STATUS_AUTO_APPROVED, "codes": codes}
        history.append(invoice)
    return engine, baseline


# ---------------------------------------------------------------------------
# Metrics
# ---------------------------------------------------------------------------
def _ratio(numerator, denominator):
    return None if denominator == 0 else round(numerator / denominator, 4)


def score(labels, predictions):
    """Per-code precision and recall, plus the false-alarm rate on clean invoices."""
    stats = {}
    for invoice_id, label in labels.items():
        if invoice_id not in predictions:
            continue
        expected = set(label.get("expected_reason_codes") or [])
        got = predictions[invoice_id]["codes"]
        for code in expected | got:
            s = stats.setdefault(code, {"tp": 0, "fp": 0, "fn": 0})
            if code in expected and code in got:
                s["tp"] += 1
            elif code in got:
                s["fp"] += 1
            else:
                s["fn"] += 1
    detection = [{"code": c, "precision": _ratio(s["tp"], s["tp"] + s["fp"]),
                  "recall": _ratio(s["tp"], s["tp"] + s["fn"])} for c, s in sorted(stats.items())]

    clean = [i for i, l in labels.items() if l.get("group") == "clean" and i in predictions]
    flagged_clean = [i for i in clean if predictions[i]["status"] == config.STATUS_FLAGGED]
    return {"detection": detection, "false_alarm_rate": _ratio(len(flagged_clean), len(clean))}


def build_metrics(labels, engine, baseline):
    """Output in the metrics shape of the data contract (GET /api/metrics)."""
    flagged = sum(1 for p in engine.values() if p["status"] == config.STATUS_FLAGGED)
    mine, naive = score(labels, engine), score(labels, baseline)
    return {
        "totals": {"invoices": len(engine), "auto_approved": len(engine) - flagged,
                   "flagged": flagged, "approved": 0, "rejected": 0},
        "extraction": {"field_accuracy": None},
        "detection": mine["detection"],
        "false_alarm_rate": mine["false_alarm_rate"],
        "baseline": {"description": "Exact-match rules only",
                     "detection": naive["detection"], "false_alarm_rate": naive["false_alarm_rate"]},
        "timing": {"system_seconds_per_invoice": None, "manual_minutes_per_invoice": None},
    }


def _print_summary(metrics):
    def fmt(x):
        return "  n/a" if x is None else f"{x:5.2f}"
    base = {d["code"]: d for d in metrics["baseline"]["detection"]}
    print(f"{'code':<16}{'precision':>10}{'recall':>8}   baseline P / R")
    for d in metrics["detection"]:
        b = base.get(d["code"], {"precision": None, "recall": None})
        print(f"{d['code']:<16}{fmt(d['precision']):>10}{fmt(d['recall']):>8}   {fmt(b['precision'])} / {fmt(b['recall'])}")
    print(f"\nfalse-alarm rate: engine {metrics['false_alarm_rate']}  baseline {metrics['baseline']['false_alarm_rate']}")


def _load(directory, name):
    path = Path(directory) / name
    if not path.exists():
        sys.exit(f"Missing {path}. See the docstring at the top of evaluate.py.")
    return json.loads(path.read_text())


def main():
    parser = argparse.ArgumentParser(description="Evaluate the AP decision engine")
    parser.add_argument("--data-dir", default="data")
    parser.add_argument("--out", default="data/engine_metrics.json")
    args = parser.parse_args()

    labels = {l["invoice_id"]: l for l in _load(args.data_dir, "labels.json")}
    invoices = [i for i in _load(args.data_dir, "invoices.json") if i["invoice_id"] in labels]
    engine, baseline = run(invoices, _load(args.data_dir, "vendors.json"),
                           _load(args.data_dir, "purchase_orders.json"), _load(args.data_dir, "receipts.json"))
    metrics = build_metrics(labels, engine, baseline)
    Path(args.out).write_text(json.dumps(metrics, indent=2))
    _print_summary(metrics)
    print(f"\nWrote {args.out} ({len(engine)} invoices)")


if __name__ == "__main__":
    main()
