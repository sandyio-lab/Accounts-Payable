from backend.evaluation.evaluate import build_metrics, run


def test_evaluation_counts_and_baseline(invoice, po, full_receipt, vendor, make_past):
    # Three invoices: one clean, one with a cleaned-number duplicate (AS2231 vs AS-2231), one clean-looking
    # invoice whose price is 1.8% above the PO (the engine tolerates it, the exact-match baseline does not).
    first = {**invoice, "invoice_id": "INV-1", "invoice_number": "AS-2231", "received_at": "2026-11-01T00:00:00Z"}
    second = {**invoice, "invoice_id": "INV-2", "invoice_number": "AS2231", "received_at": "2026-11-02T00:00:00Z"}
    third = {**invoice, "invoice_id": "INV-3", "invoice_number": "AS-5000", "invoice_date": "2026-12-30",
             "received_at": "2026-11-03T00:00:00Z"}
    third["lines"] = [dict(first["lines"][0], unit_price=50.9, line_total=5090.0), dict(first["lines"][1])]
    third.update(subtotal=5590.0, tax_amount=1006.2, total=6596.2)
    labels = {
        "INV-1": {"group": "clean", "expected_reason_codes": []},
        "INV-2": {"group": "duplicate", "expected_reason_codes": ["DUPLICATE"]},
        "INV-3": {"group": "clean", "expected_reason_codes": []},
    }
    engine, baseline = run([third, second, first], [vendor], [po], [full_receipt])   # order is fixed by received_at
    assert engine["INV-1"]["status"] == "auto_approved"
    assert engine["INV-2"]["codes"] == {"DUPLICATE"}
    assert engine["INV-3"]["status"] == "auto_approved"
    assert baseline["INV-2"]["codes"] == set()                 # baseline misses AS2231 vs AS-2231
    assert "PRICE_MISMATCH" in baseline["INV-3"]["codes"]      # baseline false alarm

    metrics = build_metrics(labels, engine, baseline)
    dup = next(d for d in metrics["detection"] if d["code"] == "DUPLICATE")
    assert dup == {"code": "DUPLICATE", "precision": 1.0, "recall": 1.0}
    assert metrics["false_alarm_rate"] == 0.0
    assert metrics["baseline"]["false_alarm_rate"] == 0.5
    base_dup = next(d for d in metrics["baseline"]["detection"] if d["code"] == "DUPLICATE")
    assert base_dup["recall"] == 0.0 and base_dup["precision"] is None
    assert metrics["totals"] == {"invoices": 3, "auto_approved": 2, "flagged": 1, "approved": 0, "rejected": 0}
