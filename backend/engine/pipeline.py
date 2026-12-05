"""Step 8: the pipeline. process(invoice, ...) runs steps 2 to 6 and logs each."""
from . import audit, config
from .duplicates import find_duplicate
from .risk_checks import run_risk_checks
from .scoring import decide
from .three_way_match import match
from .utils import fmt_money, to_number
from .validation import validate


def process(invoice, purchase_order=None, receipt=None, vendor=None, history=(), store=None, clock=None):
    """Decide one invoice.

    invoice, purchase_order, receipt, vendor: dicts in the shapes of the data contract
        (purchase_order, receipt and vendor may be None).
    history: earlier invoices (contract Invoice dicts); used for duplicate and amount checks.
    store: audit.Store; pass the same store each time to get idempotent behaviour.
    clock: function returning the current datetime (tests pass a fixed one).

    Returns {"invoice_id", "decision", "audit", "already_processed"}.
    Running it again on the same invoice_id returns the saved result and writes nothing new.
    """
    store = store if store is not None else audit.Store()
    clock = clock or audit.utc_now
    invoice_id = invoice["invoice_id"]

    if store.has_decision(invoice_id):
        return {"invoice_id": invoice_id, "decision": store.decisions[invoice_id],
                "audit": store.audit_for(invoice_id), "already_processed": True}

    pending, reasons = [], []

    def log(step, outcome, detail):
        audit.record(pending, invoice_id, step, outcome, detail, clock())

    # Step 2: validation
    v_reasons, warnings = validate(invoice)
    reasons += v_reasons
    unreadable = any(r["code"] == config.UNREADABLE for r in v_reasons)
    if v_reasons:
        log(config.STEP_VALIDATE, config.OUTCOME_FAIL, "; ".join(r["detail"] for r in v_reasons))
    else:
        subtotal, tax = to_number(invoice.get("subtotal")), to_number(invoice.get("tax_amount"))
        if subtotal is not None and tax is not None:
            ok = f"Totals add up: {fmt_money(subtotal)} + {fmt_money(tax)} = {fmt_money(to_number(invoice['total']))}"
        else:
            ok = "Line arithmetic checked"
        log(config.STEP_VALIDATE, config.OUTCOME_WARNING if warnings else config.OUTCOME_OK,
            "; ".join([ok] + warnings) if warnings else ok)

    if not unreadable:
        # Step 3: three-way match
        m_reasons = match(invoice, purchase_order, receipt)
        reasons += m_reasons
        if m_reasons:
            log(config.STEP_MATCH, config.OUTCOME_FAIL, "; ".join(r["detail"] for r in m_reasons))
        else:
            log(config.STEP_MATCH, config.OUTCOME_OK, "Invoice matches purchase order and receipt")

        # Steps 4 and 5: duplicates and risk checks
        r_reasons = []
        duplicate = find_duplicate(invoice, history)
        if duplicate:
            r_reasons.append(duplicate)
        r_reasons += run_risk_checks(invoice, vendor, history)
        reasons += r_reasons
        if r_reasons:
            log(config.STEP_RISK, config.OUTCOME_FAIL, "; ".join(r["detail"] for r in r_reasons))
        else:
            log(config.STEP_RISK, config.OUTCOME_OK, "No duplicate found; vendor and bank details known")

    # Step 6: score and decision
    decision = decide(invoice_id, reasons, audit.format_time(clock()))
    if decision["status"] == config.STATUS_AUTO_APPROVED:
        log(config.STEP_DECIDE, config.OUTCOME_OK, f"Auto-approved, risk score {decision['risk_score']:.2f}")
    else:
        log(config.STEP_DECIDE, config.OUTCOME_WARNING,
            f"Flagged for human review, risk score {decision['risk_score']:.2f}")

    entries = store.commit(invoice_id, decision, pending)
    return {"invoice_id": invoice_id, "decision": decision, "audit": entries, "already_processed": False}
