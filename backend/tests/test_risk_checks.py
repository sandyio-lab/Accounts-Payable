from backend.engine import config
from backend.engine.risk_checks import check_amount, check_bank, check_vendor, run_risk_checks


def test_unknown_vendor(invoice):
    assert check_vendor(invoice) is None
    invoice["vendor_id"] = None
    reason = check_vendor(invoice)
    assert reason["code"] == config.UNKNOWN_VENDOR and reason["evidence"] == {"vendor_name": "Asha Stationers"}


def test_bank_changed(invoice, vendor):
    assert check_bank(invoice, vendor) is None
    invoice["bank_account_last4"] = "9876"
    reason = check_bank(invoice, vendor)
    assert reason["code"] == config.BANK_CHANGED
    assert reason["evidence"] == {"known_last4": "1234", "invoice_last4": "9876"}


def test_bank_check_skipped_when_invoice_has_no_account(invoice, vendor):
    invoice["bank_account_last4"] = None
    assert check_bank(invoice, vendor) is None


def _history(make_past, totals):
    return [make_past(invoice_id=f"INV-{2000 + i}", number=f"N{i}", total=t) for i, t in enumerate(totals)]


def test_unusual_amount(invoice, make_past):
    history = _history(make_past, [6000, 6200, 5800, 6100, 5900, 6050])
    invoice["total"] = 60000.0
    reason = check_amount(invoice, history)
    assert reason["code"] == config.UNUSUAL_AMOUNT
    assert reason["evidence"]["z_score"] > config.ZSCORE_THRESHOLD


def test_usual_amount_is_fine(invoice, make_past):
    invoice["total"] = 6100.0
    assert check_amount(invoice, _history(make_past, [6000, 6200, 5800, 6100, 5900, 6050])) is None


def test_not_enough_history_skips_the_check(invoice, make_past):
    invoice["total"] = 60000.0
    assert check_amount(invoice, _history(make_past, [6000, 6200, 5800, 6100])) is None


def test_zero_standard_deviation_is_guarded(invoice, make_past):
    invoice["total"] = 60000.0
    assert check_amount(invoice, _history(make_past, [6000] * 6)) is None


def test_run_risk_checks_collects_everything(invoice, vendor):
    invoice["vendor_id"] = None
    invoice["bank_account_last4"] = "0000"
    codes = [r["code"] for r in run_risk_checks(invoice, vendor, [])]
    assert codes == [config.UNKNOWN_VENDOR, config.BANK_CHANGED]
