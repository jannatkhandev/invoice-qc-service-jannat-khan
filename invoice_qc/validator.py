# invoice_qc/validator.py
import json
from typing import List, Dict, Any
from datetime import datetime
from collections import Counter

def is_non_empty_string(x):
    return isinstance(x, str) and x.strip() != ''

def parse_iso_date_safe(s):
    if not s:
        return None
    try:
        return datetime.strptime(s, '%Y-%m-%d').date()
    except:
        return None

def validate_invoice(inv: Dict[str, Any]) -> Dict[str, Any]:
    invoice_id = inv.get('invoice_id') or inv.get('invoice_number') or inv.get('source_filename') or '<unknown>'
    errors = []
    warnings = []

    # Completeness rules
    if not is_non_empty_string(inv.get('invoice_number')):
        errors.append('missing_field: invoice_number')
    if not is_non_empty_string(inv.get('seller_name')):
        errors.append('missing_field: seller_name')
    if not is_non_empty_string(inv.get('buyer_name')):
        errors.append('missing_field: buyer_name')

    # Date check
    dt = parse_iso_date_safe(inv.get('invoice_date'))
    if dt is None:
        errors.append('invalid_field: invoice_date')
    else:
        if dt.year < 2000 or dt.year > 2035:
            errors.append('invalid_field: invoice_date_out_of_range')

    # Currency check
    currency = inv.get('currency')
    allowlist = ['EUR', 'USD', 'INR', 'AED']
    if currency is None:
        warnings.append('missing_field: currency')
    else:
        if currency not in allowlist:
            errors.append('invalid_field: currency')

    # Amount checks
    net = inv.get('net_total')
    tax = inv.get('tax_amount')
    gross = inv.get('gross_total')

    def numeric_nonneg(x):
        return x is not None and isinstance(x, (int, float)) and x >= 0

    if net is None or not isinstance(net, (int, float)):
        errors.append('invalid_field: net_total')
    if gross is None or not isinstance(gross, (int, float)):
        errors.append('invalid_field: gross_total')
    if tax is None or not isinstance(tax, (int, float)):
        # tax can be zero but must be numeric
        warnings.append('missing_or_invalid: tax_amount')

    # Business rule: totals match
    if isinstance(net, (int, float)) and isinstance(gross, (int, float)):
        tol = max(0.5, round(abs(gross) * 0.005, 2))
        tax_calc = (gross - net) if gross is not None and net is not None else None
        if tax_calc is not None and tax is not None:
            if abs((net + tax) - gross) > tol:
                errors.append('business_rule_failed: totals_mismatch')
        elif abs((net + (tax or 0)) - gross) > tol:
            errors.append('business_rule_failed: totals_mismatch')

    # Business rule: line items sum to net_total (if items present)
    items = inv.get('line_items') or []
    if items:
        sum_lines = 0.0
        have_line_values = False
        for it in items:
            lt = it.get('line_total')
            if isinstance(lt, (int, float)):
                sum_lines += lt
                have_line_values = True
        if have_line_values and isinstance(net, (int, float)):
            tol2 = max(0.5, round(abs(net) * 0.005, 2))
            if abs(sum_lines - net) > tol2:
                errors.append('business_rule_failed: line_items_mismatch')

    # Anomaly rules
    if isinstance(gross, (int, float)) and gross < 0:
        errors.append('anomaly: negative_total')
    if isinstance(gross, (int, float)) and gross > 100_000_000:
        errors.append('anomaly: suspiciously_large_total')

    res = {
        "invoice_id": invoice_id,
        "is_valid": len(errors) == 0,
        "errors": errors,
        "warnings": warnings
    }
    return res

def validate_invoices_list(invoices: List[Dict[str, Any]]) -> Dict[str, Any]:
    results = []
    errors_counter = Counter()
    valid_count = 0
    for inv in invoices:
        res = validate_invoice(inv)
        results.append(res)
        if res['is_valid']:
            valid_count += 1
        for e in res['errors']:
            errors_counter[e] += 1
    summary = {
        "total_invoices": len(invoices),
        "valid_invoices": valid_count,
        "invalid_invoices": len(invoices) - valid_count,
        "error_counts": dict(errors_counter)
    }
    return {"summary": summary, "results": results}

# quick CLI usage
if __name__ == '__main__':
    import sys
    if len(sys.argv) < 2:
        print("Usage: python -m invoice_qc.validator extracted.json")
        sys.exit(1)
    path = sys.argv[1]
    with open(path, 'r', encoding='utf-8') as f:
        invoices = json.load(f)
    out = validate_invoices_list(invoices)
    print(json.dumps(out, indent=2, ensure_ascii=False))
