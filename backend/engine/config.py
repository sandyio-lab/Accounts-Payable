"""
All tunable numbers for the AP decision engine live in this file.

Aligned to: contract/DATA_CONTRACT.md v1.0

Rule: no other file in backend/engine/ may contain a tolerance, weight,
threshold or reason-code string. Change behaviour here only. Each section
below matches the same-numbered section in RULES.md.
"""

# ---------------------------------------------------------------------------
# Reason codes (contract section 3). The engine may emit only these.
# ---------------------------------------------------------------------------
QTY_MISMATCH = "QTY_MISMATCH"
PRICE_MISMATCH = "PRICE_MISMATCH"
TOTAL_MISMATCH = "TOTAL_MISMATCH"
DUPLICATE = "DUPLICATE"
UNKNOWN_VENDOR = "UNKNOWN_VENDOR"
BANK_CHANGED = "BANK_CHANGED"
UNUSUAL_AMOUNT = "UNUSUAL_AMOUNT"
UNREADABLE = "UNREADABLE"
PO_NOT_FOUND = "PO_NOT_FOUND"      # optional in the contract
NO_RECEIPT = "NO_RECEIPT"          # optional in the contract

ALL_REASON_CODES = [
    QTY_MISMATCH, PRICE_MISMATCH, TOTAL_MISMATCH, DUPLICATE,
    UNKNOWN_VENDOR, BANK_CHANGED, UNUSUAL_AMOUNT, UNREADABLE,
    PO_NOT_FOUND, NO_RECEIPT,
]

# The contract marks PO_NOT_FOUND and NO_RECEIPT "implement if time allows".
# Set to False to switch both off.
ENABLE_OPTIONAL_CHECKS = True

# ---------------------------------------------------------------------------
# Statuses and audit steps used by the engine (contract sections 2 and 3)
# ---------------------------------------------------------------------------
STATUS_AUTO_APPROVED = "auto_approved"
STATUS_FLAGGED = "flagged"

STEP_VALIDATE = "validate"
STEP_MATCH = "match"
STEP_RISK = "risk"
STEP_DECIDE = "decide"

OUTCOME_OK = "ok"
OUTCOME_WARNING = "warning"
OUTCOME_FAIL = "fail"

DECIDED_BY_SYSTEM = "system"

# ---------------------------------------------------------------------------
# Section 2: Validation (amounts in rupees)
# ---------------------------------------------------------------------------
# If any of these invoice fields is null (or `lines` is empty): UNREADABLE.
REQUIRED_INVOICE_FIELDS = [
    "vendor_name", "invoice_number", "invoice_date", "lines", "total",
]
# If any of these is null on a line: UNREADABLE. (`sku` may be null.)
REQUIRED_LINE_FIELDS = ["qty", "unit_price", "line_total"]

LINE_TOTAL_TOLERANCE_RS = 1.00      # qty x unit_price vs line_total
SUBTOTAL_TOLERANCE_RS = 1.00        # sum of line totals vs subtotal
GRAND_TOTAL_TOLERANCE_RS = 1.00     # subtotal + tax_amount vs total

# ---------------------------------------------------------------------------
# Section 3: Three-way match
# ---------------------------------------------------------------------------
PRICE_TOLERANCE_PERCENT = 2.0       # invoice price may differ from the PO price by this %, either way
QTY_TOLERANCE_UNITS = 0             # invoiced qty may exceed ordered/received by this many units
MATCH_BY_DESCRIPTION_IF_NO_SKU = True   # when an invoice line has sku = null

# ---------------------------------------------------------------------------
# Section 4: Duplicate detection
# ---------------------------------------------------------------------------
# Invoice numbers are cleaned first: uppercase, keep only letters and digits.
# "Same number" means equal after cleaning. difflib is used for the
# similarity score, not for deciding that two numbers are the same.
FUZZY_AMOUNT_TOLERANCE_PERCENT = 1.0    # totals within this % are near-identical
FUZZY_DATE_WINDOW_DAYS = 7              # dates within this many days are close

# ---------------------------------------------------------------------------
# Section 5: Risk checks
# ---------------------------------------------------------------------------
BANK_LAST_DIGITS = 4                # contract stores the last 4 digits
ZSCORE_MIN_HISTORY = 5              # need at least this many past invoices
ZSCORE_THRESHOLD = 3.0              # |z| above this is unusual
ZSCORE_MIN_STD_RS = 1.00            # skip the check if std dev is below this (guards divide-by-zero)

# ---------------------------------------------------------------------------
# Section 6: Risk score and decision
# ---------------------------------------------------------------------------
# Weight: how strongly this reason alone pushes the score towards 1.
# Combined as  score = 1 - (1 - w1) * (1 - w2) * ...   (never exceeds 1).
# QTY_MISMATCH = 0.72 so that the contract's sample_case.json (one
# QTY_MISMATCH, risk_score 0.72) is reproduced exactly.
REASON_WEIGHTS = {
    QTY_MISMATCH: 0.72,
    PRICE_MISMATCH: 0.50,
    TOTAL_MISMATCH: 0.50,
    DUPLICATE: 0.90,
    UNKNOWN_VENDOR: 0.70,
    BANK_CHANGED: 0.85,
    UNUSUAL_AMOUNT: 0.40,
    UNREADABLE: 0.90,
    PO_NOT_FOUND: 0.70,
    NO_RECEIPT: 0.70,
}

# Severity goes into each Reason object ("low", "medium" or "high").
REASON_SEVERITY = {
    QTY_MISMATCH: "high",
    PRICE_MISMATCH: "medium",
    TOTAL_MISMATCH: "medium",
    DUPLICATE: "high",
    UNKNOWN_VENDOR: "high",
    BANK_CHANGED: "high",
    UNUSUAL_AMOUNT: "medium",
    UNREADABLE: "high",
    PO_NOT_FOUND: "high",
    NO_RECEIPT: "high",
}

BLOCKING_SEVERITY = "high"          # any reason with this severity blocks auto-approval
AUTO_APPROVE_BELOW = 0.30           # score must also be under this
RISK_SCORE_DECIMALS = 2             # contract example shows 0.72
