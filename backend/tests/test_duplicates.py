from backend.engine import config
from backend.engine.duplicates import find_duplicate


def test_same_number_after_cleaning(invoice, make_past):
    past = make_past(number="AS2231")                  # AS-2231 vs AS2231
    reason = find_duplicate(invoice, [past])
    assert reason["code"] == config.DUPLICATE
    assert reason["evidence"] == {"matches_invoice_id": "INV-1001", "similarity": 1.0}


def test_different_number_same_total_and_close_date(invoice, make_past):
    past = make_past(number="AS-9999", date="2026-11-18", total=6490.0)
    reason = find_duplicate(invoice, [past])
    assert reason is not None and 0 < reason["evidence"]["similarity"] < 1


def test_different_number_but_far_apart_is_not_a_duplicate(invoice, make_past):
    assert find_duplicate(invoice, [make_past(number="AS-9999", date="2026-10-01", total=6490.0)]) is None
    assert find_duplicate(invoice, [make_past(number="AS-9999", date="2026-11-18", total=7500.0)]) is None


def test_other_vendors_and_itself_are_ignored(invoice, make_past):
    other = make_past(number="AS-2231", vendor_id="V-99", vendor_name="Someone Else")
    itself = make_past(invoice_id="INV-1042", number="AS-2231")
    assert find_duplicate(invoice, [other, itself]) is None


def test_rejected_invoices_are_ignored(invoice, make_past):
    assert find_duplicate(invoice, [make_past(number="AS-2231", status="rejected")]) is None


def test_best_match_wins(invoice, make_past):
    weak = make_past(invoice_id="INV-1001", number="AS-9999", date="2026-11-14", total=6500.0)
    strong = make_past(invoice_id="INV-1002", number="AS2231")
    assert find_duplicate(invoice, [weak, strong])["evidence"]["matches_invoice_id"] == "INV-1002"
