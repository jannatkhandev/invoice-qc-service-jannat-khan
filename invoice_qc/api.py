# invoice_qc/api.py
from fastapi import FastAPI, UploadFile, File
from typing import List
from invoice_qc.validator import validate_invoices_list
from fastapi.middleware.cors import CORSMiddleware
from invoice_qc.extractor import extract_invoice_fields, extract_text_from_pdf
import json

app = FastAPI(title="Invoice QC API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/health")
def health():
    return {"status": "ok"}

@app.post("/validate-json")
async def validate_json(payload: List[dict]):
    """
    Accepts a list of invoice JSON objects (same schema as extractor output).
    Returns validation summary + per-invoice results.
    """
    out = validate_invoices_list(payload)
    return out

@app.post("/extract-and-validate-pdfs")
async def extract_and_validate_pdfs(files: List[UploadFile] = File(...)):
    """
    Accepts multipart file uploads (PDFs). Returns extracted invoice objects and validation results.
    """
    extracted = []
    for f in files:
        # read into memory (acceptable for small samples)
        contents = await f.read()
        # save to temp file to use pdfplumber
        import tempfile, pathlib
        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tf:
            tf.write(contents)
            tf.flush()
            txt = extract_text_from_pdf(tf.name)
            inv = extract_invoice_fields(txt, filename=f.filename)
            extracted.append(inv)
            tf.close()
    validation = validate_invoices_list(extracted)
    return {"extracted": extracted, "validation": validation}
