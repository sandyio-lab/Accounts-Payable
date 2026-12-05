"""Step 5: vendor, bank account and unusual-amount checks."""
import statistics

from . import config
from .reasons import make_reason
from .utils import eligible_history, fmt_money, is_blank, to_number


def check_vendor(invoice):
    if invoice.get("vendor_id") is None:                              # R5.1
        return make_reason(config.UNKNOWN_VENDOR,
                           f"Vendor not in the vendor list: {invoice.get('vendor_name')}",
                           {"vendor_name": invoice.get("vendor_name")})
    return None


def check_bank(invoice, vendor):
    if vendor is None or is_blank(vendor.get("bank_account_last4")) or is_blank(invoice.get("bank_account_last4")):
        return None                                                   # nothing to compare
    known = str(vendor["bank_account_last4"])[-config.BANK_LAST_DIGITS:]
    seen = str(invoice["bank_account_last4"])[-config.BANK_LAST_DIGITS:]
    if known != seen:                                                 # R5.2
        return make_reason(config.BANK_CHANGED,
                           f"Bank account ends {seen}, vendor's usual account ends {known}",
                           {"known_last4": known, "invoice_last4": seen})
    return None


def check_amount(invoice, history):
    total = to_number(invoice.get("total"))
    past_totals = [t for t in (to_number(p.get("total")) for p in eligible_history(invoice, history))
                   if t is not None]
    if total is None or len(past_totals) < max(config.ZSCORE_MIN_HISTORY, 2):   # R5.4
        return None
    std = statistics.stdev(past_totals)
    if std < config.ZSCORE_MIN_STD_RS:                                # R5.5
        return None
    mean = statistics.mean(past_totals)
    z = (total - mean) / std
    if abs(z) > config.ZSCORE_THRESHOLD:                              # R5.3
        return make_reason(config.UNUSUAL_AMOUNT,
                           f"Total {fmt_money(total)} is {z:.1f} standard deviations from this vendor's "
                           f"usual {fmt_money(mean)}",
                           {"amount": round(total, 2), "vendor_mean": round(mean, 2),
                            "vendor_std": round(std, 2), "z_score": round(z, 2)})
    return None


def run_risk_checks(invoice, vendor, history):
    found = [check_vendor(invoice), check_bank(invoice, vendor), check_amount(invoice, history)]
    return [r for r in found if r is not None]
