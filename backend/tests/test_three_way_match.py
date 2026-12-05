from backend.engine import config
from backend.engine.three_way_match import match


def test_sample_case_is_a_qty_mismatch(invoice, po, receipt):
    reasons = match(invoice, po, receipt)
    assert [r["code"] for r in reasons] == [config.QTY_MISMATCH]
    assert reasons[0]["detail"] == "NB-100: invoiced 100, received 90"
    assert reasons[0]["severity"] == "high"
    assert reasons[0]["evidence"] == {"sku": "NB-100", "invoiced_qty": 100.0,
                                      "ordered_qty": 100.0, "received_qty": 90.0}


def test_full_delivery_matches(invoice, po, full_receipt):
    assert match(invoice, po, full_receipt) == []


def test_invoiced_more_than_ordered(invoice, po, full_receipt):
    invoice["lines"][1].update(qty=60, line_total=600.0)
    full_receipt["lines"][1]["qty_received"] = 60
    reasons = match(invoice, po, full_receipt)
    assert reasons[0]["code"] == config.QTY_MISMATCH and "ordered 50" in reasons[0]["detail"]


def test_price_within_and_beyond_tolerance(invoice, po, full_receipt):
    invoice["lines"][0]["unit_price"] = 50.9          # 1.8% above: allowed
    assert match(invoice, po, full_receipt) == []
    invoice["lines"][0]["unit_price"] = 52.0          # 4% above: flagged
    reasons = match(invoice, po, full_receipt)
    assert [r["code"] for r in reasons] == [config.PRICE_MISMATCH]
    assert reasons[0]["evidence"] == {"sku": "NB-100", "invoiced_unit_price": 52.0, "po_unit_price": 50.0}


def test_sku_not_on_purchase_order(invoice, po, full_receipt):
    invoice["lines"][0]["sku"] = "XX-999"
    reasons = match(invoice, po, full_receipt)
    assert reasons[0]["code"] == config.QTY_MISMATCH
    assert reasons[0]["evidence"]["ordered_qty"] is None


def test_line_without_sku_matches_on_description(invoice, po, full_receipt):
    invoice["lines"][0]["sku"] = None
    assert match(invoice, po, full_receipt) == []


def test_missing_purchase_order_and_receipt(invoice, po):
    assert [r["code"] for r in match(invoice, None, None)] == [config.PO_NOT_FOUND]
    assert [r["code"] for r in match(invoice, po, None)] == [config.NO_RECEIPT]


def test_optional_checks_can_be_switched_off(invoice, po):
    config.ENABLE_OPTIONAL_CHECKS = False
    reasons = match(invoice, po, None)                 # nothing received at all
    assert {r["code"] for r in reasons} == {config.QTY_MISMATCH}
