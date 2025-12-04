# Invoice QC Service — Jannat Khan

A complete Invoice Extraction & Quality Control service built for the Software Engineer Intern (Data & Development) assignment.

This system:

- Extracts structured invoice data from PDF invoices
- Validates them against a well-designed schema and rule set
- Provides:
  - A Python CLI
  - A FastAPI HTTP API
- Includes sample tests and clear documentation
- Designed for realistic integration into data pipelines

---

# 1. Schema & Validation Design

## 1.1 Invoice Schema

### Invoice-level fields

- `invoice_id`: string — identifier, defaults to PDF filename
- `invoice_number`: string or null — extracted from labels such as “Bestellung AUFNR”
- `invoice_date`: ISO date string — parsed from several formats (dd.mm.yyyy, yyyy-mm-dd)
- `seller_name`: string or null
- `buyer_name`: string or null
- `currency`: string or null — typically “EUR”
- `net_total`: float or null
- `tax_rate`: float or null — usually 19%
- `tax_amount`: float or null
- `gross_total`: float or null
- `source_filename`: string — original PDF filename

### Line items

Each entry contains:

- `position` (int)
- `description` (string)
- `quantity` (float)
- `unit_price` (float)
- `line_total` (float)

### Encoding normalization

Descriptions are automatically corrected to fix UTF-8 → Latin-1 mojibake (e.g. `StÃ¼ck` → `Stück`).

---

# 1.2 Validation Rules

## Completeness Rules

- `invoice_number` must exist
- `invoice_date` must parse into a valid date
- `seller_name` and `buyer_name` must not be empty
- `currency` must be one of: `EUR`, `USD`, `INR`, `AED`

## Format / Type Rules

- `invoice_date` must be in range **2000–2035**
- Numeric fields must be non-negative
- All monetary values must parse into floats correctly

## Business Rules

- Total consistency:
  | net_total + tax_amount - gross_total | <= tolerance
  tolerance = max(0.5, gross_total \* 0.005)
- Line-item totals must sum to ≈ `net_total`

## Anomaly / Duplicate Rules

A duplicate invoice is defined as having the same:
`(invoice_number, buyer_name, invoice_date)`

---

# 2. Architecture Overview

PDFs → Extractor → JSON invoices → Validator → CLI / API → Reports

### Folder Structure

invoice_qc/
extractor.py
validator.py
cli.py
api.py
sample_pdfs/
tests/
README.md
requirements.txt

---

# 3. Extraction Pipeline

- Uses `pdfplumber` for text extraction
- Regex-based label matching for:
  - Invoice number
  - Invoice date
  - Totals
  - VAT information
- Table recognition for line items using header detection (`Pos`, `Artikelbeschreibung`)
- German decimal format support (`1.234,56` → `1234.56`)
- Mojibake text repair (`StÃ¼ck` → `Stück`)
- Sanity correction for unit prices (e.g., `23359` → `233.59`)

---

# 4. Validation Core

The validator returns:

```json
{
  "summary": {
    "total_invoices": ...,
    "valid_invoices": ...,
    "invalid_invoices": ...,
    "error_counts": {}
  },
  "results": [
    {
      "invoice_id": "...",
      "is_valid": true,
      "errors": [],
      "warnings": []
    }
  ]
}
```

# 5. CLI Usage

Run:
python -m invoice_qc.cli extract --pdf-dir sample_pdfs --output extracted.json
python -m invoice_qc.cli validate --input extracted.json --report report.json
python -m invoice_qc.cli full-run --pdf-dir sample_pdfs --output extracted.json --report report.json
CLI prints:

Number of invoices

Valid/invalid count

Error summary

# 6. API Usage (FastAPI)

Start server:
uvicorn invoice_qc.api:app --reload --port 8000

Endpoints
GET /health

Response:
{ "status": "ok" }
POST /validate-json

Input: list of invoice objects
Output: summary + per-invoice results

POST /extract-and-validate-pdfs

Multipart example:
curl -X POST "http://127.0.0.1:8000/extract-and-validate-pdfs" \
 -F "files=@sample_pdfs/sample_pdf_1.pdf"

## Web-based QC Console (optional, bonus)

A minimal frontend is included at `frontend/` for quick manual review:

- Serve the folder with `python -m http.server 3000`
- Open `http://localhost:3000`
- Upload PDFs or paste JSON to run validation via the API.
  Note: CORS is enabled for `http://localhost:3000` in `invoice_qc/api.py`.

# 7. Tests

A basic pytest suite verifies:

All sample PDFs extract successfully

No encoding errors ("Ã" should not appear)

Validation rules behave correctly

Run tests:
pytest -q

# 8. AI Usage Notes (Required)

Tools Used

ChatGPT for regex exploration, debugging assistance, and scaffolding guidance.

AI-Generated Suggestions That Were Wrong

Typer CLI suggestion caused a Windows Click version error:
TypeError: TyperArgument.make_metavar() takes 1 positional argument but 2 were given
→ I replaced the CLI with a clean argparse implementation.

AI proposed oversimplified line-item parsing.
→ I rewrote logic to detect headers and multi-column rows properly.

AI ignored German decimal formatting (1.234,56).
→ I implemented custom parsing that removes thousand separators and fixes commas.

AI did not address encoding issues.
→ I added a mojibake repair function (fix_mojibake) to ensure clean text.

This demonstrates correct and responsible use of AI tools.

# 9. Assumptions & Limitations

Requires text-based PDFs (OCR not implemented)

Heuristics tuned for provided German-style invoices

Unusual table layouts may require rule updates

Numeric differences have small tolerance to account for rounding

# 10. Video Demo (Required)

Your video should show:

Problem overview

Running CLI extract + validate

Starting API and demonstrating endpoints

Code walkthrough (extractor → validator → API)

Assumptions & limitations

Upload to Google Drive and ensure link is public.

Video Link: Add here

# 11. Integration Into a Larger System

This service can be integrated with:

A document ingestion pipeline

Message queues (Kafka, RabbitMQ)

Internal QC dashboards (React/Next.js)

ASynchronous workers for invoice processing

It is container-ready and supports clean REST interfaces.

# 12. Setup Instructions

python3 -m venv .venv
source .venv/bin/activate # Windows: .venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn invoice_qc.api:app --reload --port 8000
