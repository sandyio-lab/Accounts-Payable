"""Small helpers shared by the engine modules. No tunable numbers live here."""
import re
from datetime import datetime

EPS = 1e-9  # guards float edge cases when comparing against a tolerance


def is_blank(value):
    return value is None or (isinstance(value, str) and value.strip() == "")


def to_number(value):
    """Return a float, or None if the value is null or not numeric."""
    if value is None or isinstance(value, bool):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def money(value):
    return round(float(value) + 0.0, 2)


def within(a, b, tolerance):
    return abs(a - b) <= tolerance + EPS


def fmt_qty(value):
    if value is None:
        return "none"
    value = float(value)
    return str(int(value)) if value == int(value) else f"{value:g}"


def fmt_money(value):
    return f"{float(value):.2f}"


def clean_number(value):
    """AS-2231 and as 2231 both become AS2231."""
    return re.sub(r"[^A-Z0-9]", "", str(value or "").upper())


def clean_text(value):
    return " ".join(str(value or "").lower().split())


def parse_date(value):
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except (TypeError, ValueError):
        return None


def same_vendor(a, b):
    """Same vendor_id, or (when both are unknown) the same cleaned vendor_name."""
    id_a, id_b = a.get("vendor_id"), b.get("vendor_id")
    if id_a is not None and id_b is not None:
        return id_a == id_b
    if id_a is None and id_b is None:
        name_a, name_b = clean_text(a.get("vendor_name")), clean_text(b.get("vendor_name"))
        return name_a != "" and name_a == name_b
    return False


def eligible_history(invoice, history):
    """Earlier invoices from the same vendor, never the invoice itself, never rejected ones."""
    own_id = invoice.get("invoice_id")
    out = []
    for past in history or []:
        if own_id is not None and past.get("invoice_id") == own_id:
            continue
        if past.get("status") == "rejected":
            continue
        if same_vendor(invoice, past):
            out.append(past)
    return out
