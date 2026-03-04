## Project Plan

### Milestones

1. Basic FastAPI UI + upload + field listing
   - Create app structure, HTML UI, upload endpoint, temp workspace handling.
   - Extract AcroForm fields with page index and widget rectangles.
   - Show detected fields in the UI before generation.
   - Validation:
     - `python -m compileall app handwriting pdf tests`
     - Manual UI check: upload sample PDF and confirm field list renders.

2. Synthetic data + mapping + printed PDF generation + flatten + zip
   - Add Faker-backed record generator and heuristic field mapping.
   - Render printed overlays into field rectangles, save flattened PDFs.
   - Package outputs plus `audit.jsonl` into a ZIP.
   - Validation:
     - `pytest -q tests/test_mapping.py tests/test_rounding.py`
     - Manual smoke check with sample PDF and `handwriting%=0`.

3. Handwriting simulation renderer + handwritten PDFs
   - Build handwriting image renderer with jitter, wobble, rotation, noise, and blur.
   - Fit rendered handwriting images into field rectangles.
   - Validation:
     - Manual smoke check with `handwriting%=100` and inspect visible handwritten variance.

4. Background job + progress + download endpoint
   - Add in-process background jobs and progress polling.
   - Implement `POST /generate`, `GET /status/{job_id}`, `GET /download/{job_id}`.
   - Update UI progress handling and enable ZIP download.
   - Validation:
     - Manual UI check for `N=10` and visible progress updates.

5. Tests + cleanup + README
   - Add smoke test that generates PDFs from a sample fillable PDF.
   - Document quickstart, usage, supported PDFs, and limitations.
   - Validation:
     - `pytest -q`
     - `python -m compileall app handwriting pdf tests`

### Acceptance Checks

- `k = round(N * handwriting_percent / 100)` using Python `round`.
- First `k` outputs are handwritten; remaining outputs are printed.
- Every output PDF is flattened and non-editable.
- ZIP contains `out_<timestamp>/...pdf` files and `audit.jsonl`.
- Seeded runs are reproducible for synthetic values and handwriting randomness.
