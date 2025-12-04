import json
from invoice_qc.extractor import run_extract_folder
from invoice_qc.validator import validate_invoices_list

def test_extract_count(tmp_path):
    out = tmp_path / "extracted.json"
    # assumes sample_pdfs present at repo root for CI
    res = run_extract_folder("sample_pdfs", str(out))
    assert len(res) == 5

def test_no_mojibake_in_descriptions():
    with open("extracted.json", "r", encoding="utf-8") as f:
        data = json.load(f)
    for inv in data:
        for it in inv.get("line_items", []):
            desc = it.get("description") or ""
            assert "Ã" not in desc, f"mojibake found in {inv.get('source_filename')}"
