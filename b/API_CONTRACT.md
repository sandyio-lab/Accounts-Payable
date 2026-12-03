# AP Automation API Contract

This contract describes the current implementation based on `sample_case.json`
and the backend checklist.

All routes are prefixed with `/api`. Uploads accept PDFs, JPEGs, PNGs, or WebP
images up to 4 MiB, leaving room for multipart overhead under Vercel's default
4.5 MB request-body limit.

## Routes

### `GET /api/health`

Returns `{"status":"ok"}`.

### `POST /api/invoices`

Multipart form field: `file`.

Returns HTTP 202 while extraction and matching run in a FastAPI background
task:

```json
{
  "invoice_id": "UUID",
  "status": "processing",
  "duplicate_upload": false
}
```

The same file hash reuses the existing invoice and returns its current status
with `duplicate_upload: true`.
If that existing invoice is `unreadable`, uploading the same file retries
extraction and returns `retried: true`.
Unexpected processing errors are recorded as `PROCESSING_FAILED` and mark the
invoice `unreadable`, so uploading the same file can retry it.

### `GET /api/invoices`

Optional query parameters: `status`, `search`, `limit` (default 50, maximum
100), and `offset` (default 0).

Returns `{"items":[...],"total":0,"limit":50,"offset":0}`. Each item contains
the invoice ID, vendor, invoice number/date, currency, total, status, risk score,
and creation time.

### `GET /api/invoices/{invoice_id}`

Returns `invoice`, `purchase_order`, `receipt`, `decision`, and `audit` fields
following the sample case shape. Purchase order and receipt are `null` when the
invoice PO cannot be resolved.

### `GET /api/invoices/{invoice_id}/audit`

Returns an array of audit records with `entry_id`, `invoice_id`, `timestamp`,
`step`, `outcome`, and `detail`.

### `POST /api/invoices/{invoice_id}/decision`

JSON body:

```json
{"status":"approved","actor":"reviewer","comment":"Reviewed"}
```

Only flagged invoices can be reviewed. Returns HTTP 409 with
`detail.code: "INVALID_STATE"` otherwise. Matching/risk checks finish before an
invoice becomes flagged; a reviewer may approve or reject it after reviewing
the recorded reasons.

### `GET /api/metrics`

Returns invoice counts by status and `evaluation`, which is the labelled
dataset metrics object when the configured evaluation JSON file is available;
otherwise it is `null`.

## Processing and matching

The processor extracts fields with Gemini, resolves the vendor and PO from the
database, and runs deterministic validation, three-way matching, and risk
checks. It writes extraction, validation, match, risk, and decision events to
the audit history.

Monetary comparisons use a Rs 1.00 tolerance; quantity comparisons use 0.001.
Potential duplicates are compared within a 7-day window, using at least 0.85
invoice-number similarity and no more than Rs 1.00 amount difference. Matching
and risk findings flag an invoice for human review; an invoice with no findings
is auto-approved. The risk score is stored from 0 to 100 and serialized from
0 to 1.

Reason codes include `MISSING_REQUIRED_FIELD`, `NO_INVOICE_LINES`,
`LINE_TOTAL_MISMATCH`, `INVOICE_TOTAL_MISMATCH`, `UNKNOWN_VENDOR`,
`PO_NOT_FOUND`, `RECEIPT_NOT_FOUND`, `PO_VENDOR_MISMATCH`,
`RECEIPT_PO_MISMATCH`, `LINE_NOT_IN_PO`, `QTY_MISMATCH`, `PRICE_MISMATCH`,
`DUPLICATE_INVOICE`, `BANK_ACCOUNT_CHANGED`, `AMOUNT_OUTLIER`, and
`PROCESSING_FAILED`.

`generate_data.py` creates 200 synthetic invoices with a fixed seed and labelled
issue categories. `evaluate.py` reports precision, recall, false alarms, and
reason counts against the plain-rules baseline. `seed_database.py` loads the
corresponding vendor, PO, and receipt reference records. Generated files are
ignored by Git; evaluation JSON must be made available to the deployment
separately if `/api/metrics` should include it.

## Errors

Known errors use FastAPI's `{"detail":{"code":"...","message":"..."}}` shape.
Important codes include `UNSUPPORTED_FILE_TYPE`, `FILE_TOO_LARGE`,
`EMPTY_FILE`, `STORAGE_UNAVAILABLE`, `NOT_FOUND`, `INVALID_STATE`, and
`INVALID_PAGINATION`.

## Serverless processing limitation

FastAPI in-process background tasks run in the same Vercel invocation and are
not durable jobs. They are acceptable for a hackathon demo but can be
interrupted by timeouts or serverless lifecycle limits; production processing
should use a durable queue and worker. If Vercel terminates the invocation
without running Python cleanup, an invoice can still remain `processing`;
re-uploading that same file will not automatically retry it until it is marked
`unreadable`.
