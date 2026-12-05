# AP decision engine: rules

Aligned to `contract/DATA_CONTRACT.md` v1.0. One plain-English line per rule. Every number is in `config.py`, and amounts are in rupees (Rs). Field names are the contract's (`qty`, `total`, `tax_amount`, and so on).

## 2. Validation
- **R2.1** If `vendor_name`, `invoice_number`, `invoice_date` or `total` is null, or `lines` is empty, the decision is `UNREADABLE` (evidence: `unreadable_fields`). If a line has a null `qty`, `unit_price` or `line_total`, that is `UNREADABLE` too. A null `sku` is allowed. After `UNREADABLE`, no other check runs.
- **R2.2** On each line, `qty` x `unit_price` may differ from `line_total` by up to **Rs 1**, else `TOTAL_MISMATCH`.
- **R2.3** The line totals added together may differ from `subtotal` by up to **Rs 1**, else `TOTAL_MISMATCH`. If `subtotal` is null, skip this check.
- **R2.4** `subtotal` + `tax_amount` may differ from `total` by up to **Rs 1**, else `TOTAL_MISMATCH` (evidence: `computed_total`, `stated_total`). If `subtotal` or `tax_amount` is null, skip this check and log a warning in the audit entry.

## 3. Three-way match
- **R3.1** (optional) If no purchase order is found, flag `PO_NOT_FOUND` and skip the rest of this section.
- **R3.2** (optional) If a purchase order exists but there is no receipt for it, flag `NO_RECEIPT` and skip the rest of this section. With the optional checks switched off, a missing purchase order or receipt counts as having no lines, so every invoice line is flagged under R3.5.
- **R3.3** Match each invoice line to the same SKU on the purchase order and the receipt. If the invoice line has no SKU, match on description (ignoring case).
- **R3.4** If the invoiced `qty` is above the ordered quantity (allowed extra: **0 units**) or above `qty_received` (allowed extra: **0 units**), flag `QTY_MISMATCH`.
- **R3.5** If the line cannot be found on the purchase order or the receipt, flag `QTY_MISMATCH` with the missing quantity as `null` in the evidence.
- **R3.6** If the invoiced `unit_price` differs from the PO unit price by more than **2%** (higher or lower), flag `PRICE_MISMATCH`.

## 4. Duplicates
- **R4.1** Compare only with earlier invoices from the same vendor (same `vendor_id`, or the same cleaned `vendor_name` when `vendor_id` is null). Never compare an invoice with itself, and ignore earlier invoices that were rejected.
- **R4.2** Clean invoice numbers first: uppercase, keep only letters and digits, so `AS-2231` equals `AS2231`.
- **R4.3** Same vendor and the same cleaned number is `DUPLICATE` with similarity **1.0**.
- **R4.4** Same vendor, a different number, a `total` within **1%** and an `invoice_date` within **7 days** is also `DUPLICATE`. Its similarity is the average of three 0-to-1 scores: how alike the cleaned numbers are (Python `difflib`), how close the totals are, and how close the dates are.
- **R4.5** The evidence holds `matches_invoice_id` and `similarity`. If several earlier invoices match, report the highest similarity.

## 5. Risk checks
- **R5.1** If `vendor_id` is null, flag `UNKNOWN_VENDOR` (evidence: `vendor_name`).
- **R5.2** If the invoice's `bank_account_last4` differs from the vendor's usual one, flag `BANK_CHANGED`. If the invoice's value is null, skip the check.
- **R5.3** If the `total` is more than **3** standard deviations from the vendor's past totals, flag `UNUSUAL_AMOUNT` (evidence: `amount`, `vendor_mean`, `vendor_std`, `z_score`).
- **R5.4** Run the z-score check only when the vendor has at least **5** past invoices (not counting this one, and not counting rejected ones).
- **R5.5** Skip the z-score check if the vendor's standard deviation is below **Rs 1**.

## 6. Score and decision
- **R6.1** Each reason code has a weight between 0 and 1 and a severity (`low`, `medium`, `high`) in `config.py`.
- **R6.2** Score = `1 - (1-w1)(1-w2)...`, rounded to 2 decimals. Each reason code counts once, even if it fires on several lines. With no reasons, the score is 0.
- **R6.3** Auto-approve only if the score is under **0.30** and no reason has `high` severity. The status is then `auto_approved`, `needs_human` is `false`.
- **R6.4** Otherwise the status is `flagged` and `needs_human` is `true`, with every reason attached. Either way, `decided_by` is `system`.

## Why these defaults
These are starting values, not facts. The evaluation (step 9) will show which numbers need changing. Change them only in `config.py`, then run the evaluation again.
