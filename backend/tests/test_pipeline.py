from backend.engine import config
from backend.engine.audit import Store
from backend.engine.pipeline import process


def test_sample_case_end_to_end(invoice, po, receipt, vendor, clock):
    result = process(invoice, po, receipt, vendor, [], Store(), clock)
    decision = result["decision"]
    assert decision["status"] == "flagged" and decision["risk_score"] == 0.72
    assert [r["code"] for r in decision["reasons"]] == ["QTY_MISMATCH"]
    assert [(e["entry_id"], e["step"], e["outcome"]) for e in result["audit"]] == [
        ("AUD-000001", "validate", "ok"), ("AUD-000002", "match", "fail"),
        ("AUD-000003", "risk", "ok"), ("AUD-000004", "decide", "warning")]
    assert result["audit"][0]["detail"] == "Totals add up: 5500.00 + 990.00 = 6490.00"
    assert result["audit"][1]["detail"] == "NB-100: invoiced 100, received 90"


def test_clean_invoice_is_auto_approved(invoice, po, full_receipt, vendor, clock):
    result = process(invoice, po, full_receipt, vendor, [], Store(), clock)
    assert result["decision"]["status"] == "auto_approved" and result["decision"]["reasons"] == []


def test_running_twice_creates_nothing_new(invoice, po, receipt, vendor, clock):
    store = Store()
    first = process(invoice, po, receipt, vendor, [], store, clock)
    second = process(invoice, po, receipt, vendor, [], store, clock)
    assert first["already_processed"] is False and second["already_processed"] is True
    assert len(store.audit) == 4 and len(store.decisions) == 1
    assert second["decision"] == first["decision"] and second["audit"] == first["audit"]


def test_unreadable_invoice_stops_after_validation(invoice, po, receipt, vendor, clock):
    invoice["total"] = None
    result = process(invoice, po, receipt, vendor, [], Store(), clock)
    assert [r["code"] for r in result["decision"]["reasons"]] == [config.UNREADABLE]
    assert [e["step"] for e in result["audit"]] == ["validate", "decide"]
    assert result["decision"]["status"] == "flagged"


def test_duplicate_is_caught_using_history(invoice, po, full_receipt, vendor, make_past, clock):
    history = [make_past(number="AS2231")]
    result = process(invoice, po, full_receipt, vendor, history, Store(), clock)
    assert [r["code"] for r in result["decision"]["reasons"]] == [config.DUPLICATE]
    assert result["decision"]["status"] == "flagged"
