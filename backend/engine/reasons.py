"""Builds Reason objects exactly as the data contract defines them."""
from . import config

# Evidence keys per code (DATA_CONTRACT.md section 3). Every key must be present.
EVIDENCE_KEYS = {
    config.QTY_MISMATCH: {"sku", "invoiced_qty", "ordered_qty", "received_qty"},
    config.PRICE_MISMATCH: {"sku", "invoiced_unit_price", "po_unit_price"},
    config.TOTAL_MISMATCH: {"computed_total", "stated_total"},
    config.DUPLICATE: {"matches_invoice_id", "similarity"},
    config.UNKNOWN_VENDOR: {"vendor_name"},
    config.BANK_CHANGED: {"known_last4", "invoice_last4"},
    config.UNUSUAL_AMOUNT: {"amount", "vendor_mean", "vendor_std", "z_score"},
    config.UNREADABLE: {"unreadable_fields"},
    config.PO_NOT_FOUND: {"po_number"},
    config.NO_RECEIPT: {"po_number"},
}


def make_reason(code, detail, evidence):
    if set(evidence) != EVIDENCE_KEYS[code]:
        raise ValueError(f"{code} evidence must have keys {sorted(EVIDENCE_KEYS[code])}, got {sorted(evidence)}")
    return {
        "code": code,
        "severity": config.REASON_SEVERITY[code],
        "detail": detail,
        "evidence": evidence,
    }
