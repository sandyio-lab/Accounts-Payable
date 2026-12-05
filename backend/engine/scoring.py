"""Step 6: risk score and decision."""
from . import config


def risk_score(reasons):
    """1 - (1-w1)(1-w2)... Each reason CODE counts once, even if it fires on several lines."""
    product = 1.0
    for code in {r["code"] for r in reasons}:
        product *= 1.0 - config.REASON_WEIGHTS[code]
    return round(1.0 - product, config.RISK_SCORE_DECIMALS)


def decide(invoice_id, reasons, decided_at):
    score = risk_score(reasons)
    blocked = any(r["severity"] == config.BLOCKING_SEVERITY for r in reasons)
    auto = score < config.AUTO_APPROVE_BELOW and not blocked
    return {
        "invoice_id": invoice_id,
        "status": config.STATUS_AUTO_APPROVED if auto else config.STATUS_FLAGGED,
        "risk_score": score,
        "reasons": reasons,
        "needs_human": not auto,
        "decided_by": config.DECIDED_BY_SYSTEM,
        "decided_at": decided_at,
        "reviewer": None,
        "comment": None,
    }
