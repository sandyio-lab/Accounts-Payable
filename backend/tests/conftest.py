"""Hand-made invoices for the tests. They mirror contract/sample_case.json."""
import copy
from datetime import datetime, timezone

import pytest

from backend.engine import config

_INVOICE = {
    "invoice_id": "INV-1042", "vendor_id": "V-07", "vendor_name": "Asha Stationers",
    "invoice_number": "AS-2231", "invoice_date": "2026-11-20", "due_date": "2026-12-20",
    "currency": "INR", "po_number": "PO-2201",
    "lines": [
        {"line_no": 1, "sku": "NB-100", "description": "Notebook", "qty": 100, "unit_price": 50.00, "line_total": 5000.00},
        {"line_no": 2, "sku": "PN-050", "description": "Ball pen", "qty": 50, "unit_price": 10.00, "line_total": 500.00},
    ],
    "subtotal": 5500.00, "tax_amount": 990.00, "total": 6490.00, "bank_account_last4": "1234",
    "source_file": "inv_1042.pdf", "received_at": "2026-11-30T09:15:02Z",
    "extraction": {"model": "gemini-flash", "confidence": 0.94, "warnings": []},
}
_PO = {
    "po_number": "PO-2201", "vendor_id": "V-07", "order_date": "2026-11-10", "currency": "INR",
    "lines": [
        {"line_no": 1, "sku": "NB-100", "description": "Notebook", "qty": 100, "unit_price": 50.00},
        {"line_no": 2, "sku": "PN-050", "description": "Ball pen", "qty": 50, "unit_price": 10.00},
    ],
}
_RECEIPT = {
    "receipt_id": "RCPT-3001", "po_number": "PO-2201", "received_date": "2026-11-18",
    "lines": [{"sku": "NB-100", "qty_received": 90}, {"sku": "PN-050", "qty_received": 50}],
}
_VENDOR = {"vendor_id": "V-07", "name": "Asha Stationers", "gstin": None,
           "bank_account_last4": "1234", "status": "active"}


@pytest.fixture
def invoice():
    return copy.deepcopy(_INVOICE)


@pytest.fixture
def clean_invoice():
    """The sample invoice, but with the full 100 notebooks delivered (so it is clean)."""
    return copy.deepcopy(_INVOICE)


@pytest.fixture
def po():
    return copy.deepcopy(_PO)


@pytest.fixture
def receipt():
    return copy.deepcopy(_RECEIPT)


@pytest.fixture
def full_receipt():
    r = copy.deepcopy(_RECEIPT)
    r["lines"][0]["qty_received"] = 100
    return r


@pytest.fixture
def vendor():
    return copy.deepcopy(_VENDOR)


@pytest.fixture
def make_past():
    """Build an earlier invoice for the same vendor."""
    def _make(invoice_id="INV-1001", number="AS-2000", date="2026-10-01", total=6000.0, **extra):
        past = {"invoice_id": invoice_id, "vendor_id": "V-07", "vendor_name": "Asha Stationers",
                "invoice_number": number, "invoice_date": date, "total": total}
        past.update(extra)
        return past
    return _make


@pytest.fixture
def clock():
    return lambda: datetime(2026, 11, 30, 9, 15, 9, tzinfo=timezone.utc)


@pytest.fixture(autouse=True)
def restore_config():
    """Tests may change config values; put them back afterwards."""
    saved = (dict(config.REASON_WEIGHTS), config.ENABLE_OPTIONAL_CHECKS)
    yield
    config.REASON_WEIGHTS.clear()
    config.REASON_WEIGHTS.update(saved[0])
    config.ENABLE_OPTIONAL_CHECKS = saved[1]
