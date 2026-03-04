from __future__ import annotations

import json
import shutil
import threading
from datetime import datetime
from pathlib import Path
from typing import Optional
from uuid import uuid4
from zipfile import ZIP_DEFLATED, ZipFile

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.templating import Jinja2Templates

from app.jobs import jobs
from handwriting.renderer import HandwritingRenderer
from pdf.forms import extract_form_fields, has_form_fields
from pdf.generation import compute_handwritten_count, generate_record, map_checkbox_entry, map_field_entry
from pdf.rendering import fill_pdf


BASE_DIR = Path(__file__).resolve().parent.parent
TMP_DIR = BASE_DIR / "tmp"
TMP_DIR.mkdir(parents=True, exist_ok=True)

app = FastAPI(title="PDF Synthetic Filler")
templates = Jinja2Templates(directory=str(BASE_DIR / "app" / "templates"))

UPLOADS: dict[str, dict[str, object]] = {}


def _workspace(upload_id: str) -> Path:
    path = TMP_DIR / upload_id
    path.mkdir(parents=True, exist_ok=True)
    return path


def _save_upload(upload: UploadFile, workspace: Path) -> Path:
    dest = workspace / "source.pdf"
    with dest.open("wb") as handle:
        shutil.copyfileobj(upload.file, handle)
    return dest


@app.get("/", response_class=HTMLResponse)
async def index(request: Request) -> HTMLResponse:
    return templates.TemplateResponse("index.html", {"request": request})


@app.post("/inspect")
async def inspect_pdf(upload: UploadFile = File(...)) -> JSONResponse:
    if not upload.filename or not upload.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Upload a PDF file.")

    upload_id = uuid4().hex
    workspace = _workspace(upload_id)
    pdf_path = _save_upload(upload, workspace)
    fields = extract_form_fields(pdf_path)
    UPLOADS[upload_id] = {
        "workspace": str(workspace),
        "pdf_path": str(pdf_path),
        "fields": fields,
        "filename": upload.filename,
    }
    return JSONResponse({"upload_id": upload_id, "fields": fields})


def _job_payload(job_id: str) -> dict[str, object]:
    job = jobs.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Unknown job_id")
    return {
        "job_id": job.job_id,
        "status": job.status,
        "progress_current": job.progress_current,
        "progress_total": job.progress_total,
        "message": job.message,
        "zip_ready": bool(job.zip_path),
        "error": job.error,
        "fields": job.fields,
        "result": job.result,
    }


def _run_generation(
    job_id: str,
    *,
    upload_id: str,
    count: int,
    handwriting_percent: int,
    seed_text: Optional[str],
) -> None:
    job = jobs.update(
        job_id,
        status="running",
        progress_total=count,
        progress_current=0,
        message=f"Processing 0/{count}...",
    )
    upload_info = UPLOADS.get(upload_id)
    if not upload_info:
        jobs.update(job_id, status="error", error="Unknown upload_id", message="Upload not found")
        return

    source_pdf = Path(str(upload_info["pdf_path"]))
    fields = list(upload_info["fields"])  # type: ignore[arg-type]
    jobs.update(job_id, fields=fields)

    timestamp = datetime.utcnow().strftime("%Y%m%d%H%M%S")
    output_root = Path(str(upload_info["workspace"])) / f"out_{timestamp}"
    output_root.mkdir(parents=True, exist_ok=True)
    zip_path = Path(str(upload_info["workspace"])) / f"out_{timestamp}.zip"
    audit_path = output_root / "audit.jsonl"

    handwritten_count = compute_handwritten_count(count, handwriting_percent)
    renderer = HandwritingRenderer()
    base_seed = None if seed_text in (None, "") else int(seed_text)

    try:
        with audit_path.open("w", encoding="utf-8") as audit_file:
            for index in range(count):
                mode = "handwritten" if index < handwritten_count else "printed"
                pdf_seed = None if base_seed is None else base_seed + index
                record = generate_record(pdf_seed)
                mapping: dict[str, str] = {}
                qualified_mapping: dict[str, str] = {}
                warnings: list[str] = []
                for field in fields:
                    field_name = str(field["name"])
                    qualified_name = str(field.get("qualified_name", field_name))
                    field_type = str(field.get("field_type", ""))
                    if field_type == "CheckBox":
                        value = "checked" if map_checkbox_entry(field) else "off"
                    else:
                        value = map_field_entry(field, record)
                    if field_name not in mapping:
                        mapping[field_name] = value
                    qualified_mapping[qualified_name] = value

                destination = output_root / f"{index + 1}_{mode}.pdf"
                writer_seed = None if pdf_seed is None else pdf_seed * 1009 + 17
                writer_profile = renderer.describe_profile(writer_seed)
                render_warnings = fill_pdf(
                    source_pdf=source_pdf,
                    destination_pdf=destination,
                    fields=fields,
                    values=qualified_mapping,
                    mode=mode,
                    renderer=renderer,
                    seed=pdf_seed,
                    writer_seed=writer_seed,
                )
                warnings.extend([warning.message for warning in render_warnings])
                flattened = not has_form_fields(destination)
                if not flattened:
                    warnings.append("Flatten validation found remaining form fields.")

                audit_file.write(
                    json.dumps(
                        {
                            "index": index + 1,
                            "mode": mode,
                            "seed_used": pdf_seed,
                            "writer_profile": writer_profile if mode == "handwritten" else None,
                            "mapping": qualified_mapping,
                            "warnings": warnings,
                            "flattened": flattened,
                        }
                    )
                    + "\n"
                )
                jobs.update(
                    job_id,
                    progress_current=index + 1,
                    message=f"Processing {index + 1}/{count}...",
                )

        with ZipFile(zip_path, "w", compression=ZIP_DEFLATED) as archive:
            for item in sorted(output_root.rglob("*")):
                if item.is_file():
                    archive.write(item, arcname=f"{output_root.name}/{item.name}")

        jobs.update(
            job_id,
            status="done",
            message=f"Completed {count}/{count}.",
            zip_path=str(zip_path),
            output_dir=str(output_root),
            result={
                "handwritten_count": handwritten_count,
                "printed_count": count - handwritten_count,
                "timestamp": timestamp,
            },
        )
    except Exception as exc:  # pragma: no cover - surfaced to UI
        jobs.update(job_id, status="error", error=str(exc), message="Generation failed")


@app.post("/generate")
async def generate(
    upload_id: str = Form(...),
    count: int = Form(...),
    handwriting_percent: int = Form(...),
    seed: Optional[str] = Form(default=None),
) -> JSONResponse:
    if upload_id not in UPLOADS:
        raise HTTPException(status_code=404, detail="Upload not found.")
    if count < 1:
        raise HTTPException(status_code=400, detail="N must be at least 1.")
    if handwriting_percent < 0 or handwriting_percent > 100:
        raise HTTPException(status_code=400, detail="Handwriting % must be between 0 and 100.")
    if seed not in (None, ""):
        try:
            int(seed)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="Seed must be an integer.") from exc

    job_id = uuid4().hex
    jobs.create(job_id)
    thread = threading.Thread(
        target=_run_generation,
        kwargs={
            "job_id": job_id,
            "upload_id": upload_id,
            "count": count,
            "handwriting_percent": handwriting_percent,
            "seed_text": seed,
        },
        daemon=True,
    )
    thread.start()
    return JSONResponse({"job_id": job_id})


@app.get("/status/{job_id}")
async def status(job_id: str) -> JSONResponse:
    return JSONResponse(_job_payload(job_id))


@app.get("/download/{job_id}")
async def download(job_id: str) -> FileResponse:
    job = jobs.get(job_id)
    if not job or not job.zip_path:
        raise HTTPException(status_code=404, detail="ZIP not ready.")
    return FileResponse(
        path=job.zip_path,
        media_type="application/zip",
        filename=Path(job.zip_path).name,
    )
