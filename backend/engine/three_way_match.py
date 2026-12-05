"""Step 3: three-way match. Invoice vs purchase order vs receipt."""
from . import config
from .reasons import make_reason
from .utils import clean_text, fmt_money, fmt_qty, to_number


def _key(value):
    return str(value).strip().upper()


def _find_po_line(line, po_lines):
    sku = line.get("sku")
    if not (sku is None or str(sku).strip() == ""):
        for po_line in po_lines:
            if po_line.get("sku") is not None and _key(po_line["sku"]) == _key(sku):
                return po_line
        return None
    if config.MATCH_BY_DESCRIPTION_IF_NO_SKU:
        for po_line in po_lines:
            if clean_text(po_line.get("description")) == clean_text(line.get("description")) != "":
                return po_line
    return None


def _find_receipt_line(po_sku, receipt_lines):
    for r_line in receipt_lines:
        if r_line.get("sku") is not None and po_sku is not None and _key(r_line["sku"]) == _key(po_sku):
            return r_line
    return None


def match(invoice, purchase_order, receipt):
    """Return a list of Reason objects (empty when everything matches)."""
    po_number = invoice.get("po_number")

    if config.ENABLE_OPTIONAL_CHECKS:
        if purchase_order is None:
            return [make_reason(config.PO_NOT_FOUND,
                                f"No purchase order found for {po_number or 'this invoice'}",
                                {"po_number": po_number})]
        if receipt is None:
            return [make_reason(config.NO_RECEIPT,
                                f"No delivery receipt for {purchase_order.get('po_number') or po_number}",
                                {"po_number": purchase_order.get("po_number") or po_number})]

    # With the optional checks off, a missing PO or receipt simply has no lines,
    # so every invoice line shows up as "not on purchase order / receipt".
    po_lines = (purchase_order or {}).get("lines") or []
    receipt_lines = (receipt or {}).get("lines") or []

    reasons = []
    for position, line in enumerate(invoice["lines"], start=1):
        label = line.get("sku") or line.get("description") or f"line {line.get('line_no', position)}"
        invoiced_qty = to_number(line["qty"])
        po_line = _find_po_line(line, po_lines)

        if po_line is None:                                           # R3.5
            reasons.append(make_reason(
                config.QTY_MISMATCH, f"{label}: not on purchase order",
                {"sku": line.get("sku"), "invoiced_qty": invoiced_qty,
                 "ordered_qty": None, "received_qty": None}))
            continue

        sku = po_line.get("sku")
        ordered = to_number(po_line.get("qty"))
        r_line = _find_receipt_line(sku, receipt_lines)
        received = to_number(r_line.get("qty_received")) if r_line else None

        if received is None:                                          # R3.5
            reasons.append(make_reason(
                config.QTY_MISMATCH, f"{label}: not on receipt",
                {"sku": sku, "invoiced_qty": invoiced_qty,
                 "ordered_qty": ordered, "received_qty": None}))
        else:                                                         # R3.4
            problems = []
            if invoiced_qty > received + config.QTY_TOLERANCE_UNITS:
                problems.append(f"invoiced {fmt_qty(invoiced_qty)}, received {fmt_qty(received)}")
            if ordered is not None and invoiced_qty > ordered + config.QTY_TOLERANCE_UNITS:
                problems.append(f"invoiced {fmt_qty(invoiced_qty)}, ordered {fmt_qty(ordered)}")
            if problems:
                reasons.append(make_reason(
                    config.QTY_MISMATCH, f"{label}: " + "; ".join(problems),
                    {"sku": sku, "invoiced_qty": invoiced_qty,
                     "ordered_qty": ordered, "received_qty": received}))

        # R3.6: price against the purchase order
        invoiced_price, po_price = to_number(line["unit_price"]), to_number(po_line.get("unit_price"))
        if invoiced_price is not None and po_price is not None:
            if po_price == 0:
                off = invoiced_price != 0
            else:
                off = abs(invoiced_price - po_price) / abs(po_price) * 100 > config.PRICE_TOLERANCE_PERCENT + 1e-9
            if off:
                reasons.append(make_reason(
                    config.PRICE_MISMATCH,
                    f"{label}: invoiced {fmt_money(invoiced_price)}, PO price {fmt_money(po_price)}",
                    {"sku": sku, "invoiced_unit_price": invoiced_price, "po_unit_price": po_price}))
    return reasons
