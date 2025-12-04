# invoice_qc/cli.py
import argparse
import json
import sys
from pathlib import Path
from invoice_qc.extractor import run_extract_folder
from invoice_qc.validator import validate_invoices_list

def cmd_extract(args):
    pdf_dir = args.pdf_dir
    output = args.output
    Path(output).parent.mkdir(parents=True, exist_ok=True)
    print(f"Extracting PDFs from: {pdf_dir}")
    results = run_extract_folder(pdf_dir, output)
    print(f"Wrote {len(results)} extracted invoice objects to {output}")

def cmd_validate(args):
    input_path = args.input
    report = args.report
    with open(input_path, 'r', encoding='utf-8') as f:
        invoices = json.load(f)
    out = validate_invoices_list(invoices)
    with open(report, 'w', encoding='utf-8') as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    s = out['summary']
    print("Validation summary:")
    print(f"  total: {s['total_invoices']}")
    print(f"  valid: {s['valid_invoices']}")
    print(f"  invalid: {s['invalid_invoices']}")
    if s['error_counts']:
        top = sorted(s['error_counts'].items(), key=lambda x: -x[1])[:5]
        print("  top errors:")
        for k, v in top:
            print(f"    {k}: {v}")
    if s['invalid_invoices'] > 0:
        print("There are invalid invoices (exit code 2).")
        sys.exit(2)

def cmd_full_run(args):
    # run extract then validate
    cmd_extract(args)
    # prepare validate args: input is extracted file
    class A: pass
    a = A()
    a.input = args.output
    a.report = args.report
    cmd_validate(a)

def main():
    parser = argparse.ArgumentParser(prog="invoice_qc")
    sub = parser.add_subparsers(dest="cmd")

    p_extract = sub.add_parser("extract", help="Extract invoices from pdfs")
    p_extract.add_argument("--pdf-dir", required=True)
    p_extract.add_argument("--output", default="extracted_invoices.json")

    p_validate = sub.add_parser("validate", help="Validate extracted JSON")
    p_validate.add_argument("--input", required=True)
    p_validate.add_argument("--report", default="validation_report.json")

    p_full = sub.add_parser("full-run", help="Extract then validate")
    p_full.add_argument("--pdf-dir", required=True)
    p_full.add_argument("--output", default="extracted_invoices.json")
    p_full.add_argument("--report", default="validation_report.json")

    args = parser.parse_args()
    if args.cmd == "extract":
        cmd_extract(args)
    elif args.cmd == "validate":
        cmd_validate(args)
    elif args.cmd == "full-run":
        cmd_full_run(args)
    else:
        parser.print_help()
        sys.exit(1)

if __name__ == "__main__":
    main()
