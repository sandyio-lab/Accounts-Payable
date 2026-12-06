import json
import hashlib
import logging
import os
from typing import Generator, Literal
from uuid import uuid4

from fastapi import (
    BackgroundTasks,
    Depends,
    FastAPI,
    File,
    HTTPException,
    UploadFile,
    status,
)
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from database import get_session_factory
from extraction import extract_invoice
from matching import analyze_invoice
from models import (
    AuditEntry,
    Decision,
    Invoice,
    PurchaseOrder,
    Receipt,
    UploadedFile,
    Vendor,
)

app = FastAPI(
    title="AP Automation API",
    description="Invoice processing and accounts payable controls.",
    version="0.1.0",
)
logger = logging.getLogger(__name__)
MAX_UPLOAD_BYTES = 4 * 1024 * 1024
ALLOWED_MIME_TYPES = {
    "application/pdf": ".pdf",
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
}

origins = [
    origin.strip()
    for origin in os.getenv("CORS_ORIGINS", "*").split(",")
    if origin.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


class ReviewRequest(BaseModel):
    status: Literal["approved", "rejected"]
    actor: str = Field(default="reviewer", max_length=128)
    comment: str | None = Field(default=None, max_length=2000)


class VendorAddRequest(BaseModel):
    actor: str = Field(default="reviewer", max_length=128)


def get_db() -> Generator[Session, None, None]:
    db = get_session_factory()()
    try:
        yield db
    finally:
        db.close()


def _http_error(status_code: int, code: str, message: str) -> HTTPException:
    return HTTPException(
        status_code=status_code,
        detail={"code": code, "message": message},
    )


def _audit(
    db: Session,
    invoice_id: str,
    action: str,
    outcome: str,
    detail: str,
) -> None:
    db.add(
        AuditEntry(
            invoice_id=invoice_id,
            action=action,
            result={"outcome": outcome},
            reason=detail,
        )
    )


def _serialize_invoice(invoice: Invoice) -> dict[str, object]:
    latest = max(invoice.decisions, key=lambda item: item.created_at, default=None)
    return {
        "invoice_id": invoice.id,
        "vendor_id": invoice.vendor_id,
        "vendor_name": invoice.vendor.name if invoice.vendor else None,
        "invoice_number": invoice.invoice_number,
        "invoice_date": invoice.invoice_date,
        "currency": invoice.currency
        or (invoice.extracted_fields or {}).get("currency"),
        "total": invoice.total_amount,
        "status": invoice.status,
        "risk_score": latest.risk_score / 100 if latest and latest.risk_score else 0,
        "created_at": invoice.created_at,
    }


def process_invoice(invoice_id: str, file_bytes: bytes, mime_type: str) -> None:
    db = get_session_factory()()
    try:
        invoice = db.get(Invoice, invoice_id)
        if invoice is None:
            logger.error("Invoice disappeared before processing: %s", invoice_id)
            return

        try:
            extracted = extract_invoice(file_bytes, mime_type)
        except Exception:
            logger.exception("Invoice extraction failed for %s", invoice_id)
            invoice.status = "unreadable"
            db.add(
                Decision(
                    invoice_id=invoice.id,
                    risk_score=100,
                    outcome="unreadable",
                    reasons=[
                        {
                            "code": "EXTRACTION_FAILED",
                            "severity": "high",
                            "detail": "Invoice could not be read; manual review is required.",
                            "evidence": {},
                        }
                    ],
                    actor="system",
                )
            )
            _audit(db, invoice.id, "extract", "fail", "Invoice extraction failed.")
            db.commit()
            return

        if extracted is None:
            invoice.status = "unreadable"
            db.add(
                Decision(
                    invoice_id=invoice.id,
                    risk_score=100,
                    outcome="unreadable",
                    reasons=[
                        {
                            "code": "UNREADABLE",
                            "severity": "high",
                            "detail": "No usable invoice fields were extracted.",
                            "evidence": {},
                        }
                    ],
                    actor="system",
                )
            )
            _audit(db, invoice.id, "extract", "fail", "No usable invoice fields.")
            db.commit()
            return

        extracted_data = extracted.model_dump(mode="json")
        vendor = db.scalar(
            select(Vendor).where(func.lower(Vendor.name) == extracted.vendor_name.lower())
        ) if extracted.vendor_name else None
        invoice.vendor_id = vendor.id if vendor else None
        invoice.invoice_number = extracted.invoice_number
        invoice.invoice_date = extracted.invoice_date
        invoice.currency = (
            extracted.currency
            if extracted.currency
            and len(extracted.currency) == 3
            and extracted.currency.isalpha()
            and extracted.currency.isupper()
            else None
        )
        invoice.total_amount = extracted.total
        invoice.extracted_fields = extracted_data
        po = db.scalar(
            select(PurchaseOrder).where(
                PurchaseOrder.po_number == extracted.po_number
            )
        ) if extracted.po_number else None
        receipt = (
            db.scalar(
                select(Receipt)
                .where(Receipt.purchase_order_id == po.id)
                .order_by(Receipt.received_date.desc())
            )
            if po
            else None
        )
        prior_records = (
            db.scalars(
                select(Invoice).where(
                    Invoice.vendor_id == vendor.id,
                    Invoice.id != invoice.id,
                )
            ).all()
            if vendor
            else []
        )
        prior_invoices = [
            {
                "invoice_id": record.id,
                "vendor_id": record.vendor_id,
                "invoice_number": record.invoice_number,
                "invoice_date": record.invoice_date,
                "total": record.total_amount,
            }
            for record in prior_records
        ]
        amount_history = [
            record.total_amount
            for record in prior_records
            if record.status == "approved" and record.total_amount is not None
        ]
        analysis = analyze_invoice(
            extracted_data,
            {
                "po_number": po.po_number,
                "vendor_id": po.vendor_id,
                "currency": po.currency,
                "lines": po.lines,
            } if po else None,
            {
                "po_number": receipt.purchase_order.po_number,
                "lines": receipt.lines,
            } if receipt else None,
            {
                "vendor_id": vendor.id,
                "vendor_name": vendor.name,
                "bank_account_last4": vendor.bank_account_last4,
            } if vendor else None,
            prior_invoices=prior_invoices,
            vendor_amount_history=amount_history,
        )
        invoice.status = analysis.status
        db.add(
            Decision(
                invoice_id=invoice.id,
                risk_score=analysis.risk_score,
                outcome=analysis.status,
                reasons=analysis.reasons,
                actor="system",
            )
        )
        _audit(db, invoice.id, "extract", "ok", f"Extracted {len(extracted.lines)} invoice lines.")
        for event in analysis.audit:
            _audit(
                db,
                invoice.id,
                event["step"],
                event["outcome"],
                event["detail"],
            )
        db.commit()
    except Exception:
        db.rollback()
        logger.exception("Invoice processing failed for %s", invoice_id)
        try:
            failed_invoice = db.get(Invoice, invoice_id)
            if failed_invoice is not None and failed_invoice.status == "processing":
                failed_invoice.status = "unreadable"
                db.add(
                    Decision(
                        invoice_id=failed_invoice.id,
                        risk_score=100,
                        outcome="unreadable",
                        reasons=[
                            {
                                "code": "PROCESSING_FAILED",
                                "severity": "high",
                                "detail": (
                                    "Invoice processing failed unexpectedly; "
                                    "upload the same file to retry."
                                ),
                                "evidence": {},
                            }
                        ],
                        actor="system",
                    )
                )
                _audit(
                    db,
                    failed_invoice.id,
                    "process",
                    "fail",
                    "Unexpected invoice processing failure.",
                )
                db.commit()
        except Exception:
            db.rollback()
            logger.exception(
                "Could not mark failed invoice processing as unreadable for %s.",
                invoice_id,
            )
            raise
    finally:
        db.close()


@app.get("/api/health", tags=["health"])
def health_check() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/api/invoices", status_code=status.HTTP_202_ACCEPTED, tags=["invoices"])
async def upload_invoice(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    mime_type = file.content_type or ""
    suffix = ALLOWED_MIME_TYPES.get(mime_type)
    if suffix is None:
        raise _http_error(
            415, "UNSUPPORTED_FILE_TYPE", "Upload a PDF, JPEG, PNG, or WebP invoice."
        )

    file_bytes = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(file_bytes) > MAX_UPLOAD_BYTES:
        raise _http_error(413, "FILE_TOO_LARGE", "Maximum upload size is 4 MiB.")
    if not file_bytes:
        raise _http_error(400, "EMPTY_FILE", "The uploaded file is empty.")

    file_name = (file.filename or f"invoice{suffix}")[:255]
    file_hash = hashlib.sha256(file_bytes).hexdigest()
    existing = db.scalar(
        select(UploadedFile).where(UploadedFile.file_hash == file_hash)
    )
    if existing is not None:
        if existing.file_data is None:
            existing.file_data = file_bytes
            existing.mime_type = mime_type
            existing.file_name = file_name
        if existing.invoice.status == "unreadable":
            existing.invoice.status = "processing"
            _audit(
                db,
                existing.invoice_id,
                "retry",
                "ok",
                "Retrying extraction for the same uploaded file.",
            )
            db.commit()
            background_tasks.add_task(
                process_invoice, existing.invoice_id, file_bytes, mime_type
            )
            return {
                "invoice_id": existing.invoice_id,
                "status": "processing",
                "duplicate_upload": True,
                "retried": True,
            }
        db.commit()
        return {
            "invoice_id": existing.invoice_id,
            "status": existing.invoice.status,
            "duplicate_upload": True,
        }

    invoice_id = str(uuid4())
    invoice = Invoice(
        id=invoice_id,
        status="processing",
        source_file_url=file_name,
    )
    db.add(invoice)
    db.flush()
    db.add(
        UploadedFile(
            invoice_id=invoice_id,
            file_hash=file_hash,
            file_data=file_bytes,
            mime_type=mime_type,
            file_name=file_name,
        )
    )
    _audit(db, invoice_id, "ingest", "ok", "Invoice file received.")
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        existing = db.scalar(
            select(UploadedFile).where(UploadedFile.file_hash == file_hash)
        )
        if existing is None:
            raise
        return {
            "invoice_id": existing.invoice_id,
            "status": existing.invoice.status,
            "duplicate_upload": True,
        }
    background_tasks.add_task(process_invoice, invoice_id, file_bytes, mime_type)

    return {
        "invoice_id": invoice_id,
        "status": "processing",
        "duplicate_upload": False,
    }


@app.get("/api/invoices", tags=["invoices"])
def list_invoices(
    status: str | None = None,
    search: str | None = None,
    limit: int = 50,
    offset: int = 0,
    db: Session = Depends(get_db),
) -> dict[str, object]:
    if limit < 1 or limit > 100 or offset < 0:
        raise _http_error(400, "INVALID_PAGINATION", "Invalid pagination parameters.")

    query = select(Invoice)
    count_query = select(func.count()).select_from(Invoice)
    if status:
        query = query.where(Invoice.status == status)
        count_query = count_query.where(Invoice.status == status)
    if search:
        pattern = f"%{search.strip()}%"
        search_filter = or_(
            Invoice.invoice_number.ilike(pattern),
            Vendor.name.ilike(pattern),
        )
        query = query.outerjoin(Vendor).where(search_filter)
        count_query = count_query.outerjoin(Vendor).where(search_filter)

    invoices = db.scalars(
        query.order_by(Invoice.created_at.desc()).limit(limit).offset(offset)
    ).all()
    return {
        "items": [_serialize_invoice(invoice) for invoice in invoices],
        "total": db.scalar(count_query) or 0,
        "limit": limit,
        "offset": offset,
    }


@app.get("/api/invoices/{invoice_id}", tags=["invoices"])
def get_invoice(invoice_id: str, db: Session = Depends(get_db)) -> dict[str, object]:
    invoice = db.get(Invoice, invoice_id)
    if invoice is None:
        raise _http_error(404, "NOT_FOUND", "Invoice not found.")

    latest = max(invoice.decisions, key=lambda item: item.created_at, default=None)
    audit = sorted(invoice.audit_entries, key=lambda item: item.created_at)
    extracted_fields = invoice.extracted_fields or {}
    po = db.scalar(
        select(PurchaseOrder).where(
            PurchaseOrder.po_number == extracted_fields.get("po_number")
        )
    ) if extracted_fields.get("po_number") else None
    receipt = (
        db.scalar(
            select(Receipt)
            .where(Receipt.purchase_order_id == po.id)
            .order_by(Receipt.received_date.desc())
        )
        if po
        else None
    )
    return {
        "invoice": {
            **_serialize_invoice(invoice),
            "vendor_name": (
                invoice.vendor.name
                if invoice.vendor
                else extracted_fields.get("vendor_name")
            ),
            "due_date": extracted_fields.get("due_date"),
            "po_number": extracted_fields.get("po_number"),
            "lines": extracted_fields.get("lines", []),
            "subtotal": extracted_fields.get("subtotal"),
            "tax_amount": extracted_fields.get("tax_amount"),
            "bank_account_last4": extracted_fields.get("bank_account_last4"),
            "source_file": invoice.source_file_url,
            "received_at": invoice.created_at,
        },
        "purchase_order": {
            "po_number": po.po_number,
            "vendor_id": po.vendor_id,
            "order_date": po.issue_date,
            "currency": po.currency,
            "lines": po.lines,
        } if po else None,
        "receipt": {
            "receipt_id": receipt.receipt_number,
            "po_number": po.po_number,
            "received_date": receipt.received_date,
            "lines": receipt.lines,
        } if receipt and po else None,
        "decision": {
            "invoice_id": invoice.id,
            "status": invoice.status,
            "risk_score": latest.risk_score / 100 if latest else 0,
            "reasons": latest.reasons if latest else [],
            "needs_human": invoice.status in {"flagged", "unreadable"},
            "decided_by": latest.actor if latest else "system",
            "decided_at": latest.created_at if latest else invoice.created_at,
            "reviewer": latest.actor if latest and latest.actor != "system" else None,
            "comment": latest.comment if latest else None,
        },
        "audit": [
            {
                "entry_id": item.id,
                "invoice_id": item.invoice_id,
                "timestamp": item.created_at,
                "step": item.action,
                "outcome": (item.result or {}).get("outcome", "ok"),
                "detail": item.reason,
            }
            for item in audit
        ],
    }


@app.get("/api/invoices/{invoice_id}/audit", tags=["audit"])
def get_invoice_audit(
    invoice_id: str,
    db: Session = Depends(get_db),
) -> list[dict[str, object]]:
    invoice = db.get(Invoice, invoice_id)
    if invoice is None:
        raise _http_error(404, "NOT_FOUND", "Invoice not found.")
    audit = sorted(invoice.audit_entries, key=lambda item: item.created_at)
    return [
        {
            "entry_id": item.id,
            "invoice_id": item.invoice_id,
            "timestamp": item.created_at,
            "step": item.action,
            "outcome": (item.result or {}).get("outcome", "ok"),
            "detail": item.reason,
        }
        for item in audit
    ]


@app.post("/api/invoices/{invoice_id}/vendor", tags=["vendors"])
def add_invoice_vendor(
    invoice_id: str,
    request: VendorAddRequest,
    db: Session = Depends(get_db),
) -> dict[str, object]:
    invoice = db.get(Invoice, invoice_id)
    if invoice is None:
        raise _http_error(404, "NOT_FOUND", "Invoice not found.")
    if invoice.status != "flagged":
        raise _http_error(
            409,
            "INVALID_STATE",
            "A vendor can only be added from a flagged invoice.",
        )

    extracted_fields = invoice.extracted_fields or {}
    vendor_name = str(extracted_fields.get("vendor_name") or "").strip()
    if not vendor_name:
        raise _http_error(
            409,
            "VENDOR_NAME_MISSING",
            "The invoice has no extracted vendor name to add.",
        )
    if invoice.vendor_id:
        vendor = db.get(Vendor, invoice.vendor_id)
        if vendor is not None:
            return {
                "invoice_id": invoice.id,
                "vendor_id": vendor.id,
                "vendor_name": vendor.name,
                "created": False,
            }

    vendor = db.scalar(
        select(Vendor).where(func.lower(Vendor.name) == vendor_name.lower())
    )
    created = vendor is None
    if vendor is None:
        vendor = Vendor(name=vendor_name)
        db.add(vendor)
        db.flush()

    invoice.vendor_id = vendor.id
    detail = (
        f"Vendor {vendor.name} added to the vendor master by {request.actor}. "
        "The existing invoice decision was not changed."
        if created
        else (
            f"Invoice linked to existing vendor {vendor.name} by {request.actor}. "
            "The existing invoice decision was not changed."
        )
    )
    audit_entry = AuditEntry(
        invoice_id=invoice.id,
        action="vendor_add",
        result={"outcome": "ok"},
        reason=detail,
    )
    db.add(audit_entry)
    db.commit()
    db.refresh(audit_entry)
    return {
        "invoice_id": invoice.id,
        "vendor_id": vendor.id,
        "vendor_name": vendor.name,
        "created": created,
        "audit": {
            "entry_id": audit_entry.id,
            "invoice_id": audit_entry.invoice_id,
            "timestamp": audit_entry.created_at,
            "step": audit_entry.action,
            "outcome": (audit_entry.result or {}).get("outcome", "ok"),
            "detail": audit_entry.reason,
        },
    }


@app.post("/api/invoices/{invoice_id}/decision", tags=["invoices"])
def decide_invoice(
    invoice_id: str,
    request: ReviewRequest,
    db: Session = Depends(get_db),
) -> dict[str, object]:
    invoice = db.get(Invoice, invoice_id)
    if invoice is None:
        raise _http_error(404, "NOT_FOUND", "Invoice not found.")
    if invoice.status != "flagged":
        raise _http_error(
            409,
            "INVALID_STATE",
            "Only flagged invoices can be approved or rejected.",
        )
    invoice.status = request.status
    decision = Decision(
        invoice_id=invoice.id,
        risk_score=0,
        outcome=request.status,
        reasons=[],
        actor=request.actor,
        comment=request.comment,
    )
    db.add(decision)
    _audit(
        db,
        invoice.id,
        request.status,
        "ok",
        request.comment or f"Invoice {request.status} by {request.actor}.",
    )
    db.commit()
    db.refresh(decision)
    return {
        "invoice_id": invoice.id,
        "status": invoice.status,
        "decided_by": decision.actor,
        "decided_at": decision.created_at,
        "comment": decision.comment,
    }


@app.get("/api/metrics", tags=["metrics"])
def get_metrics(db: Session = Depends(get_db)) -> dict[str, object]:
    counts = dict(
        db.execute(
            select(Invoice.status, func.count()).group_by(Invoice.status)
        ).all()
    )
    evaluation = None
    results_file = os.getenv(
        "EVALUATION_RESULTS_PATH", "generated_data/evaluation_results.json"
    )
    try:
        with open(results_file, encoding="utf-8") as file:
            evaluation = json.load(file)
    except FileNotFoundError:
        pass
    except (OSError, ValueError):
        logger.exception("Could not read evaluation results at %s.", results_file)

    return {
        "total_invoices": sum(counts.values()),
        "by_status": counts,
        "evaluation": evaluation,
    }
