from backend.engine import config
from backend.engine.reasons import make_reason
from backend.engine.scoring import decide, risk_score

AT = "2026-11-30T09:15:09Z"


def qty():
    return make_reason(config.QTY_MISMATCH, "x", {"sku": "A", "invoiced_qty": 1, "ordered_qty": 1, "received_qty": 0})


def unusual():
    return make_reason(config.UNUSUAL_AMOUNT, "x", {"amount": 1, "vendor_mean": 1, "vendor_std": 1, "z_score": 4})


def test_no_reasons_scores_zero_and_auto_approves():
    decision = decide("INV-1", [], AT)
    assert decision["risk_score"] == 0 and decision["status"] == "auto_approved"
    assert decision["needs_human"] is False and decision["decided_by"] == "system"


def test_single_reason_matches_the_contract_sample():
    decision = decide("INV-1042", [qty()], AT)
    assert decision["risk_score"] == 0.72 and decision["status"] == "flagged" and decision["needs_human"] is True


def test_two_reasons_combine_and_never_exceed_one():
    assert risk_score([qty(), unusual()]) == 0.83       # 1 - 0.28 * 0.60
    assert risk_score([make_reason(config.UNREADABLE, "x", {"unreadable_fields": ["a"]})] * 20) <= 1


def test_same_code_on_several_lines_counts_once():
    assert risk_score([qty(), qty(), qty()]) == 0.72


def test_high_severity_blocks_auto_approval_even_with_a_low_score():
    config.REASON_WEIGHTS[config.QTY_MISMATCH] = 0.05
    decision = decide("INV-1", [qty()], AT)
    assert decision["risk_score"] < config.AUTO_APPROVE_BELOW and decision["status"] == "flagged"
