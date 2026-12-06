# AP AutoPilot

AP AutoPilot helps accounts-payable teams review invoices with less repetitive cross-checking. It extracts invoice details, compares them with vendor, purchase-order, and receipt records, and explains why an invoice may need attention.

## The everyday problem

An invoice can look straightforward, but reviewing it means checking several things: who sent it, whether its line items and totals add up, whether the purchase order and received goods match, and whether it may be a duplicate.

Those details are often spread across the invoice and separate business records. Manually switching between them makes review repetitive and makes discrepancies harder to spot consistently. A useful system should bring the checks together, show the reasons behind a flag, and leave the final decision visible to a human reviewer.

## How AP AutoPilot helps

1. A reviewer uploads an invoice as a PDF or image.
2. Gemini extracts the visible invoice fields and line items.
3. The backend checks totals and compares the invoice with vendor, purchase-order, and receipt data, along with other risk signals.
4. The dashboard shows the result and reasons. A reviewer can approve or reject flagged invoices, with decisions recorded in the audit history.

Reviewers can also explicitly add an extracted vendor name to the vendor master. Adding a vendor does not approve the current invoice or clear its existing flags; future invoices can match the new vendor, while purchase-order and receipt checks still apply.

## Live links

- **Application:** [AP AutoPilot](https://accounts-payable-autopilot-frontend.vercel.app)
- **API health:** [Backend health check](https://accounts-payable-autopilot.vercel.app/api/health)
- **API documentation:** [Interactive API docs](https://accounts-payable-autopilot.vercel.app/docs)
- **Demo video:** [Demo Video](https://drive.google.com/file/d/1FwoMvKgCPJtbkgbh5zP9OF5WNOomD_yg/view?usp=sharing)
- **Pitch Deck:** [Pitch Deck](https://docs.google.com/presentation/d/1Z9aZiRJmZ-9o21BusVMFzPysY1Vlo5SB/edit?usp=sharing&ouid=108785862688543591228&rtpof=true&sd=true)

## Evaluation

The repository includes an offline benchmark report based on **200 generated, labeled invoice cases**. These are separate from invoices uploaded to the live app. On this benchmark dataset, the current rules engine reports:

| Evaluation metric | Rules engine | Plain-rules baseline |
|---|---:|---:|
| Precision | 98.36% | 100% |
| Recall | 100% | 38.33% |
| False-alarm rate | 0.71% | 0% |

These are benchmark results on generated test data, not guarantees about every real invoice. The live Metrics page shows database invoice counts separately from the benchmark. Processing-time measurements are not currently included.

## Team

**Sandra — Backend**
- Decision engine and risk scoring
- Invoice validation and matching rules
- Evaluation on labeled test cases

**Shreyas — Backend**
- Invoice data and database
- Backend APIs and upload processing
- Vendor records and add-vendor flow

**Bhavana — Frontend**
- Dashboard layout and visual design
- Invoice queue and metrics screens
- Invoice upload interface

**Darren — Frontend**
- Invoice approval and rejection flow
- Reviewer confirmations and comments
- Audit trail integration

## Technology

- **Frontend:** HTML, CSS, and JavaScript
- **Backend:** Python and FastAPI
- **Invoice extraction:** Gemini API
- **Database:** PostgreSQL (Neon)
- **Hosting:** Vercel

## Scope and limitations

- Uploads accept PDF, JPEG, PNG, and WebP files up to 4 MiB.
- Uploaded file bytes are stored in PostgreSQL, so they use the database's storage quota.
- Invoice processing uses in-process background tasks; it is not a durable job queue.
- Adding a vendor only updates the vendor master and links the current invoice. It does not create purchase orders or receipts, rerun checks, or change the current invoice decision.
