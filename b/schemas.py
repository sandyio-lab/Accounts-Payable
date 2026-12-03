from datetime import date, datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class InvoiceLine(StrictModel):
    line_no: int = Field(ge=1)
    sku: str
    description: str
    qty: Decimal = Field(gt=0)
    unit_price: Decimal = Field(ge=0)
    line_total: Decimal = Field(ge=0)


class ExtractedInvoiceLine(StrictModel):
    line_no: int | None = None
    sku: str | None = None
    description: str | None = None
    qty: Decimal | None = None
    unit_price: Decimal | None = None
    line_total: Decimal | None = None

    @field_validator("line_no")
    @classmethod
    def line_number_must_be_positive(cls, value: int | None) -> int | None:
        if value is not None and value < 1:
            raise ValueError("line_no must be positive")
        return value

    @field_validator("qty")
    @classmethod
    def quantity_must_be_positive(cls, value: Decimal | None) -> Decimal | None:
        if value is not None and value <= 0:
            raise ValueError("qty must be positive")
        return value

    @field_validator("unit_price", "line_total")
    @classmethod
    def amounts_must_not_be_negative(
        cls, value: Decimal | None
    ) -> Decimal | None:
        if value is not None and value < 0:
            raise ValueError("amounts must not be negative")
        return value


class ExtractedInvoice(StrictModel):
    vendor_name: str | None = None
    invoice_number: str | None = None
    invoice_date: date | None = None
    due_date: date | None = None
    currency: str | None = None
    po_number: str | None = None
    lines: list[ExtractedInvoiceLine] = Field(default_factory=list)
    subtotal: Decimal | None = None
    tax_amount: Decimal | None = None
    total: Decimal | None = None
    bank_account_last4: str | None = None

    @field_validator("currency")
    @classmethod
    def preserve_visible_currency(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        if not value:
            return None
        if value == "₹":
            return "INR"
        if len(value) > 16:
            raise ValueError("currency value is too long")
        return value

    @field_validator("subtotal", "tax_amount", "total")
    @classmethod
    def totals_must_not_be_negative(
        cls, value: Decimal | None
    ) -> Decimal | None:
        if value is not None and value < 0:
            raise ValueError("totals must not be negative")
        return value

    @field_validator("bank_account_last4")
    @classmethod
    def bank_account_must_be_last_four_digits(
        cls, value: str | None
    ) -> str | None:
        if value is not None and (len(value) != 4 or not value.isdigit()):
            raise ValueError("bank_account_last4 must be four digits")
        return value


def is_readable_invoice(invoice: ExtractedInvoice) -> bool:
    return bool(
        invoice.vendor_name
        or invoice.invoice_number
        or invoice.total is not None
        or invoice.lines
    )


class PurchaseOrderLine(StrictModel):
    line_no: int = Field(ge=1)
    sku: str
    description: str
    qty: Decimal = Field(gt=0)
    unit_price: Decimal = Field(ge=0)


class ReceiptLine(StrictModel):
    sku: str
    qty_received: Decimal = Field(ge=0)


class InvoiceExtraction(StrictModel):
    model: str
    confidence: float = Field(ge=0, le=1)
    warnings: list[str]


class InvoiceRecord(StrictModel):
    invoice_id: str
    vendor_id: str
    vendor_name: str
    invoice_number: str
    invoice_date: date
    due_date: date
    currency: str = Field(min_length=3, max_length=3)
    po_number: str
    lines: list[InvoiceLine]
    subtotal: Decimal = Field(ge=0)
    tax_amount: Decimal = Field(ge=0)
    total: Decimal = Field(ge=0)
    bank_account_last4: str = Field(pattern=r"^\d{4}$")
    source_file: str
    received_at: datetime
    extraction: InvoiceExtraction


class PurchaseOrderRecord(StrictModel):
    po_number: str
    vendor_id: str
    order_date: date
    currency: str = Field(min_length=3, max_length=3)
    lines: list[PurchaseOrderLine]


class ReceiptRecord(StrictModel):
    receipt_id: str
    po_number: str
    received_date: date
    lines: list[ReceiptLine]


class DecisionReason(StrictModel):
    code: str
    severity: str
    detail: str
    evidence: dict[str, Any]


class DecisionRecord(StrictModel):
    invoice_id: str
    status: Literal["processing", "approved", "flagged", "rejected", "unreadable"]
    risk_score: float = Field(ge=0, le=1)
    reasons: list[DecisionReason]
    needs_human: bool
    decided_by: str
    decided_at: datetime
    reviewer: str | None
    comment: str | None


class AuditRecord(StrictModel):
    entry_id: str
    invoice_id: str
    timestamp: datetime
    step: str
    outcome: Literal["ok", "fail", "warning"]
    detail: str


class InvoiceCase(StrictModel):
    invoice: InvoiceRecord
    purchase_order: PurchaseOrderRecord
    receipt: ReceiptRecord
    decision: DecisionRecord
    audit: list[AuditRecord]
