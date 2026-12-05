"""Step 2: validation. Is the invoice readable, and does its arithmetic add up?"""
from . import config
from .reasons import make_reason
from .utils import fmt_money, fmt_qty, is_blank, money, to_number, within


def find_unreadable_fields(invoice):
    missing = []
    for name in config.REQUIRED_INVOICE_FIELDS:
        if name == "lines":
            if not invoice.get("lines"):
                missing.append("lines")
        elif name == "total":
            if to_number(invoice.get("total")) is None:
                missing.append("total")
        elif is_blank(invoice.get(name)):
            missing.append(name)
    for position, line in enumerate(invoice.get("lines") or [], start=1):
        number = line.get("line_no", position)
        for name in config.REQUIRED_LINE_FIELDS:
            if to_number(line.get(name)) is None:
                missing.append(f"lines[{number}].{name}")
    return missing


def validate(invoice):
    """Return (reasons, warnings). UNREADABLE stops everything else."""
    reasons, warnings = [], []

    missing = find_unreadable_fields(invoice)
    if missing:
        reasons.append(make_reason(
            config.UNREADABLE,
            "Could not read: " + ", ".join(missing),
            {"unreadable_fields": missing},
        ))
        return reasons, warnings

    # R2.2: each line's qty x unit_price against its line_total
    lines_sum = 0.0
    for position, line in enumerate(invoice["lines"], start=1):
        number = line.get("line_no", position)
        qty, price = to_number(line["qty"]), to_number(line["unit_price"])
        computed, stated = money(qty * price), money(to_number(line["line_total"]))
        lines_sum += stated
        if not within(computed, stated, config.LINE_TOTAL_TOLERANCE_RS):
            reasons.append(make_reason(
                config.TOTAL_MISMATCH,
                f"Line {number}: {fmt_qty(qty)} x {fmt_money(price)} = {fmt_money(computed)}, "
                f"but line total is {fmt_money(stated)}",
                {"computed_total": computed, "stated_total": stated},
            ))

    # R2.3: line totals against subtotal
    subtotal = to_number(invoice.get("subtotal"))
    if subtotal is not None:
        computed, stated = money(lines_sum), money(subtotal)
        if not within(computed, stated, config.SUBTOTAL_TOLERANCE_RS):
            reasons.append(make_reason(
                config.TOTAL_MISMATCH,
                f"Line totals add up to {fmt_money(computed)}, but subtotal is {fmt_money(stated)}",
                {"computed_total": computed, "stated_total": stated},
            ))

    # R2.4: subtotal + tax against total
    tax = to_number(invoice.get("tax_amount"))
    if subtotal is not None and tax is not None:
        computed, stated = money(subtotal + tax), money(to_number(invoice["total"]))
        if not within(computed, stated, config.GRAND_TOTAL_TOLERANCE_RS):
            reasons.append(make_reason(
                config.TOTAL_MISMATCH,
                f"Subtotal + tax = {fmt_money(computed)}, but total is {fmt_money(stated)}",
                {"computed_total": computed, "stated_total": stated},
            ))
    else:
        warnings.append("Grand total not checked: subtotal or tax_amount is missing")

    return reasons, warnings
