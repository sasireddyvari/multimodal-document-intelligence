# Multimodal Document Intelligence

Deterministic-first document processing with native PDF extraction, OCR on demand, optional vision-language model assistance, structured field extraction and page-level evidence. The pipeline separates extracted values from review decisions so ambiguous results are not silently accepted.

## Architecture

```mermaid
flowchart TD
    A[PDF and field definitions] --> B[File and page admission limits]
    B --> C[Native text extraction per page]
    C --> D{Sufficient text?}
    D -->|No and OCR enabled| E[Bounded page render and OCR]
    D -->|Yes or OCR disabled| F[Text evidence]
    E --> F
    F --> G[Deterministic field extraction]
    G --> H{Required field missing?}
    H -->|Yes and vision enabled| I[Vision model proposal]
    I --> J[Page and quote matching]
    H -->|No or vision disabled| K[Result and review reasons]
    J --> K
    B --> L[Optional native table extraction]
```

## Implemented capabilities

- Designed a page-level, deterministic-first extraction and escalation architecture.
- Integrated native PDF text extraction with bounded PDFium rendering and optional Tesseract OCR.
- Implemented configurable field patterns, required fields, invoice keyword classification, conflicting-value detection and page-level text evidence.
- Developed an optional OpenAI-compatible vision adapter for missing required fields; every vision proposal requires human review, including text-matched proposals.
- Integrated native PDF table extraction with page identifiers and cell structure.
- Established automated tests, synthetic extraction and review benchmarks, and Python CI validation.

## Advantages and trade-offs

| Design | Advantage |
| --- | --- |
| Native text first | Avoids OCR and vision inference for readable PDFs |
| Page-level OCR routing | Renders only pages below the text threshold during OCR |
| Configurable field schema | Adapts deterministic extraction to known document structures |
| Evidence and review routing | Separates matching text from ambiguous, missing or image-derived values |
| Operator-configured vision endpoint | Supports an approved private vision service without requiring a hosted provider |

## Installation and usage

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e '.[dev,ocr,tables,vision]'
# Install Tesseract and the required language data through your OS package manager.
python -m pytest -q
python -m examples.benchmark
```

```python
from dataclasses import asdict
from document_intelligence import process_pdf
from document_intelligence.adapters import tesseract, extract_tables

result = process_pdf('invoice.pdf', ocr=tesseract)
print(asdict(result))
print(extract_tables('invoice.pdf'))
```

The default schema extracts invoice number and total. Define additional fields using `Field(name, pattern, required=True)` with a regular expression containing a capture group for the value. Page references are one-based. `Result.review` maps field names to reasons requiring review; review entries can coexist with provisional values in `Result.fields`.

### Optional vision inference

```python
from openai import OpenAI
from document_intelligence import process_pdf
from document_intelligence.adapters import VisionExtractor, tesseract

client = OpenAI(base_url='http://127.0.0.1:8000/v1', api_key='configured-key', timeout=30)
vision = VisionExtractor(client, 'configured-vision-model', max_pages=3)
result = process_pdf('invoice.pdf', ocr=tesseract, vision=vision)
```

Configure a vision-capable endpoint that supports image inputs; a text-only gateway is insufficient. The adapter sends images from the first configured number of pages only when a required field is missing. It expects a JSON object with a value, page number and verbatim quote for each field. The pipeline checks matching text evidence but does not verify the semantic correctness of the field or the underlying image. Do not send sensitive documents to unauthorized endpoints.

## Repository structure

- `document_intelligence/pipeline.py` — native extraction, classification, field validation, evidence and review routing.
- `document_intelligence/adapters.py` — PDF rendering, OCR, native table extraction and vision integration.
- `examples/benchmark.py` — synthetic extraction and review cases.
- `tests/` — native PDF, OCR, table, field and vision adapter tests.
- `.github/workflows/ci.yml` — Python 3.11–3.13 test matrix with Tesseract.

## Testing and benchmarks

Run the tests and benchmark using the installation commands. The local test suite exercises generated native and scanned PDFs, a ruled table, conflicting values, custom fields and invalid vision evidence. The benchmark checks four synthetic extraction/review cases. Vision requests are mocked; the benchmark does not establish real document accuracy or inference latency.

## Technical constraints

The default invoice patterns cover a narrow set of layouts and the classification is keyword-based. Native text threshold routing can miss image-only content on mixed pages. OCR-derived fields require review; vision-only values without matching text evidence are not accepted. Native table extraction does not perform scanned-table reconstruction. Review reasons are rule-based rather than calibrated confidence scores; the library does not include a review UI. File size, page count and rendering pixel budgets are not a full sandbox for untrusted PDFs. Use isolated workers, process-level memory and time limits, protected storage and appropriate data retention. Raw extracted text and evidence may contain sensitive data. Live vision-model quality and target-environment integration require evaluation.
