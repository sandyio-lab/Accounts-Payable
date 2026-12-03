# AP Automation API

FastAPI backend for the accounts-payable automation hackathon project. The app
uses Neon Postgres for persistent data and is structured to deploy as a Vercel
Python Function.

## Local setup

1. Create and activate a virtual environment.
2. Install dependencies:

   ```powershell
   python -m pip install -r requirements.txt
   ```

3. Set `DATABASE_URL` to the **pooled** Neon connection string. The Neon CLI
   stores it in `.env.local`; if configuring manually, copy `.env.example` to
   `.env` and edit it. `.env.local` takes precedence when both files exist.
4. Initialize the schema, create the deterministic demo dataset, evaluate the
   rules, and load its vendors, purchase orders, and receipts:

   ```powershell
   python init_db.py
   python generate_data.py
   python evaluate.py
   python seed_database.py
   ```

5. Start the API:

   ```powershell
   python run.py
   ```

The API is available at `http://localhost:8000`; interactive docs are at
`http://localhost:8000/docs`.

Set `GEMINI_API_KEY` in `.env.local` (or `.env`) for backend invoice extraction.
The key is never needed by frontend code. `GEMINI_MODEL` is optional and
defaults to `gemini-3.5-flash-lite`, which passed a smoke test with the sample
invoice values.

Uploads also require the private bucket settings in `.env.local`:
`OBJECT_STORAGE_ENDPOINT_URL`, `OBJECT_STORAGE_ACCESS_KEY_ID`,
`OBJECT_STORAGE_SECRET_ACCESS_KEY`, `OBJECT_STORAGE_REGION`, and
`OBJECT_STORAGE_BUCKET`.

The database URL must be configured; the app does not silently fall back to a
local database. `run.py` creates missing tables for local prototyping. To create
the schema without starting the API (including before a Vercel deployment), run:

```powershell
python init_db.py
```

`generate_data.py` creates 200 labelled synthetic cases in the ignored
`generated_data/` directory. `evaluate.py` writes local evaluation metrics to
`generated_data/evaluation_results.json`; set `EVALUATION_RESULTS_PATH` if the
API should read the file from another location. `seed_database.py` upserts the
vendor, PO, and receipt reference records used for matching. Re-running these
commands with the default seed is deterministic and safe for those reference
records.

The matching engine checks invoice totals and line items, three-way matches
invoice quantities/prices against POs and receipts, and flags unknown vendors,
near-duplicates, bank-account changes, and unusual vendor amounts. Monetary
comparisons allow Rs 1.00 variance; quantity comparisons allow 0.001. Clean
invoices auto-approve, while findings are recorded as reason codes and sent to
human review. See `API_CONTRACT.md` for the reason-code list.

Use a versioned migration before production schema changes.

## Vercel

Deploy the repository with Vercel's Python framework preset. Set `DATABASE_URL`
in the Vercel project's environment variables to the Neon pooled connection
string, and configure `GEMINI_API_KEY`, `OBJECT_STORAGE_ENDPOINT_URL`,
`OBJECT_STORAGE_ACCESS_KEY_ID`, `OBJECT_STORAGE_SECRET_ACCESS_KEY`,
`OBJECT_STORAGE_REGION`, and `OBJECT_STORAGE_BUCKET` there as well. Never
commit `.env` or paste credentials into source files. Create the schema and
seed reference data against Neon by running `python init_db.py` and
`python seed_database.py` with the same `DATABASE_URL` before deploying;
Vercel functions do not run `run.py`.

Uploads are capped at 4 MiB so the multipart request stays below Vercel's
default 4.5 MB body limit. If the project is eligible for Vercel's 20 MiB
request-body beta and it is enabled for the deployment, raise
`MAX_UPLOAD_BYTES` deliberately before accepting larger files.

The API currently uses FastAPI in-process background tasks for extraction and
matching. This is suitable for the hackathon prototype, but it is not a durable
queue: a timeout or interrupted serverless invocation can leave work
incomplete. Use a durable queue/worker before relying on it for production
processing. Unexpected processing exceptions are recorded as `unreadable`,
which allows retrying by uploading the same file again. A hard function
termination can still leave an invoice in `processing`. The generated data and
evaluation output are git-ignored; local evaluation metrics are therefore not
automatically included in a Vercel deployment.

## API

- `GET /api/health` — liveness check
- `POST /api/invoices` — upload a private invoice file and start processing
- `GET /api/invoices` — list/filter invoices
- `GET /api/invoices/{invoice_id}` — invoice, decision, and audit details
- `GET /api/invoices/{invoice_id}/audit` — audit timeline
- `POST /api/invoices/{invoice_id}/decision` — approve/reject a flagged invoice
- `GET /api/metrics` — counts by status
- `GET /docs` — interactive API documentation

`schemas.py` defines and validates the joined invoice, purchase order, receipt,
decision, and audit JSON shape in `sample_case.json`. Since the team has no
separate API contract, `API_CONTRACT.md` documents the implemented endpoint
shapes, processing rules, and generated-data evaluation.
