"""Step 4: duplicate detection against earlier invoices from the same vendor."""
from difflib import SequenceMatcher

from . import config
from .reasons import make_reason
from .utils import EPS, clean_number, eligible_history, parse_date, to_number


def _clamp(x):
    return max(0.0, min(1.0, x))


def find_duplicate(invoice, history):
    """Return one DUPLICATE Reason (the best match), or None."""
    my_number = clean_number(invoice.get("invoice_number"))
    my_total = to_number(invoice.get("total"))
    my_date = parse_date(invoice.get("invoice_date"))

    best = None  # (similarity, past_invoice, detail)
    for past in eligible_history(invoice, history):
        past_number = clean_number(past.get("invoice_number"))

        if my_number and past_number == my_number:                    # R4.3
            similarity = 1.0
            detail = f"Same invoice number as {past.get('invoice_id')} ({past.get('invoice_number')})"
        else:                                                         # R4.4
            past_total, past_date = to_number(past.get("total")), parse_date(past.get("invoice_date"))
            if None in (my_total, past_total, my_date, past_date):
                continue
            biggest = max(abs(my_total), abs(past_total))
            pct = abs(my_total - past_total) / biggest * 100 if biggest > 0 else 0.0
            days = abs((my_date - past_date).days)
            if pct > config.FUZZY_AMOUNT_TOLERANCE_PERCENT + EPS or days > config.FUZZY_DATE_WINDOW_DAYS:
                continue
            number_score = SequenceMatcher(None, my_number, past_number).ratio()
            amount_score = 1.0 - pct / config.FUZZY_AMOUNT_TOLERANCE_PERCENT if config.FUZZY_AMOUNT_TOLERANCE_PERCENT > 0 else 1.0
            date_score = 1.0 - days / config.FUZZY_DATE_WINDOW_DAYS if config.FUZZY_DATE_WINDOW_DAYS > 0 else 1.0
            similarity = (number_score + _clamp(amount_score) + _clamp(date_score)) / 3
            detail = (f"Looks like {past.get('invoice_id')}: total within {pct:.1f}%, "
                      f"{days} day(s) apart, different number")

        if best is None or similarity > best[0]:
            best = (similarity, past, detail)

    if best is None:
        return None
    similarity, past, detail = best
    return make_reason(config.DUPLICATE, detail,
                       {"matches_invoice_id": past.get("invoice_id"), "similarity": round(similarity, 2)})
