"""FastAPI endpoints wrapping the Scan2CAD core pipeline."""
from __future__ import annotations

import json
import os
import shutil
import tempfile
from typing import Any

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from starlette.background import BackgroundTask

from core.template import build_default_template, fill_template

MAX_FILE_SIZE = 50 * 1024 * 1024
PDF_CONTENT_TYPE = "application/pdf"
XLSX_CONTENT_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

app = FastAPI(title="Scan2CAD API", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


async def _store_upload(upload: UploadFile, extension: str, content_type: str,
                        signature: bytes) -> bytes:
    filename = upload.filename or ""
    if not filename.lower().endswith(extension):
        raise HTTPException(status_code=400, detail=f"Expected a {extension} file")
    if (upload.content_type or "").split(";", 1)[0].strip().lower() != content_type:
        raise HTTPException(status_code=400, detail=f"Expected content type {content_type}")
    data = await upload.read(MAX_FILE_SIZE + 1)
    if len(data) > MAX_FILE_SIZE:
        raise HTTPException(status_code=413, detail="File exceeds 50 MB limit")
    if not data.startswith(signature):
        raise HTTPException(status_code=400, detail="File content does not match its type")
    return data


@app.get("/health")
def health():
    return {"status": "ok", "version": "0.1.0"}


@app.post("/api/extract")
async def extract(file: UploadFile = File(...)):
    data = await _store_upload(file, ".pdf", PDF_CONTENT_TYPE, b"%PDF-")
    with tempfile.TemporaryDirectory(prefix="scan2cad_api_extract_") as temp_dir:
        pdf_path = os.path.join(temp_dir, "input.pdf")
        output_dir = os.path.join(temp_dir, "output")
        with open(pdf_path, "wb") as target:
            target.write(data)
        from scan2cad import run
        page_data, records = run(pdf_path, output_dir)
        tags = [record.__dict__ if hasattr(record, "__dict__") else dict(record)
                for record in records]
        free_text = [item for page in page_data for item in page.get("free_text", [])]
        return {"tags": tags, "tag_count": len(tags), "free_text": free_text}


@app.post("/api/diff")
async def diff(old_pdf: UploadFile = File(...), new_pdf: UploadFile = File(...)):
    old_data = await _store_upload(old_pdf, ".pdf", PDF_CONTENT_TYPE, b"%PDF-")
    new_data = await _store_upload(new_pdf, ".pdf", PDF_CONTENT_TYPE, b"%PDF-")
    with tempfile.TemporaryDirectory(prefix="scan2cad_api_diff_") as temp_dir:
        old_path = os.path.join(temp_dir, "old.pdf")
        new_path = os.path.join(temp_dir, "new.pdf")
        output_dir = os.path.join(temp_dir, "output")
        with open(old_path, "wb") as target:
            target.write(old_data)
        with open(new_path, "wb") as target:
            target.write(new_data)
        from scan2cad import run_diff
        return run_diff(old_path, new_path, output_dir)


@app.post("/api/template")
async def template(
    template_file: UploadFile = File(..., alias="template.xlsx"),
    context: str = Form("{}"),
):
    data = await _store_upload(
        template_file, ".xlsx", XLSX_CONTENT_TYPE, b"PK"
    )
    try:
        context_data: Any = json.loads(context)
    except (TypeError, json.JSONDecodeError):
        raise HTTPException(status_code=400, detail="context must be valid JSON")
    if not isinstance(context_data, dict):
        raise HTTPException(status_code=400, detail="context must be a JSON object")

    temp_dir = tempfile.mkdtemp(prefix="scan2cad_api_template_")
    template_path = os.path.join(temp_dir, "customer_template.xlsx")
    output_path = os.path.join(temp_dir, "filled_template.xlsx")
    try:
        with open(template_path, "wb") as target:
            target.write(data)
        rows = context_data.pop("ROWS", context_data.pop("rows", None))
        fill_template(template_path, output_path, context_data, rows=rows)
    except Exception:
        shutil.rmtree(temp_dir, ignore_errors=True)
        raise
    return FileResponse(
        output_path,
        media_type=XLSX_CONTENT_TYPE,
        filename="filled_template.xlsx",
        background=BackgroundTask(shutil.rmtree, temp_dir, ignore_errors=True),
    )


@app.get("/api/template/default")
def default_template():
    """Generate and return the standard customer workbook."""
    temp_dir = tempfile.mkdtemp(prefix="scan2cad_api_default_template_")
    output_path = os.path.join(temp_dir, "pid_template.xlsx")
    try:
        build_default_template(output_path)
    except Exception:
        shutil.rmtree(temp_dir, ignore_errors=True)
        raise
    return FileResponse(
        output_path,
        media_type=XLSX_CONTENT_TYPE,
        filename="pid_template.xlsx",
        background=BackgroundTask(shutil.rmtree, temp_dir, ignore_errors=True),
    )
