# invoice_qc/extractor.py
import re
import json
from typing import List, Dict, Any, Optional
from datetime import datetime
import pdfplumber
from pathlib import Path

# ========== Helpers ==========
def normalize_whitespace(s: str) -> str:
    return re.sub(r'\s+', ' ', s).strip() if s else s

def fix_mojibake(s: str) -> str:
    if not s or 'Ã' not in s:
        return s
    try:
        fixed = s.encode('latin-1').decode('utf-8')
        # accept if fixed has more multi-byte chars (likely correct)
        if sum(1 for ch in fixed if ord(ch) > 127) >= sum(1 for ch in s if ord(ch) > 127):
            return fixed
    except Exception:
        pass
    return s

def parse_amount(s: str) -> Optional[float]:
    if s is None:
        return None
    s = str(s)
    if not s:
        return None
    s = s.replace('€', '').replace('EUR', '').replace('eur', '')
    s = s.replace('\u00A0', '')
    s = s.strip()
    if re.search(r'\d+\.\d{3},\d{1,4}', s):
        s = s.replace('.', '')
    s = s.replace(',', '.')
    s = re.sub(r'[^\d\.\-]', '', s)
    if s == '':
        return None
    try:
        return float(s)
    except:
        return None

def parse_date(s: str) -> Optional[str]:
    if not s:
        return None
    s = s.strip()
    formats = ['%d.%m.%Y', '%d.%m.%y', '%Y-%m-%d', '%d/%m/%Y']
    for fmt in formats:
        try:
            dt = datetime.strptime(s, fmt)
            return dt.strftime('%Y-%m-%d')
        except:
            pass
    m = re.search(r'(\d{1,2}\.\d{1,2}\.\d{4})', s)
    if m:
        try:
            dt = datetime.strptime(m.group(1), '%d.%m.%Y')
            return dt.strftime('%Y-%m-%d')
        except:
            return None
    return None

def find_nearest_after(label_patterns: List[str], text: str, max_chars=120) -> Optional[str]:
    for pat in label_patterns:
        m = re.search(pat, text, flags=re.IGNORECASE)
        if m:
            start = m.end()
            snippet = text[start:start+max_chars]
            snippet = snippet.split('\n')[0]
            return normalize_whitespace(snippet).strip(' :')
    return None

# ========== Patterns ==========
INVOICE_NUMBER_PATTERNS = [
    r'Bestellung\s*AUFNR[:\s-]*', r'Auftrag\s*Nr\.?', r'Invoice\s*No\.?', r'Invoice\s*Nr\.?', r'Bestell-Nr[:\s-]*'
]
INVOICE_DATE_PATTERNS = [
    r'vom\s+(\d{1,2}\.\d{1,2}\.\d{4})', r'Datum[:\s-]*', r'Date[:\s-]*'
]
LINE_HEADER_KEYWORDS = ['Pos', 'Pos.', 'Artikelbeschreibung', 'Menge', 'Preis', 'Gesamt']

# ========== Extraction core ==========
def extract_text_from_pdf(path: str) -> str:
    text_chunks = []
    with pdfplumber.open(path) as pdf:
        for page in pdf.pages:
            txt = page.extract_text() or ''
            text_chunks.append(txt)
    return '\n'.join(text_chunks)

def extract_line_items_from_text(text: str) -> List[Dict[str, Any]]:
    lines = [l.rstrip() for l in text.splitlines() if l.strip()]
    header_idx = None
    for i, ln in enumerate(lines):
        if any(k.lower() in ln.lower() for k in LINE_HEADER_KEYWORDS):
            header_idx = i
            break
    items = []
    if header_idx is None:
        return items

    # iterate lines after header
    for idx in range(header_idx + 1, min(len(lines), header_idx + 400)):
        ln = lines[idx].strip()
        # stop if we reach totals
        if re.search(r'Gesamtwert|Summe|MwSt|Gesamtbetrag', ln, flags=re.IGNORECASE):
            break
        mpos = re.match(r'^(\d+)\s+(.*)', ln)
        if not mpos:
            continue
        pos = int(mpos.group(1))
        rest = mpos.group(2).strip()

        # candidate: last numeric token in rest is often line_total
        nums_rest = re.findall(r'[\d\.,]+', rest)
        line_total = parse_amount(nums_rest[-1]) if nums_rest else None

        # description: remove trailing numeric tokens (numbers and commas/dots)
        desc = re.sub(r'[\d\.,\s]+$', '', rest).strip()
        if not desc:
            desc = rest

        # find explicit qty in the rest (e.g., '12' or '4 VE' or '1 VE=20 Stück')
        qty = None
        qmatch = re.search(r'(\d+(?:[.,]\d+)?)\s*(?:VE|Stück|Stk|St|pcs|pc)?\b', rest)
        if qmatch:
            qty = parse_amount(qmatch.group(1))

        # find a reliable unit_price candidate by scanning the next few lines:
        unit_price = None
        # scan following 4 lines for patterns like '16,0000 pro 1 VE' or '24,0000 pro 1 VE'
        for j in range(1, 6):
            if idx + j < len(lines):
                nxt = lines[idx + j]
                m_pro = re.search(r'([0-9\.,]+)\s*(?:pro\b|pro\s*\d|\bpro\b)', nxt, flags=re.IGNORECASE)
                if m_pro:
                    unit_price = parse_amount(m_pro.group(1))
                    break
                # capture 'Interne Mat.Nr: 23359 24,0000 pro 1 VE' style: try to find pro pattern later
                m_pro_inline = re.search(r'([0-9\.,]+)\s*pro\s*[0-9]', nxt, flags=re.IGNORECASE)
                if m_pro_inline:
                    unit_price = parse_amount(m_pro_inline.group(1))
                    break
                # sometimes unit price is on same line after 'pro' or 'pro 1 VE'
                m_eur = re.search(r'EUR\s*([0-9\.,]+)', nxt, flags=re.IGNORECASE)
                if m_eur:
                    # only use EUR amounts if not obviously totals line
                    if not re.search(r'Gesamt', nxt, flags=re.IGNORECASE):
                        unit_price = parse_amount(m_eur.group(1))
                        break
        # fallback: if no unit_price found, try to infer from numbers in rest (second-last number)
        if unit_price is None:
            if len(nums_rest) >= 2:
                unit_price = parse_amount(nums_rest[-2])
            else:
                unit_price = None

        # sanitize unit_price if it obviously matches an interne mat number (very large int with no decimals)
        if unit_price is not None and unit_price > 10000:
            # if there is a later 'pro' pattern giving a reasonable price, prefer it
            for j in range(1, 6):
                if idx + j < len(lines):
                    nxt = lines[idx + j]
                    m_pro2 = re.search(r'([0-9\.,]+)\s*pro', nxt, flags=re.IGNORECASE)
                    if m_pro2:
                        cand = parse_amount(m_pro2.group(1))
                        if cand and cand < unit_price:
                            unit_price = cand
                            break
            # if still huge and line_total small, try scaling heuristics (divide by 100)
            if unit_price > 10000 and line_total and line_total < unit_price:
                # try dividing by 100, 1000
                for factor in (100.0, 1000.0):
                    cand = unit_price / factor
                    if cand > 0 and line_total and abs(cand - (line_total / (qty if qty else 1))) <= max(0.5, line_total*0.01):
                        unit_price = round(cand, 2)
                        break

        # if unit_price and line_total exist and qty missing, compute qty
        if unit_price and line_total and (qty is None or qty == 0):
            try:
                qty_calc = line_total / unit_price if unit_price != 0 else None
                if qty_calc is not None:
                    qty = round(qty_calc, 6)
            except:
                pass

        # apply mojibake fix and normalize desc
        desc = fix_mojibake(desc)
        desc = normalize_whitespace(desc)

        items.append({
            "position": pos,
            "description": desc,
            "quantity": qty,
            "unit_price": unit_price,
            "line_total": line_total
        })

    return items

def extract_invoice_fields(text: str, filename: str = None) -> Dict[str, Any]:
    data: Dict[str, Any] = {}
    data['invoice_id'] = filename or None

    # invoice_number
    invoice_no = None
    for pat in INVOICE_NUMBER_PATTERNS:
        m = re.search(pat + r'([A-Z0-9\/\-\._]+)', text, flags=re.IGNORECASE)
        if m:
            invoice_no = m.group(1).strip()
            break
    if not invoice_no:
        candidate = find_nearest_after([r'Auftragsnummer', r'Auftrag', r'Bestell-Nr', r'Bestellung'], text)
        invoice_no = candidate
    data['invoice_number'] = invoice_no

    # invoice_date
    invoice_date = None
    for pat in INVOICE_DATE_PATTERNS:
        m = re.search(pat, text, flags=re.IGNORECASE)
        if m:
            if m.groups():
                candidate = m.group(1)
            else:
                candidate = find_nearest_after([pat], text, max_chars=40)
            invoice_date = parse_date(candidate) if candidate else None
            if invoice_date:
                break
    if not invoice_date:
        m = re.search(r'(\d{1,2}\.\d{1,2}\.\d{4})', text)
        if m:
            invoice_date = parse_date(m.group(1))
    data['invoice_date'] = invoice_date

    # seller_name: choose first plausible top line skipping 'Seite'
    top_lines = [ln.strip() for ln in text.splitlines()[:12] if ln.strip()]
    seller_name = None
    for ln in top_lines:
        if re.match(r'^\s*Seite\b', ln, flags=re.IGNORECASE):
            continue
        if re.search(r'Bestellung|AUFNR|Auftrag', ln, flags=re.IGNORECASE):
            continue
        if len(ln) > 3:
            seller_name = ln
            break
    data['seller_name'] = seller_name

    # buyer_name: look for Kundenanschrift or the block below header
    buyer_name = None
    m = re.search(r'(?:Kundenanschrift|Kunde|Empfänger)\:?\s*(.+)', text, flags=re.IGNORECASE)
    if m:
        buyer_name = m.group(1).split('\n')[0].strip()
    else:
        for i, ln in enumerate(text.splitlines()):
            if 'Kundenanschrift' in ln or 'Bitte liefern' in ln:
                for j in range(i, min(i+8, len(text.splitlines()))):
                    cand = text.splitlines()[j].strip()
                    if cand and not cand.lower().startswith('bitte'):
                        buyer_name = cand
                        break
                if buyer_name:
                    break
    data['buyer_name'] = buyer_name

    # currency
    currency = None
    if re.search(r'\bEUR\b|\bEuro\b|€', text, flags=re.IGNORECASE):
        currency = 'EUR'
    data['currency'] = currency

    # net_total
    net_total = None
    m = re.search(r'Gesamtwert(?:\s*EUR)?\s*[:\s]*([0-9\.,]+)', text, flags=re.IGNORECASE)
    if m:
        net_total = parse_amount(m.group(1))
    data['net_total'] = net_total

    # tax rate and amount (robust)
    tax_rate = None
    tax_amount = None
    m2 = re.search(r'MwSt[^\n\r]*?([0-9]{1,2}(?:[.,][0-9]+)?)\s*%[^\n\r]*EUR\s*([0-9\.,]+)', text, flags=re.IGNORECASE)
    if m2:
        try:
            tax_rate = float(m2.group(1).replace(',', '.'))
        except:
            tax_rate = None
        tax_amount = parse_amount(m2.group(2))
    else:
        m = re.search(r'MwSt[^\n\r]{0,120}', text, flags=re.IGNORECASE)
        if m:
            block = m.group(0)
            nums = re.findall(r'[\d\.,]+', block)
            ma = re.search(r'EUR\s*([0-9\.,]+)', text[m.end():m.end()+80], flags=re.IGNORECASE)
            if ma:
                tax_amount = parse_amount(ma.group(1))
            elif nums:
                tax_amount = parse_amount(nums[-1])
        mr = re.search(r'MwSt[^\n\r]*?([0-9]{1,2}(?:[.,][0-9]+)?)\s*%', text, flags=re.IGNORECASE)
        if mr and tax_rate is None:
            try:
                tax_rate = float(mr.group(1).replace(',', '.'))
            except:
                tax_rate = None
    data['tax_rate'] = tax_rate
    data['tax_amount'] = tax_amount

    # gross total
    gross_total = None
    m = re.search(r'Gesamtwert\s+inkl(?:\.|)\s*MwSt[^\n\r]*EUR\s*([0-9\.,]+)', text, flags=re.IGNORECASE)
    if m:
        gross_total = parse_amount(m.group(1))
    else:
        m2 = re.search(r'Gesamtwert\s+inkl[^\n\r]*([0-9\.,]+)', text, flags=re.IGNORECASE)
        if m2:
            gross_total = parse_amount(m2.group(1))
    data['gross_total'] = gross_total

    # line items
    data['line_items'] = extract_line_items_from_text(text)
    data['source_filename'] = filename

    return data

def run_extract_folder(pdf_dir: str, output_json: str) -> List[Dict[str, Any]]:
    pdf_dir = Path(pdf_dir)
    results = []
    for p in sorted(pdf_dir.glob('*.pdf')):
        try:
            txt = extract_text_from_pdf(str(p))
            extracted = extract_invoice_fields(txt, filename=p.name)
            results.append(extracted)
        except Exception as e:
            results.append({
                "invoice_id": p.name,
                "error": f"extract_failed: {str(e)}"
            })
    with open(output_json, 'w', encoding='utf-8') as f:
        json.dump(results, f, ensure_ascii=False, indent=2)
    return results

if __name__ == '__main__':
    import sys
    if len(sys.argv) < 3:
        print("Usage: python -m invoice_qc.extractor <pdf_dir> <out.json>")
    else:
        run_extract_folder(sys.argv[1], sys.argv[2])
        print("Extraction complete.")
