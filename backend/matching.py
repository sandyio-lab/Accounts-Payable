import re
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from difflib import SequenceMatcher
from statistics import mean, pstdev
from typing import Any

AMOUNT_TOLERANCE = Decimal("1.00")
QUANTITY_TOLERANCE = Decimal("0.001")
DUPLICATE_AMOUNT_TOLERANCE = Decimal("1.00")
DUPLICATE_DATE_WINDOW_DAYS = 7
DUPLICATE_NUMBER_SIMILARITY = 0.85
AUTO_APPROVE_MAX_RISK_SCORE = 10

REASON_WEIGHTS = {
    "MISSING_REQUIRED_FIELD": 25,
    "NO_INVOICE_LINES": 35,
    "LINE_TOTAL_MISMATCH": 40,
    "INVOICE_TOTAL_MISMATCH": 60,
    "UNKNOWN_VENDOR": 75,
    "PO_NOT_FOUND": 55,
    "RECEIPT_NOT_FOUND": 45,
    "PO_VENDOR_MISMATCH": 60,
    "RECEIPT_PO_MISMATCH": 55,
    "LINE_NOT_IN_PO": 45,
    "QTY_MISMATCH": 50,
    "PRICE_MISMATCH": 35,
    "DUPLICATE_INVOICE": 90,
    "BANK_ACCOUNT_CHANGED": 80,
    "AMOUNT_OUTLIER": 35,
}


@dataclass(frozen=True)
class InvoiceAnalysis:
    status: str
    risk_score: int
    reasons: list[dict[str, Any]]
    audit: list[dict[str, str]]


def _decimal(value: Any) -> Decimal | None:
    if value is None:
        return None
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None


def _normalized_invoice_number(value: str | None) -> str:
    return re.sub(r"[^a-z0-9]", "", (value or "").casefold())


def _as_date(value: Any) -> date | None:
    if isinstance(value, date):
        return value
    if not value:
        return None
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def _reason(
    code: str,
    detail: str,
    evidence: dict[str, Any] | None = None,
) -> dict[str, Any]:
    severity = "high" if REASON_WEIGHTS[code] >= 50 else "medium"
    return {
        "code": code,
        "severity": severity,
        "detail": detail,
        "evidence": evidence or {},
    }


def _number_looks_similar(left: str | None, right: str | None) -> float:
    left_normalized = _normalized_invoice_number(left)
    right_normalized = _normalized_invoice_number(right)
    if not left_normalized or not right_normalized:
        return 0.0
    return SequenceMatcher(None, left_normalized, right_normalized).ratio()


def _find_duplicate(
    invoice: dict[str, Any],
    vendor_id: str | None,
    prior_invoices: list[dict[str, Any]],
) -> dict[str, Any] | None:
    current_amount = _decimal(invoice.get("total"))
    current_date = _as_date(invoice.get("invoice_date"))
    if current_amount is None or current_date is None:
        return None

    for candidate in prior_invoices:
        if not vendor_id or candidate.get("vendor_id") != vendor_id:
            continue
        if candidate.get("invoice_id") == invoice.get("invoice_id"):
            continue
        candidate_amount = _decimal(candidate.get("total"))
        candidate_date = _as_date(candidate.get("invoice_date"))
        if candidate_amount is None or candidate_date is None:
            continue
        similarity = _number_looks_similar(
            invoice.get("invoice_number"), candidate.get("invoice_number")
        )
        amount_difference = abs(current_amount - candidate_amount)
        date_difference = abs((current_date - candidate_date).days)
        if (
            similarity >= DUPLICATE_NUMBER_SIMILARITY
            and amount_difference <= DUPLICATE_AMOUNT_TOLERANCE
            and date_difference <= DUPLICATE_DATE_WINDOW_DAYS
        ):
            return {
                "invoice_id": candidate.get("invoice_id"),
                "invoice_number": candidate.get("invoice_number"),
                "number_similarity": round(similarity, 3),
                "amount_difference": str(amount_difference),
                "date_difference_days": date_difference,
            }
    return None


def _amount_is_outlier(
    amount: Decimal | None,
    history: list[Decimal],
) -> tuple[bool, dict[str, Any]]:
    if amount is None or len(history) < 3:
        return False, {}
    average = mean(history)
    deviation = pstdev(history)
    threshold = max(abs(average) * Decimal("0.5"), deviation * 3, Decimal("1.00"))
    difference = abs(amount - average)
    return difference > threshold, {
        "amount": str(amount),
        "vendor_mean": str(average.quantize(Decimal("0.01"))),
        "vendor_stddev": str(deviation.quantize(Decimal("0.01"))),
        "threshold": str(threshold.quantize(Decimal("0.01"))),
    }


def analyze_invoice(
    invoice: dict[str, Any],
    purchase_order: dict[str, Any] | None,
    receipt: dict[str, Any] | None,
    vendor: dict[str, Any] | None,
    prior_invoices: list[dict[str, Any]] | None = None,
    vendor_amount_history: list[Decimal] | None = None,
) -> InvoiceAnalysis:
    reasons: list[dict[str, Any]] = []
    prior_invoices = prior_invoices or []
    vendor_amount_history = vendor_amount_history or []
    lines = invoice.get("lines") or []

    for field in ("vendor_name", "invoice_number", "invoice_date", "total"):
        if invoice.get(field) in (None, ""):
            reasons.append(
                _reason(
                    "MISSING_REQUIRED_FIELD",
                    f"Required invoice field is missing: {field}.",
                    {"field": field},
                )
            )
    if not lines:
        reasons.append(
            _reason("NO_INVOICE_LINES", "Invoice has no readable line items.")
        )

    line_sum = Decimal("0")
    for line in lines:
        line_total = _decimal(line.get("line_total"))
        quantity = _decimal(line.get("qty"))
        unit_price = _decimal(line.get("unit_price"))
        if line_total is not None:
            line_sum += line_total
        if (
            quantity is not None
            and unit_price is not None
            and line_total is not None
            and abs(quantity * unit_price - line_total) > AMOUNT_TOLERANCE
        ):
            reasons.append(
                _reason(
                    "LINE_TOTAL_MISMATCH",
                    f"{line.get('sku', 'Unknown SKU')}: quantity × unit price does not match line total within Rs 1.00.",
                    {
                        "sku": line.get("sku"),
                        "quantity": str(quantity),
                        "unit_price": str(unit_price),
                        "line_total": str(line_total),
                    },
                )
            )

    subtotal = _decimal(invoice.get("subtotal"))
    tax = _decimal(invoice.get("tax_amount"))
    total = _decimal(invoice.get("total"))
    if subtotal is not None and abs(line_sum - subtotal) > AMOUNT_TOLERANCE:
        reasons.append(
            _reason(
                "INVOICE_TOTAL_MISMATCH",
                "Invoice subtotal does not match the sum of its lines within Rs 1.00.",
                {"line_sum": str(line_sum), "subtotal": str(subtotal)},
            )
        )
    if subtotal is not None and tax is not None and total is not None:
        expected_total = subtotal + tax
        if abs(expected_total - total) > AMOUNT_TOLERANCE:
            reasons.append(
                _reason(
                    "INVOICE_TOTAL_MISMATCH",
                    "Subtotal plus tax does not match invoice total within Rs 1.00.",
                    {
                        "subtotal": str(subtotal),
                        "tax_amount": str(tax),
                        "expected_total": str(expected_total),
                        "invoice_total": str(total),
                    },
                )
            )

    vendor_id = vendor.get("vendor_id") if vendor else None
    if vendor is None:
        reasons.append(
            _reason(
                "UNKNOWN_VENDOR",
                f"Vendor is not in the vendor master: {invoice.get('vendor_name') or 'not provided'}.",
                {"vendor_name": invoice.get("vendor_name")},
            )
        )

    if purchase_order is None:
        reasons.append(
            _reason(
                "PO_NOT_FOUND",
                f"Purchase order was not found: {invoice.get('po_number') or 'not provided'}.",
                {"po_number": invoice.get("po_number")},
            )
        )
    else:
        if vendor_id and purchase_order.get("vendor_id") != vendor_id:
            reasons.append(
                _reason(
                    "PO_VENDOR_MISMATCH",
                    "Purchase order belongs to a different vendor.",
                    {
                        "invoice_vendor_id": vendor_id,
                        "po_vendor_id": purchase_order.get("vendor_id"),
                    },
                )
            )
        if receipt is None:
            reasons.append(
                _reason(
                    "RECEIPT_NOT_FOUND",
                    f"No delivery receipt is linked to PO {purchase_order.get('po_number')}.",
                    {"po_number": purchase_order.get("po_number")},
                )
            )
        elif receipt.get("po_number") != purchase_order.get("po_number"):
            reasons.append(
                _reason(
                    "RECEIPT_PO_MISMATCH",
                    "Delivery receipt references a different purchase order.",
                    {
                        "po_number": purchase_order.get("po_number"),
                        "receipt_po_number": receipt.get("po_number"),
                    },
                )
            )

        po_lines = {
            str(line.get("sku", "")).casefold(): line
            for line in purchase_order.get("lines", [])
        }
        received_lines = {
            str(line.get("sku", "")).casefold(): line
            for line in (receipt or {}).get("lines", [])
        }
        for line in lines:
            sku = str(line.get("sku", ""))
            key = sku.casefold()
            po_line = po_lines.get(key)
            if po_line is None:
                reasons.append(
                    _reason(
                        "LINE_NOT_IN_PO",
                        f"{sku or 'Unknown SKU'}: invoice line is not present on the purchase order.",
                        {"sku": sku},
                    )
                )
                continue
            invoice_price = _decimal(line.get("unit_price"))
            po_price = _decimal(po_line.get("unit_price"))
            if (
                invoice_price is not None
                and po_price is not None
                and abs(invoice_price - po_price) > AMOUNT_TOLERANCE
            ):
                reasons.append(
                    _reason(
                        "PRICE_MISMATCH",
                        f"{sku}: invoice unit price differs from PO by more than Rs 1.00.",
                        {
                            "sku": sku,
                            "invoice_unit_price": str(invoice_price),
                            "po_unit_price": str(po_price),
                        },
                    )
                )
            invoice_qty = _decimal(line.get("qty"))
            po_qty = _decimal(po_line.get("qty"))
            receipt_line = received_lines.get(key)
            received_qty = _decimal(
                receipt_line.get("qty_received") if receipt_line else None
            )
            if invoice_qty is not None and po_qty is not None:
                if invoice_qty - po_qty > QUANTITY_TOLERANCE:
                    reasons.append(
                        _reason(
                            "QTY_MISMATCH",
                            f"{sku}: invoiced quantity exceeds the ordered quantity.",
                            {
                                "sku": sku,
                                "invoiced_qty": str(invoice_qty),
                                "ordered_qty": str(po_qty),
                                "received_qty": str(received_qty)
                                if received_qty is not None
                                else None,
                            },
                        )
                    )
                elif received_qty is not None and invoice_qty - received_qty > QUANTITY_TOLERANCE:
                    reasons.append(
                        _reason(
                            "QTY_MISMATCH",
                            f"{sku}: invoiced quantity exceeds the received quantity.",
                            {
                                "sku": sku,
                                "invoiced_qty": str(invoice_qty),
                                "ordered_qty": str(po_qty),
                                "received_qty": str(received_qty),
                            },
                        )
                    )

    duplicate = _find_duplicate(invoice, vendor_id, prior_invoices)
    if duplicate:
        reasons.append(
            _reason(
                "DUPLICATE_INVOICE",
                "A similar invoice from this vendor has a close amount and date.",
                duplicate,
            )
        )

    invoice_bank = invoice.get("bank_account_last4")
    vendor_bank = vendor.get("bank_account_last4") if vendor else None
    if invoice_bank and vendor_bank and invoice_bank != vendor_bank:
        reasons.append(
            _reason(
                "BANK_ACCOUNT_CHANGED",
                "Invoice bank account ending differs from the vendor master.",
                {
                    "invoice_bank_account_last4": invoice_bank,
                    "vendor_bank_account_last4": vendor_bank,
                },
            )
        )

    is_outlier, outlier_evidence = _amount_is_outlier(total, vendor_amount_history)
    if is_outlier:
        reasons.append(
            _reason(
                "AMOUNT_OUTLIER",
                "Invoice amount is unusually far from this vendor's historical mean.",
                outlier_evidence,
            )
        )

    codes_seen: set[str] = set()
    unique_reasons = []
    for reason in reasons:
        if reason["code"] not in codes_seen:
            unique_reasons.append(reason)
            codes_seen.add(reason["code"])
    reasons = unique_reasons
    score = min(100, sum(REASON_WEIGHTS[reason["code"]] for reason in reasons))
    status = (
        "approved"
        if score <= AUTO_APPROVE_MAX_RISK_SCORE and not reasons
        else "flagged"
    )
    audit = [
        {
            "step": "validate",
            "outcome": "fail" if any(
                reason["code"] in {
                    "MISSING_REQUIRED_FIELD",
                    "NO_INVOICE_LINES",
                    "LINE_TOTAL_MISMATCH",
                    "INVOICE_TOTAL_MISMATCH",
                }
                for reason in reasons
            ) else "ok",
            "detail": "Invoice field and total checks completed.",
        },
        {
            "step": "match",
            "outcome": "fail" if any(
                reason["code"] in {
                    "PO_NOT_FOUND",
                    "RECEIPT_NOT_FOUND",
                    "PO_VENDOR_MISMATCH",
                    "RECEIPT_PO_MISMATCH",
                    "LINE_NOT_IN_PO",
                    "QTY_MISMATCH",
                    "PRICE_MISMATCH",
                }
                for reason in reasons
            ) else "ok",
            "detail": "Three-way PO, receipt, and invoice checks completed.",
        },
        {
            "step": "risk",
            "outcome": "warning" if any(
                reason["code"] in {
                    "DUPLICATE_INVOICE",
                    "UNKNOWN_VENDOR",
                    "BANK_ACCOUNT_CHANGED",
                    "AMOUNT_OUTLIER",
                }
                for reason in reasons
            ) else "ok",
            "detail": "Duplicate and vendor risk checks completed.",
        },
        {
            "step": "decide",
            "outcome": "ok" if status == "approved" else "warning",
            "detail": (
                "Low-risk invoice auto-approved."
                if status == "approved"
                else "Flagged for human review."
            ),
        },
    ]
    return InvoiceAnalysis(status, score, reasons, audit)
