import re
from dataclasses import dataclass
from pathlib import Path
from typing import Callable


@dataclass(frozen=True)
class Page:
    number: int
    text: str
    source: str


@dataclass(frozen=True)
class Field:
    name: str
    pattern: str
    required: bool = True


@dataclass(frozen=True)
class Evidence:
    value: str
    page: int
    quote: str
    source: str


@dataclass(frozen=True)
class Result:
    document_type: str
    fields: dict[str, Evidence]
    review: dict[str, str]
    pages: tuple[Page, ...]


INVOICE = (
    Field('invoice_number', r'(?im)^invoice\s*(?:number|no\.?|#)\s*:?\s*([A-Z0-9-]+)\s*$'),
    Field('total', r'(?im)^total\s*:?\s*([0-9]+(?:\.[0-9]{2})?)\s*$'),
)


def extract(pages: tuple[Page, ...], fields=INVOICE, *, vision=None):
    """Extract fields with page evidence; ambiguous or unverified values need review."""
    if not pages or len({p.number for p in pages}) != len(pages):
        raise ValueError('Unique page numbers are required')
    if len({f.name for f in fields}) != len(fields):
        raise ValueError('Unique field names are required')
    resolved, review = {}, {}
    for field in fields:
        candidates = []
        for page in pages:
            for match in re.finditer(field.pattern, page.text):
                candidates.append(Evidence(match.group(1).strip(), page.number,
                                           match.group(0).strip(), page.source))
        if len({c.value for c in candidates}) > 1:
            review[field.name] = 'conflicting values'
        elif candidates:
            resolved[field.name] = candidates[0]
            if candidates[0].source == 'ocr':
                review[field.name] = 'OCR-derived value; verify against image'
        elif field.required:
            review[field.name] = 'missing required field'
    missing = [f.name for f in fields if f.name in review and f.name not in resolved
               and review[f.name] == 'missing required field']
    if vision and missing:
        try:
            proposed = vision(tuple(missing))
        except Exception:
            proposed = {}
        for name in missing:
            item = proposed.get(name) if isinstance(proposed, dict) else None
            if not isinstance(item, dict):
                continue
            number, value, quote = item.get('page'), item.get('value'), item.get('quote')
            if type(number) is not int or not isinstance(value, str) or not isinstance(quote, str):
                continue
            value, quote = value.strip(), quote.strip()
            page = next((p for p in pages if p.number == number), None)
            if page and value and quote and value in quote and quote in page.text:
                resolved[name] = Evidence(value, number, quote, 'vision_text_match')
                review[name] = 'vision proposal; verify field semantics'
            else:
                review[name] = 'vision proposal lacks matching text evidence'
    doc_type = 'invoice' if any(re.search(r'\binvoice\b', p.text, re.I) for p in pages) else 'unknown'
    return Result(doc_type, resolved, review, pages)


def process_pdf(path: str | Path, fields=INVOICE, *, ocr: Callable | None = None,
                vision: Callable | None = None, min_text=20, max_pages=25,
                max_bytes=20_000_000):
    from pypdf import PdfReader
    from .adapters import render_page

    path = Path(path)
    if min(min_text, max_pages, max_bytes) < 1 or path.stat().st_size > max_bytes:
        raise ValueError('Document exceeds configured limits or invalid configuration')
    pages = []
    with path.open('rb') as handle:
        reader = PdfReader(handle)
        if reader.is_encrypted or not 0 < len(reader.pages) <= max_pages:
            raise ValueError('Encrypted or oversized page count')
        for number, page in enumerate(reader.pages, 1):
            text = page.extract_text() or ''
            source = 'native'
            if len(text.strip()) < min_text and ocr is not None:
                text, source = ocr(render_page(path, number)), 'ocr'
            pages.append(Page(number, text, source))
    fallback = None if vision is None else lambda missing: vision(
        missing, tuple(pages), lambda number: render_page(path, number))
    return extract(tuple(pages), fields, vision=fallback)
