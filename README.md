# PDF Synthetic Filler

Local FastAPI web app for uploading one fillable AcroForm PDF, detecting its fields, and generating `N` filled plus flattened PDFs with a deterministic split between handwritten-style and printed-style outputs.

## Quickstart

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Open [http://127.0.0.1:8000](http://127.0.0.1:8000).

Optional sample form:

```bash
python samples/create_sample_pdf.py
```

This writes [`samples/sample_form.pdf`](samples/sample_form.pdf) when dependencies are installed.

## How To Use

1. Upload one fillable PDF that uses AcroForm text widgets.
2. Click `Inspect Fields` to extract field names, page indexes, and rectangles.
3. Set `N`, `Handwriting %`, and optional `Seed`.
4. Click `Generate`.
5. Wait for progress updates, then click `Download ZIP`.

Selection logic uses Python `round` exactly:

```python
k = round(N * handwriting_percent / 100)
```

The first `k` outputs are handwritten. The remaining `N - k` outputs are printed.

## Output

The ZIP contains:

- `out_<timestamp>/<index>_handwritten.pdf` or `out_<timestamp>/<index>_printed.pdf`
- `out_<timestamp>/audit.jsonl`

Each `audit.jsonl` line includes:

- output index
- mode
- seed used
- field-to-value mapping
- warnings
- flattening status

## Supported PDFs

- Fillable AcroForm PDFs with text fields
- Single or multi-page PDFs where widget rectangles are readable by PyMuPDF

## Limitations

- XFA forms are not supported.
- Field matching is heuristic and name-driven, so unusual field naming can fall back to professional placeholders.
- Flattening is best effort and validated by reopening the output and checking for remaining widgets.
- Handwriting uses simulation effects on top of available local fonts. Visual quality depends on the fonts present on the machine.
- Very dense or tiny fields may trigger shrink-to-fit warnings or placement skips.

## Third-Party Assets

This repository vendors a trimmed subset of the upstream
`X-rayLaser/pytorch-handwriting-synthesis-toolkit` project, including the
`checkpoints/Epoch_52/model.pt` pretrained checkpoint used by the handwriting
renderer. See [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) for provenance
and license notes.

## Tests

```bash
pytest -q
```
