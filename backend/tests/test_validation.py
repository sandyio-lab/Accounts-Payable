from backend.engine import config
from backend.engine.validation import validate


def codes(reasons):
    return [r["code"] for r in reasons]


def test_sample_invoice_is_valid(invoice):
    reasons, warnings = validate(invoice)
    assert reasons == [] and warnings == []


def test_missing_total_is_unreadable(invoice):
    invoice["total"] = None
    reasons, _ = validate(invoice)
    assert codes(reasons) == [config.UNREADABLE]
    assert reasons[0]["evidence"]["unreadable_fields"] == ["total"]


def test_missing_line_field_is_unreadable_and_null_sku_is_fine(invoice):
    invoice["lines"][0]["sku"] = None
    assert validate(invoice)[0] == []
    invoice["lines"][1]["qty"] = None
    reasons, _ = validate(invoice)
    assert reasons[0]["evidence"]["unreadable_fields"] == ["lines[2].qty"]


def test_wrong_line_total(invoice):
    invoice["lines"][0]["line_total"] = 5100.00
    invoice["subtotal"] = 5600.00
    invoice["total"] = 6590.00
    reasons, _ = validate(invoice)
    assert codes(reasons) == [config.TOTAL_MISMATCH]
    assert reasons[0]["evidence"] == {"computed_total": 5000.0, "stated_total": 5100.0}


def test_subtotal_mismatch(invoice):
    invoice["subtotal"] = 5400.00
    invoice["total"] = 6390.00
    reasons, _ = validate(invoice)
    assert codes(reasons) == [config.TOTAL_MISMATCH]


def test_grand_total_mismatch_and_rs1_tolerance(invoice):
    invoice["total"] = 6491.00            # off by Rs 1: allowed
    assert validate(invoice)[0] == []
    invoice["total"] = 6492.00            # off by Rs 2: flagged
    reasons, _ = validate(invoice)
    assert codes(reasons) == [config.TOTAL_MISMATCH]
    assert reasons[0]["evidence"] == {"computed_total": 6490.0, "stated_total": 6492.0}


def test_null_tax_gives_a_warning_not_a_reason(invoice):
    invoice["tax_amount"] = None
    reasons, warnings = validate(invoice)
    assert reasons == [] and len(warnings) == 1
