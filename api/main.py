"""FastAPI endpoints wrapping the Scan2CAD core pipeline."""
from __future__ import annotations
import json, os, re, shutil, tempfile, sys, time, uuid, logging
from datetime import datetime, timezone
from typing import Any
from fastapi import FastAPI, File, Form, Header, HTTPException, UploadFile, Depends, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel
from starlette.background import BackgroundTask
from core import auth, store, ratelimit
from core.config import (
    APP_VERSION, RENDER, REFERENCE_KINDS, PROJECT_REFERENCE_MAX_FILE_SIZE_BYTES,
    project_references_directory, template_fingerprint, rule_set_version,
)
import sqlite3
from core.notify import load_config_from_env, notify_all
from core.template import build_default_template, fill_template
from core.report import build_deliverable

MAX_FILE_SIZE = 50 * 1024 * 1024
LOGIN_RATE_LIMIT = 5
LOGIN_RATE_WINDOW_SEC = 300
REGISTER_RATE_LIMIT = 10
REGISTER_RATE_WINDOW_SEC = 3600
PDF_CONTENT_TYPE = "application/pdf"
XLSX_CONTENT_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
def _cors_origins() -> list[str]:
    configured = os.getenv("PID_CORS_ORIGINS", "http://localhost:3000")
    return [origin.strip() for origin in configured.split(",") if origin.strip()]

app = FastAPI(title="Scan2CAD API", version=APP_VERSION)
class _JsonAccessFormatter(logging.Formatter):
    """Serialize access records as one compact JSON object per line."""

    def format(self, record):
        return json.dumps(record.msg, separators=(",", ":"), ensure_ascii=False)


_access_logger = logging.getLogger("api.access")
_access_logger.setLevel(logging.INFO)
_access_handler = logging.StreamHandler(sys.stderr)
_access_handler.setLevel(logging.INFO)
_access_handler.setFormatter(_JsonAccessFormatter())
_access_logger.addHandler(_access_handler)
_access_logger.propagate = False


@app.middleware("http")
async def request_observability(request: Request, call_next):
    request_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex
    request.state.request_id = request_id
    started = time.perf_counter()
    status_code = 500
    try:
        response = await call_next(request)
        status_code = response.status_code
        response.headers["X-Request-ID"] = request_id
        return response
    finally:
        _access_logger.info({
            "ts": datetime.now(timezone.utc).isoformat(),
            "request_id": request_id,
            "method": request.method,
            "path": request.url.path,
            "status": status_code,
            "duration_ms": round((time.perf_counter() - started) * 1000, 3),
        })


app.add_middleware(CORSMiddleware, allow_origins=_cors_origins(),
    allow_credentials=False, allow_methods=["*"], allow_headers=["*"])

@app.on_event("startup")
def startup():
    secret = os.getenv("PID_SECRET_KEY", "").strip()
    if not secret:
        raise RuntimeError(
            "PID_SECRET_KEY is missing. Set a unique random secret before starting the API "
            "(for example: python -c \"import secrets; print(secrets.token_urlsafe(48))\")."
        )
    from core.config import INSECURE_PID_SECRET_KEY_VALUES
    if secret.casefold() in INSECURE_PID_SECRET_KEY_VALUES:
        raise RuntimeError(
            "PID_SECRET_KEY is still set to an insecure default value. Generate and configure "
            "a unique random secret before starting the API."
        )
    store.init_db()
    ratelimit.reset()


class ProjectCreate(BaseModel):
    name: str
class AuthPayload(BaseModel):
    email: str
    password: str
def require_user(authorization: str | None = Header(default=None), x_api_key: str | None = Header(default=None)):
    user = auth.read_token(authorization[7:].strip()) if authorization and authorization.startswith("Bearer ") else (auth.authenticate(x_api_key.strip()) if x_api_key else None)
    if not user: raise HTTPException(status_code=401, detail="Invalid or missing credentials")
    return user
def _require_project_owner(project_id: str, user: dict):
    if not store.project_belongs_to(project_id,user["user_id"]): raise HTTPException(status_code=404,detail="Project not found")
def _require_revision_owner(revision_id: str, user: dict):
    revisions=store.list_revisions_for_revision(revision_id)
    if not revisions or revisions[0]["owner_id"]!=user["user_id"]: raise HTTPException(status_code=404,detail="Revision not found")
    return revisions[0]

from core import document_catalogue, document_register as project_document_register
from core.config import DOC_CATALOGUE
class DocumentSeedPayload(BaseModel): sections: list[str] | None = None
class DocumentStatusPayload(BaseModel): status: str; notes: str | None = None
@app.get("/api/catalogue/sections")
def api_catalogue_sections(user: dict = Depends(require_user)): return document_catalogue.sections()
@app.get("/api/catalogue/families")
def api_catalogue_families(section: str, user: dict = Depends(require_user)):
    rows = document_catalogue.families_by_section(section)
    if rows is None: raise HTTPException(status_code=404, detail="Unknown section code")
    return rows
@app.post("/api/projects/{project_id}/documents/seed")
def api_seed_documents(project_id: str, payload: DocumentSeedPayload | None = None, user: dict = Depends(require_user)):
    _require_project_owner(project_id,user)
    try:
        return project_document_register.seed_from_catalogue(project_id,payload.sections if payload else None)
    except ValueError as exc:
        if str(exc) in {"Project not found", "Unknown section code"}: raise HTTPException(status_code=404, detail=str(exc))
        raise HTTPException(status_code=400, detail=str(exc))
@app.get("/api/projects/{project_id}/documents")
def api_documents(project_id: str,user:dict=Depends(require_user)):
    _require_project_owner(project_id,user); rows=project_document_register.list_documents(project_id)
    return {"total":len(rows),"summary":project_document_register.summary(project_id),"documents":rows}
@app.get("/api/projects/{project_id}/documents/section/{code}")
def api_documents_section(project_id:str,code:str,user:dict=Depends(require_user)):
    _require_project_owner(project_id,user)
    if document_catalogue.families_by_section(code) is None: raise HTTPException(status_code=404,detail="Unknown section code")
    rows=[r for r in project_document_register.list_documents(project_id) if r["discipline"]==code]
    return {"section":code,"total":len(rows),"documents":rows}
@app.patch("/api/projects/{project_id}/documents/{family_code}")
def api_document_status(project_id:str,family_code:str,payload:DocumentStatusPayload,user:dict=Depends(require_user)):
    _require_project_owner(project_id,user)
    if document_catalogue.family(family_code) is None: raise HTTPException(status_code=404,detail="Unknown document family code")
    try: row=project_document_register.set_status(project_id,family_code,payload.status,payload.notes)
    except ValueError as exc: raise HTTPException(status_code=400,detail=str(exc))
    if row is None: raise HTTPException(status_code=404,detail="Document family not seeded")
    return row
@app.delete("/api/projects/{project_id}/documents")
def api_clear_documents(project_id:str,user:dict=Depends(require_user)):
    _require_project_owner(project_id,user); return {"deleted":project_document_register.clear_project(project_id)}


async def _store_upload(upload: UploadFile, extension: str, content_type: str, signature: bytes) -> bytes:
    filename = upload.filename or ""
    if not filename.lower().endswith(extension):
        raise HTTPException(status_code=400, detail=f"Expected a {extension} file")
    if (upload.content_type or "").split(";", 1)[0].strip().lower() != content_type:
        raise HTTPException(status_code=400, detail=f"Expected content type {content_type}")
    data = await upload.read(MAX_FILE_SIZE + 1)
    if len(data) > MAX_FILE_SIZE: raise HTTPException(status_code=413, detail="File exceeds 50 MB limit")
    if not data.startswith(signature): raise HTTPException(status_code=400, detail="File content does not match its type")
    return data

def _change_rows(report: dict) -> list[dict]:
    rows=[]
    for kind in ("added","removed"):
        for record in report.get(kind, []):
            tag=str(record.get("tag",record.get("text","")))
            for field,value in record.items():
                rows.append({"tag":tag,"change_type":kind,"field":str(field),
                    "old_value":value if kind=="removed" else None,
                    "new_value":value if kind=="added" else None})
    for record in report.get("modified", []):
        for field,values in record.get("changes", {}).items():
            before,after = values if isinstance(values,(list,tuple)) and len(values)==2 else (None,values)
            rows.append({"tag":str(record.get("tag","")),"change_type":"modified",
                         "field":str(field),"old_value":before,"new_value":after})
    return rows

def _decode(value):
    if value is None: return None
    try: return json.loads(value)
    except (TypeError,json.JSONDecodeError): return value


def _persist_revision_overlay(revision_id: str, report: dict, output_dir: str, storage_dir: str):
    summary = report.get("summary") or {}
    if int(summary.get("total_changes", 0) or 0) <= 0:
        return None
    overlay_source = os.path.join(output_dir, "overlay_p1.png")
    if not os.path.isfile(overlay_source):
        return None
    return store.save_overlay(revision_id, overlay_source, storage_dir)


def _notify_pending_review(revision_id: str):
    enabled = os.getenv("PID_NOTIFY_ON_PENDING", "false").strip().lower()
    if enabled not in {"1", "true", "yes", "on"}:
        return
    revision = _require_revision_record(revision_id)
    summary, diff_report = _notification_payload(revision_id)
    notify_all(
        load_config_from_env(), summary, diff_report,
        revision["project_name"], revision["rev"],
        message_type="review_requested",
    )

def _require_revision_record(revision_id: str):
    revision = store.get_revision(revision_id)
    if revision is None:
        raise HTTPException(status_code=404, detail="Revision not found")
    return revision

def _notification_payload(revision_id: str):
    rows=store.get_changes(revision_id)
    grouped={}
    counts={"added":set(),"removed":set(),"modified":set()}
    for row in rows:
        kind,tag=row["change_type"],row["tag"]
        if kind not in counts: continue
        counts[kind].add(tag)
        entry=grouped.setdefault(kind+":"+tag,{"tag":tag,"changes":{}})
        if kind=="modified":
            entry["changes"][row["field"]]=[_decode(row["old_value"]),_decode(row["new_value"])]
        elif row["field"]!="tag":
            entry[row["field"]]=_decode(row["old_value"] if kind=="removed" else row["new_value"])
    diff={kind:[v for k,v in grouped.items() if k.startswith(kind+":")] for kind in counts}
    summary={"added":len(counts["added"]),"removed":len(counts["removed"]),
             "modified":len(counts["modified"]),"total_changes":sum(len(v) for v in counts.values())}
    return summary,diff

@app.get("/api/version")
def api_version():
    """Expose build and engineering-rule provenance without requiring authentication."""
    from core.templates_engine.dxf_renderer import default_template_fingerprint
    return {
        "app_version": APP_VERSION,
        "rule_set_version": rule_set_version(),
        "template_fingerprint_default": default_template_fingerprint(),
        "git_sha": os.getenv("PID_GIT_SHA") or None,
        "python": ".".join(str(part) for part in sys.version_info[:3]),
    }


@app.get("/health")
def health():
    return {"status":"ok","version":APP_VERSION}

@app.post("/api/auth/register")
def register(payload: AuthPayload, request: Request):
    client_ip = request.client.host if request.client else "unknown"
    rate_key = f"register:{client_ip}"
    if not ratelimit.allow(rate_key, REGISTER_RATE_LIMIT, REGISTER_RATE_WINDOW_SEC):
        raise HTTPException(status_code=429, detail="Too many registration attempts",
                            headers={"Retry-After": str(ratelimit.retry_after(rate_key, REGISTER_RATE_WINDOW_SEC))})
    if len(payload.password)<8: raise HTTPException(status_code=422,detail="Password must contain at least 8 characters")
    try: return auth.create_user(payload.email,payload.password)
    except sqlite3.IntegrityError: raise HTTPException(status_code=409,detail="Email already registered")
@app.post("/api/auth/login")
def login(payload: AuthPayload, request: Request):
    client_ip = request.client.host if request.client else "unknown"
    rate_key = f"login:{client_ip}:{payload.email.lower().strip()}"
    if not ratelimit.allow(rate_key, LOGIN_RATE_LIMIT, LOGIN_RATE_WINDOW_SEC):
        raise HTTPException(status_code=429, detail="Too many login attempts",
                            headers={"Retry-After": str(ratelimit.retry_after(rate_key, LOGIN_RATE_WINDOW_SEC))})
    user=auth.get_user_by_email(payload.email)
    if not user or not auth.verify_password(payload.password,user["pw_hash"],user["pw_salt"]): raise HTTPException(status_code=401,detail="Invalid email or password")
    try: return {"token":auth.make_token(user["user_id"])}
    except RuntimeError as exc: raise HTTPException(status_code=503,detail=str(exc))
@app.get("/api/projects")
def projects(user: dict = Depends(require_user)):
    return store.list_projects(user["user_id"])
@app.post("/api/projects")
def create_project(payload: ProjectCreate, user: dict = Depends(require_user)):
    name=payload.name.strip()
    if not name: raise HTTPException(status_code=400,detail="Project name is required")
    return {"project_id":store.create_project(name,user["user_id"])}


from core import document_register
from core.config import TAXONOMY


@app.post("/api/projects/{project_id}/document-register")
async def upload_document_register(project_id: str, request: Request, user: dict = Depends(require_user)):
    _require_project_owner(project_id, user)
    content_type = request.headers.get("content-type", "").split(";", 1)[0].lower()
    if content_type == "application/json":
        payload = await request.json()
        if not isinstance(payload, dict) or not isinstance(payload.get("titles"), list) or any(not isinstance(x, str) for x in payload["titles"]):
            raise HTTPException(status_code=422, detail='Expected {"titles": [...]}')
        titles = [x.strip() for x in payload["titles"] if x.strip()]
    elif content_type == "multipart/form-data":
        form = await request.form()
        upload = form.get("file")
        if not isinstance(upload, UploadFile):
            raise HTTPException(status_code=422, detail="Upload an .xlsx file in field 'file'")
        data = await _store_upload(upload, ".xlsx", XLSX_CONTENT_TYPE, b"PK")
        from io import BytesIO
        from openpyxl import load_workbook
        try:
            workbook = load_workbook(BytesIO(data), read_only=True, data_only=True)
            try:
                sheet = workbook.active
                titles = [str(row[1]).strip() for row in sheet.iter_rows(min_row=2, min_col=2, max_col=2, values_only=True)
                          if row and row[0] not in (None, "")]
            finally:
                workbook.close()
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Could not read XLSX: {exc}")
    else:
        raise HTTPException(status_code=415, detail="Use JSON or multipart XLSX upload")
    if not titles:
        raise HTTPException(status_code=400, detail="Document title list is empty")
    try:
        summary = document_register.replace_register(project_id, titles)
    except ValueError as exc:
        if str(exc) == "Project not found":
            raise HTTPException(status_code=404, detail="Project not found")
        raise
    return {"rows": document_register.get_register(project_id), "summary": summary}


@app.get("/api/projects/{project_id}/document-register")
def read_document_register(project_id: str, user: dict = Depends(require_user)):
    _require_project_owner(project_id, user)
    rows = document_register.get_register(project_id)
    summary = document_register.register_summary(project_id)
    return {"total": len(rows), "summary": summary,
            "families": {s["code"]: [
                {"family": f, "count": n, "preparable_class": p, "layer": layer}
                for f, n, p, layer in document_register.register_families(project_id, s["code"])
            ] for s in TAXONOMY["SECTIONS"]}}


@app.get("/api/projects/{project_id}/document-register/section/{code}")
def read_document_register_section(project_id: str, code: str, user: dict = Depends(require_user)):
    _require_project_owner(project_id, user)
    section = next((s for s in TAXONOMY["SECTIONS"] if s["code"] == code.upper()), None)
    if section is None:
        raise HTTPException(status_code=404, detail="Unknown taxonomy section")
    rows = [r for r in document_register.get_register(project_id) if r["discipline"] == section["code"]]
    return {"section": section, "rows": rows,
            "families": [{"family": f, "count": n, "preparable_class": p, "layer": layer}
                         for f, n, p, layer in document_register.register_families(project_id, section["code"])]}


@app.delete("/api/projects/{project_id}/document-register")
def delete_document_register(project_id: str, user: dict = Depends(require_user)):
    _require_project_owner(project_id, user)
    return {"deleted": document_register.clear_register(project_id)}


@app.post("/api/projects/{project_id}/references")
async def upload_project_reference(
    project_id: str,
    file: UploadFile = File(...),
    kind: str = Form(...),
    user: dict = Depends(require_user),
):
    _docgraph_limit(user)
    _require_project_owner(project_id, user)
    if kind not in REFERENCE_KINDS:
        raise HTTPException(status_code=400, detail={"message": "Invalid reference kind", "allowed": list(REFERENCE_KINDS)})
    original_name = (file.filename or "").replace("\\", "/").split("/")[-1].strip()
    if not original_name or original_name in {".", ".."}:
        raise HTTPException(status_code=400, detail="A valid filename is required")
    if kind == "dxf_template" and not original_name.lower().endswith(".dxf"):
        raise HTTPException(status_code=400, detail="dxf_template references must be .dxf files")
    data = await file.read(PROJECT_REFERENCE_MAX_FILE_SIZE_BYTES + 1)
    if len(data) > PROJECT_REFERENCE_MAX_FILE_SIZE_BYTES:
        raise HTTPException(status_code=413, detail="File exceeds 50 MB limit")
    try:
        directory = project_references_directory(project_id)
    except ValueError as exc:
        raise HTTPException(status_code=500, detail=str(exc))
    directory.mkdir(parents=True, exist_ok=True)
    import uuid
    upload_token = uuid.uuid4().hex
    temporary_path = directory / (upload_token + ".upload")
    try:
        with open(temporary_path, "wb") as target:
            target.write(data)
        fingerprint = template_fingerprint(str(temporary_path))
        row = store.add_project_reference(
            project_id, kind, original_name, fingerprint, len(data), user["user_id"],
        )
        final_path = directory / f"{row['id']}_{original_name}"
        temporary_path.replace(final_path)
        return row
    except Exception:
        temporary_path.unlink(missing_ok=True)
        raise


@app.get("/api/projects/{project_id}/references")
def list_project_references(project_id: str, user: dict = Depends(require_user)):
    _docgraph_limit(user)
    _require_project_owner(project_id, user)
    return store.list_project_references(project_id)


@app.get("/api/projects/{project_id}/references/{reference_id}/download")
def download_project_reference(project_id: str, reference_id: str, user: dict = Depends(require_user)):
    _docgraph_limit(user)
    _require_project_owner(project_id, user)
    row = store.get_project_reference(project_id, reference_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Project reference not found")
    path = project_references_directory(project_id) / f"{row['id']}_{row['filename']}"
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Project reference file not found")
    return FileResponse(path, filename=row["filename"], media_type="application/octet-stream")


@app.delete("/api/projects/{project_id}/references/{reference_id}")
def delete_project_reference(project_id: str, reference_id: str, user: dict = Depends(require_user)):
    _docgraph_limit(user)
    _require_project_owner(project_id, user)
    row = store.delete_project_reference(project_id, reference_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Project reference not found")
    path = project_references_directory(project_id) / f"{row['id']}_{row['filename']}"
    path.unlink(missing_ok=True)
    return {"deleted": True, "id": reference_id}


@app.get("/api/projects/{project_id}/revisions")
def project_revisions(project_id: str,user: dict = Depends(require_user)):
    _require_project_owner(project_id,user)
    revisions = store.list_revisions(project_id)
    for revision in revisions:
        decided_user = auth.get_user_by_id(revision.get("decided_by")) if revision.get("decided_by") else None
        revision["decided_by_email"] = decided_user["email"] if decided_user else None
    return revisions

@app.post("/api/projects/{project_id}/baseline")
async def create_project_baseline(
    project_id: str,
    pdf: UploadFile = File(...),
    rev: str = Form(...),
    user: dict = Depends(require_user),
):
    _require_project_owner(project_id,user)
    if store.latest_approved(project_id) is not None:
        raise HTTPException(
            status_code=409,
            detail="An approved revision already exists; use POST /api/projects/{project_id}/revisions instead.",
        )
    pdf_data = await _store_upload(pdf,".pdf",PDF_CONTENT_TYPE,b"%PDF-")
    revision = rev.strip()
    if not revision:
        raise HTTPException(status_code=400,detail="Revision is required")
    with tempfile.TemporaryDirectory(prefix="scan2cad_baseline_") as temp_dir:
        pdf_path = os.path.join(temp_dir,"baseline.pdf")
        with open(pdf_path,"wb") as target:
            target.write(pdf_data)
        revision_id = store.add_revision(
            project_id,revision,store.sha256_file(pdf_path),[],status="approved",user_id=user["user_id"],
        )
        store.save_pdf(
            revision_id,pdf_path,os.getenv("PID_STORAGE_DIR","./data/pdfs"),
        )
    return {"revision_id":revision_id,"rev":revision,"status":"approved"}


@app.post("/api/revisions")
async def create_revision(old_pdf: UploadFile=File(...), new_pdf: UploadFile=File(...),
                          project_id: str=Form(...), rev: str=Form(...), user: dict = Depends(require_user)):
    _require_project_owner(project_id,user)
    old_data=await _store_upload(old_pdf,".pdf",PDF_CONTENT_TYPE,b"%PDF-")
    new_data=await _store_upload(new_pdf,".pdf",PDF_CONTENT_TYPE,b"%PDF-")
    if not rev.strip(): raise HTTPException(status_code=400,detail="Revision is required")
    with tempfile.TemporaryDirectory(prefix="scan2cad_revision_") as temp_dir:
        old_path=os.path.join(temp_dir,"old.pdf"); new_path=os.path.join(temp_dir,"new.pdf")
        output_dir=os.path.join(temp_dir,"output")
        with open(old_path,"wb") as target: target.write(old_data)
        with open(new_path,"wb") as target: target.write(new_data)
        from scan2cad import run_diff
        report=run_diff(old_path,new_path,output_dir)
        revision_id=store.add_revision(project_id,rev.strip(),store.sha256_file(new_path),_change_rows(report))
        storage_dir=os.getenv("PID_STORAGE_DIR","./data/pdfs")
        store.save_pdf(revision_id,new_path,storage_dir)
        _persist_revision_overlay(revision_id,report,output_dir,storage_dir)
        _notify_pending_review(revision_id)
    return {"revision_id":revision_id,"summary":report["summary"],"status":"pending"}


@app.post("/api/projects/{project_id}/revisions")
async def create_project_revision(
    project_id: str,
    new_pdf: UploadFile = File(...),
    rev: str = Form(...),
    user: dict = Depends(require_user),
):
    _require_project_owner(project_id,user)
    previous = store.latest_approved(project_id)
    if previous is None:
        raise HTTPException(
            status_code=409,
            detail="no approved revision to compare against; use POST /api/revisions",
        )
    previous_path = store.get_pdf_path(previous["id"])
    if not previous_path or not os.path.isfile(previous_path):
        raise HTTPException(status_code=409, detail="The latest approved revision PDF is unavailable")
    new_data = await _store_upload(new_pdf,".pdf",PDF_CONTENT_TYPE,b"%PDF-")
    if not rev.strip():
        raise HTTPException(status_code=400,detail="Revision is required")
    with tempfile.TemporaryDirectory(prefix="scan2cad_revision_chain_") as temp_dir:
        new_path = os.path.join(temp_dir,"new.pdf")
        with open(new_path,"wb") as target:
            target.write(new_data)
        from scan2cad import run_diff
        output_dir = os.path.join(temp_dir,"output")
        report = run_diff(previous_path,new_path,output_dir)
        revision_id = store.add_revision(
            project_id,rev.strip(),store.sha256_file(new_path),_change_rows(report),
            compared_to=previous["id"],
        )
        storage_dir = os.getenv("PID_STORAGE_DIR","./data/pdfs")
        store.save_pdf(revision_id,new_path,storage_dir)
        _persist_revision_overlay(revision_id,report,output_dir,storage_dir)
        _notify_pending_review(revision_id)
    return {
        "revision_id": revision_id,
        "summary": report["summary"],
        "status": "pending",
        "compared_to": previous["rev"],
    }


@app.get("/api/revisions/pending")
def pending_revisions(user: dict = Depends(require_user)):
    return store.list_pending_revisions(user["user_id"])

@app.post("/api/revisions/{revision_id}/approve")
def approve_revision(revision_id: str,user: dict = Depends(require_user)):
    revision=_require_revision_owner(revision_id,user)
    if not store.set_status(revision_id,"approved",user["user_id"]):
        raise HTTPException(status_code=404,detail="Revision not found")
    summary,diff_report=_notification_payload(revision_id)
    notify_all(load_config_from_env(),summary,diff_report,revision["project_name"],revision["rev"])
    return {"revision_id":revision_id,"status":"approved"}

@app.post("/api/revisions/{revision_id}/reject")
def reject_revision(revision_id: str,user: dict = Depends(require_user)):
    _require_revision_owner(revision_id,user)
    if not store.set_status(revision_id,"rejected",user["user_id"]):
        raise HTTPException(status_code=404,detail="Revision not found")
    return {"revision_id":revision_id,"status":"rejected"}


@app.get("/api/revisions/{revision_id}/overlay")
def revision_overlay(revision_id: str,user: dict = Depends(require_user)):
    _require_revision_owner(revision_id,user)
    overlay_path = store.get_overlay_path(revision_id)
    if not overlay_path or not os.path.isfile(overlay_path):
        raise HTTPException(status_code=404,detail="Revision overlay not found")
    return FileResponse(overlay_path,media_type="image/png",filename=f"{revision_id}_overlay.png")

@app.get("/api/revisions/{revision_id}/changes")
def revision_changes(revision_id: str,user: dict = Depends(require_user)):
    _require_revision_owner(revision_id,user)
    return store.get_changes(revision_id)

@app.post("/api/extract")
async def extract(file: UploadFile=File(...),user: dict = Depends(require_user)):
    data=await _store_upload(file,".pdf",PDF_CONTENT_TYPE,b"%PDF-")
    with tempfile.TemporaryDirectory(prefix="scan2cad_api_extract_") as temp_dir:
        pdf_path=os.path.join(temp_dir,"input.pdf"); output_dir=os.path.join(temp_dir,"output")
        with open(pdf_path,"wb") as target: target.write(data)
        from scan2cad import run
        page_data,records=run(pdf_path,output_dir)
        tags=[record.__dict__ if hasattr(record,"__dict__") else dict(record) for record in records]
        free_text=[item for page in page_data for item in page.get("free_text",[])]
        return {"tags":tags,"tag_count":len(tags),"free_text":free_text}

@app.post("/api/diff")
async def diff(old_pdf: UploadFile=File(...),new_pdf: UploadFile=File(...),user: dict = Depends(require_user)):
    old_data=await _store_upload(old_pdf,".pdf",PDF_CONTENT_TYPE,b"%PDF-")
    new_data=await _store_upload(new_pdf,".pdf",PDF_CONTENT_TYPE,b"%PDF-")
    with tempfile.TemporaryDirectory(prefix="scan2cad_api_diff_") as temp_dir:
        old_path=os.path.join(temp_dir,"old.pdf"); new_path=os.path.join(temp_dir,"new.pdf")
        output_dir=os.path.join(temp_dir,"output")
        with open(old_path,"wb") as target: target.write(old_data)
        with open(new_path,"wb") as target: target.write(new_data)
        from scan2cad import run_diff
        return run_diff(old_path,new_path,output_dir)


@app.post("/api/deliverable")
async def deliverable(
    old_pdf: UploadFile = File(...),
    new_pdf: UploadFile = File(...),
    template: UploadFile = File(...),
    project: str = Form(""),
    revision: str = Form(""),
    author: str = Form(""),
    user: dict = Depends(require_user),
):
    old_data = await _store_upload(old_pdf, ".pdf", PDF_CONTENT_TYPE, b"%PDF-")
    new_data = await _store_upload(new_pdf, ".pdf", PDF_CONTENT_TYPE, b"%PDF-")
    template_data = await _store_upload(template, ".xlsx", XLSX_CONTENT_TYPE, b"PK")
    temp_dir = tempfile.mkdtemp(prefix="scan2cad_deliverable_")
    old_path = os.path.join(temp_dir, "old.pdf")
    new_path = os.path.join(temp_dir, "new.pdf")
    template_path = os.path.join(temp_dir, "customer_template.xlsx")
    output_path = os.path.join(temp_dir, "deliverable.xlsx")
    try:
        for path, data in ((old_path, old_data), (new_path, new_data), (template_path, template_data)):
            with open(path, "wb") as target:
                target.write(data)
        from scan2cad import run_diff
        report = run_diff(old_path, new_path, os.path.join(temp_dir, "diff"))
        from datetime import date
        build_deliverable(report, template_path, output_path, {
            "PROJECT": project, "REVISION": revision, "DATE": date.today().isoformat(),
            "AUTHOR": author, "DRAWING_NO": "",
        })
    except ValueError as exc:
        shutil.rmtree(temp_dir, ignore_errors=True)
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception:
        shutil.rmtree(temp_dir, ignore_errors=True)
        raise
    return FileResponse(
        output_path, media_type=XLSX_CONTENT_TYPE, filename="deliverable.xlsx",
        background=BackgroundTask(shutil.rmtree, temp_dir, ignore_errors=True),
    )

@app.post("/api/template")
async def template(template_file: UploadFile=File(...,alias="template.xlsx"),context: str=Form("{}"),user: dict = Depends(require_user)):
    data=await _store_upload(template_file,".xlsx",XLSX_CONTENT_TYPE,b"PK")
    try: context_data: Any=json.loads(context)
    except (TypeError,json.JSONDecodeError): raise HTTPException(status_code=400,detail="context must be valid JSON")
    if not isinstance(context_data,dict): raise HTTPException(status_code=400,detail="context must be a JSON object")
    temp_dir=tempfile.mkdtemp(prefix="scan2cad_api_template_")
    template_path=os.path.join(temp_dir,"customer_template.xlsx"); output_path=os.path.join(temp_dir,"filled_template.xlsx")
    try:
        with open(template_path,"wb") as target: target.write(data)
        rows=context_data.pop("ROWS",context_data.pop("rows",None))
        fill_template(template_path,output_path,context_data,rows=rows)
    except Exception:
        shutil.rmtree(temp_dir,ignore_errors=True); raise
    return FileResponse(output_path,media_type=XLSX_CONTENT_TYPE,filename="filled_template.xlsx",
        background=BackgroundTask(shutil.rmtree,temp_dir,ignore_errors=True))

@app.get("/api/template/default")
def default_template(user: dict = Depends(require_user)):
    temp_dir=tempfile.mkdtemp(prefix="scan2cad_api_default_template_")
    output_path=os.path.join(temp_dir,"pid_template.xlsx")
    try: build_default_template(output_path)
    except Exception:
        shutil.rmtree(temp_dir,ignore_errors=True); raise
    return FileResponse(output_path,media_type=XLSX_CONTENT_TYPE,filename="pid_template.xlsx",
        background=BackgroundTask(shutil.rmtree,temp_dir,ignore_errors=True))

from core import docgraph
DOCGRAPH_RATE_LIMIT=60
DOCGRAPH_RATE_WINDOW_SEC=60
def _docgraph_limit(user):
 key="docgraph:"+str(user["user_id"])
 if not ratelimit.allow(key,DOCGRAPH_RATE_LIMIT,DOCGRAPH_RATE_WINDOW_SEC):
  raise HTTPException(status_code=429,detail="Too many document graph requests",headers={"Retry-After":str(ratelimit.retry_after(key,DOCGRAPH_RATE_WINDOW_SEC))})

from core.config import TAXONOMY
from core.doc_taxonomy import classify_many, summarise, families as taxonomy_families

@app.get("/api/taxonomy/sections")
def api_taxonomy_sections(user: dict = Depends(require_user)):
    return TAXONOMY["SECTIONS"]


@app.get("/api/taxonomy/rules")
def api_taxonomy_rules(user: dict = Depends(require_user)):
    return {
        "DISCIPLINE_PATTERNS": TAXONOMY["DISCIPLINE_PATTERNS"],
        "PREPARABLE": TAXONOMY["PREPARABLE"],
        "PRECEDENCE": TAXONOMY["PRECEDENCE"],
    }


@app.post("/api/taxonomy/classify")
async def api_taxonomy_classify(request: Request, user: dict = Depends(require_user)):
    content_type = request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
    if content_type == "application/json":
        try:
            payload = await request.json()
        except (json.JSONDecodeError, UnicodeDecodeError):
            raise HTTPException(status_code=400, detail="Invalid JSON body")
        if not isinstance(payload, dict) or not isinstance(payload.get("titles"), list):
            raise HTTPException(status_code=422, detail='Expected JSON object with a "titles" list')
        titles = payload["titles"]
        if any(not isinstance(title, str) for title in titles):
            raise HTTPException(status_code=422, detail="Every title must be a string")
    elif content_type == "multipart/form-data":
        form = await request.form()
        upload = form.get("file") or form.get("xlsx") or form.get("upload")
        if upload is None or not hasattr(upload, "read") or not hasattr(upload, "filename"):
            raise HTTPException(status_code=422, detail="Upload one .xlsx file in the 'file' field")
        if not (upload.filename or "").lower().endswith(".xlsx"):
            raise HTTPException(status_code=400, detail="Expected an .xlsx file")
        if (upload.content_type or "").split(";", 1)[0].strip().lower() != XLSX_CONTENT_TYPE:
            raise HTTPException(status_code=400, detail="Expected an XLSX upload")
        data = await upload.read(MAX_FILE_SIZE + 1)
        if len(data) > MAX_FILE_SIZE:
            raise HTTPException(status_code=413, detail="File exceeds 50 MB limit")
        if not data.startswith(b"PK"):
            raise HTTPException(status_code=400, detail="File content does not match XLSX format")
        from io import BytesIO
        from openpyxl import load_workbook
        try:
            workbook = load_workbook(BytesIO(data), read_only=True, data_only=True)
            try:
                titles = []
                for worksheet in workbook.worksheets:
                    iterator = worksheet.iter_rows(values_only=True)
                    first = next(iterator, ())
                    headers = [str(value or "").strip().casefold() for value in first]
                    title_column = next((index for index, value in enumerate(headers)
                                         if value in {"title", "document title", "document name"}), None)
                    if title_column is None:
                        if first and first[0] not in (None, ""):
                            titles.append(str(first[0]).strip())
                        titles.extend(str(row[0]).strip() for row in iterator if row and row[0] not in (None, ""))
                    else:
                        titles.extend(str(row[title_column]).strip() for row in iterator
                                      if len(row) > title_column and row[title_column] not in (None, ""))
            finally:
                workbook.close()
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Could not read XLSX: {exc}")
    else:
        raise HTTPException(status_code=415, detail="Use application/json or multipart/form-data with an .xlsx upload")

    rows = classify_many(titles)
    summary = summarise(rows)
    grouped_families = {
        section["code"]: [
            {"family": family, "count": count, "preparable_class": preparable, "layer": layer}
            for family, count, preparable, layer in taxonomy_families(rows, section["code"])
        ]
        for section in TAXONOMY["SECTIONS"]
    }
    return {"rows": rows, "summary": summary, "families": grouped_families}


@app.get("/api/docgraph")
def api_docgraph(user:dict=Depends(require_user)):_docgraph_limit(user);return docgraph.load_graph()
@app.delete("/api/docgraph")
def api_docgraph_reset(user:dict=Depends(require_user)):
 _docgraph_limit(user)
 graph={"version":1,"schema":"docgraph/v1","updated_at":"2026-12-18","nodes":[],"edges":[]}
 docgraph.save_graph(graph)
 return {"reset":True,"graph":graph}
@app.get("/api/docgraph/nodes")
def api_docgraph_nodes(user:dict=Depends(require_user)):_docgraph_limit(user);return docgraph.load_graph()["nodes"]
@app.post("/api/docgraph/nodes")
def api_docgraph_add_node(payload:dict,user:dict=Depends(require_user)):
 _docgraph_limit(user)
 try:return docgraph.add_node(payload)
 except ValueError as e:raise HTTPException(status_code=400,detail=str(e))
@app.delete("/api/docgraph/nodes/{node_id}")
def api_docgraph_remove_node(node_id:str,user:dict=Depends(require_user)):
 _docgraph_limit(user)
 try:return docgraph.remove_node(node_id)
 except KeyError:raise HTTPException(status_code=404,detail="Node not found")
@app.get("/api/docgraph/edges")
def api_docgraph_edges(user:dict=Depends(require_user)):_docgraph_limit(user);return docgraph.load_graph()["edges"]
@app.post("/api/docgraph/edges")
def api_docgraph_add_edge(payload:dict,user:dict=Depends(require_user)):
 _docgraph_limit(user)
 try:return docgraph.add_edge(payload)
 except ValueError as e:raise HTTPException(status_code=400,detail=str(e))
@app.delete("/api/docgraph/edges")
def api_docgraph_remove_edge(source:str,target:str,user:dict=Depends(require_user)):
 _docgraph_limit(user)
 try:return docgraph.remove_edge(source,target)
 except KeyError:raise HTTPException(status_code=404,detail="Edge not found")
@app.get("/api/docgraph/impact")
def api_docgraph_impact(doc:str|None=None,depth:int=4,revision_id:str|None=None,user:dict=Depends(require_user)):
 _docgraph_limit(user)
 if revision_id:
  _require_revision_owner(revision_id,user);return docgraph.impact_from_revision(revision_id)
 if doc:
  try:return {"doc":doc,"affected_documents":docgraph.downstream(doc,depth)}
  except KeyError:raise HTTPException(status_code=404,detail="Node not found")
 raise HTTPException(status_code=400,detail="Provide doc or revision_id")
@app.post("/api/docgraph/validate")
def api_docgraph_validate(user:dict=Depends(require_user)):_docgraph_limit(user);return docgraph.validate()


def _safe_filename_part(value: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", str(value)).strip("._")
    return cleaned or "unknown"



class DeliverableGeneratePayload(BaseModel):
    family_code: str
    revision_id: str
    source_document: str | None = None
    extracted: dict | None = None

class DeliverableWorkbookPayload(BaseModel):
    family_codes: list[str]
    revision_id: str
    extracted: dict | None = None

class DeliverableExtractPayload(BaseModel):
    revision_id: str

def _extract_revision_payload(revision_id: str, source_document: str | None = None) -> dict:
    revision = store.get_revision(revision_id)
    if revision is None:
        raise HTTPException(status_code=404, detail="Revision not found")
    from core.extraction_bridge import extract_for_revision
    try:
        extracted = extract_for_revision(revision["project_id"], revision_id)
    except (LookupError, FileNotFoundError) as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    if source_document:
        extracted["source_document"] = source_document
    return extracted

@app.get("/api/deliverable/supported")
def deliverable_supported(user: dict = Depends(require_user)):
    from core.deliverable_generator import supported_families
    return supported_families()

@app.post("/api/projects/{project_id}/deliverables/extract")
def extract_project_revision(project_id: str, payload: DeliverableExtractPayload,
                              user: dict = Depends(require_user)):
    _require_project_owner(project_id, user)
    from core.extraction_bridge import extract_for_revision
    try:
        extracted = extract_for_revision(project_id, payload.revision_id)
    except (LookupError, FileNotFoundError) as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {
        **extracted,
        "tag_count": len(extracted.get("tags", [])),
        "line_count": len(extracted.get("lines", [])),
        "equipment_count": len(extracted.get("equipment", [])),
    }

@app.post("/api/projects/{project_id}/deliverables/generate")
def generate_project_deliverable(project_id: str, payload: DeliverableGeneratePayload,
                                 user: dict = Depends(require_user)):
    _require_project_owner(project_id, user)
    revision = store.get_revision(payload.revision_id)
    if revision is None or revision["project_id"] != project_id:
        raise HTTPException(status_code=404, detail="Revision not found")
    from core.deliverable_generator import generate
    extracted = payload.extracted if payload.extracted is not None else _extract_revision_payload(
        payload.revision_id, payload.source_document
    )
    result = generate(payload.family_code, extracted)
    if result is None:
        raise HTTPException(status_code=404, detail="Unknown or unsupported document family")
    return result

@app.post("/api/projects/{project_id}/deliverables/generate-workbook")
def generate_project_deliverables_workbook(project_id: str, payload: DeliverableWorkbookPayload,
                                           user: dict = Depends(require_user)):
    _require_project_owner(project_id, user)
    revision = store.get_revision(payload.revision_id)
    if revision is None or revision["project_id"] != project_id:
        raise HTTPException(status_code=404, detail="Revision not found")
    if not payload.family_codes or len(payload.family_codes) != len(set(payload.family_codes)):
        raise HTTPException(status_code=400, detail="Provide unique family_codes")
    from core.deliverable_generator import generate
    from core.document_catalogue import family as catalogue_family
    from core.templates_engine.excel_renderer import render_workbook
    extracted = payload.extracted if payload.extracted is not None else _extract_revision_payload(payload.revision_id)
    generated_sheets = []
    for family_code in payload.family_codes:
        item = catalogue_family(family_code)
        result = generate(family_code, extracted)
        if item is None or result is None:
            raise HTTPException(status_code=404, detail=f"Unknown or unsupported family: {family_code}")
        generated_sheets.append({
            "title": item["family_en"],
            "columns": result["columns"],
            "rows": result["rows"],
        })
    temp_dir = tempfile.mkdtemp(prefix="scan2cad_generated_workbook_")
    output_path = os.path.join(temp_dir, "deliverables.xlsx")
    try:
        render_workbook({}, output_path, sheets=[], generated_sheets=generated_sheets)
    except Exception:
        shutil.rmtree(temp_dir, ignore_errors=True)
        raise
    filename = f"{_safe_filename_part(revision['project_name'])}_generated_deliverables.xlsx"
    return FileResponse(output_path, media_type=XLSX_CONTENT_TYPE, filename=filename,
                        background=BackgroundTask(shutil.rmtree, temp_dir, ignore_errors=True))


@app.get("/api/deliverable/workbook")
def deliverable_workbook(
    project_id: str,
    revision_id: str,
    doc_id: str,
    record: bool = True,
    user: dict = Depends(require_user),
):
    """Build the current renderer workbook from a stored project revision."""
    _docgraph_limit(user)
    _require_project_owner(project_id, user)
    revision = store.get_revision(revision_id)
    if revision is None or revision["project_id"] != project_id:
        raise HTTPException(status_code=404, detail="Project revision not found")

    graph = docgraph.load_graph()
    node = next((item for item in graph["nodes"] if item["id"] == doc_id), None)
    if node is None:
        raise HTTPException(status_code=404, detail="Document node not found")
    if doc_id not in RENDER["doc_sheets"]:
        raise HTTPException(status_code=400, detail="No renderer sheet exists for this document")

    from dataclasses import asdict, is_dataclass
    from datetime import date
    from core.models.adapters import instrument_from_extracted
    from core.engineering_rules.signal_inference import infer_signal
    from core.engineering_rules.cable_calculator import build_cables
    from core.engineering_rules.hookup_selector import select_hookup
    from core.engineering_rules.cause_effect_engine import build_cause_effect
    from core.templates_engine.excel_renderer import render_workbook

    instruments, signals, hookups, decisions = [], [], [], []
    pdf_path = store.get_pdf_path(revision_id)
    if pdf_path and os.path.isfile(pdf_path):
        with tempfile.TemporaryDirectory(prefix="scan2cad_workbook_extract_") as extract_dir:
            from scan2cad import run as extract_pdf
            _pages, extracted = extract_pdf(pdf_path, extract_dir)
        for record in extracted:
            raw = asdict(record) if is_dataclass(record) else dict(record)
            try:
                instrument = instrument_from_extracted(raw)
            except ValueError:
                continue
            instruments.append(instrument)
            signal, signal_decisions = infer_signal(instrument)
            signal.parameters["tag"] = instrument.tag
            signals.append(signal)
            decisions.extend(signal_decisions)
            hookup, hookup_decisions = select_hookup(instrument)
            hookups.append(hookup)
            decisions.extend(hookup_decisions)

    cables, cable_decisions = build_cables(signals)
    decisions.extend(cable_decisions)
    cause_effect, ce_decisions = build_cause_effect(instruments, signals)
    decisions.extend(ce_decisions)

    model = {
        "metadata": {
            "PROJECT": revision["project_name"],
            "REV": revision["rev"],
            "DATE": date.today().isoformat(),
            "DOCUMENT": node.get("title") or doc_id,
            "DOCUMENT_CODE": node.get("code") or doc_id,
        },
        "instruments": instruments,
        "signals": signals,
        "cables": cables,
        "hookups": hookups,
        "cause_effect": cause_effect,
        "docgraph": graph,
        "lines": [],
        "equipment": [],
        "decisions": decisions,
        "revisions": [
            {
                "revision_id": item["id"],
                "revision": item["rev"],
                "status": item["status"],
                "created_at": item["created_at"],
                "author": item.get("decided_by_email") or item.get("decided_by"),
                "summary": item.get("compared_to_rev") or "",
            }
            for item in store.list_revisions(project_id)
        ],
    }
    # Empty source collections are represented as review rows, never as fabricated values.
    for key in ("instruments", "signals", "cables", "hookups", "lines", "equipment", "decisions"):
        if not model[key]:
            model[key] = [{}]
    if not cause_effect.rows:
        model["cause_effect"] = {"rows": [{}]}

    temp_dir = tempfile.mkdtemp(prefix="scan2cad_workbook_")
    output_path = os.path.join(temp_dir, "deliverable.xlsx")
    try:
        project_rows = project_document_register.list_documents(project_id)
        if project_rows or not record:
            project_summary = project_document_register.summary(project_id)
            render_workbook(model, output_path, doc_id=doc_id,
                            document_register_rows=project_rows,
                            document_register_summary=project_summary)
        else:
            render_workbook(model, output_path, doc_id=doc_id)
    except Exception:
        shutil.rmtree(temp_dir, ignore_errors=True)
        raise

    project_part = _safe_filename_part(revision["project_name"])
    code_part = _safe_filename_part(node.get("code") or doc_id)
    revision_part = _safe_filename_part(revision["rev"])
    filename = f"{project_part}_{code_part}_r{revision_part}.xlsx"
    if record:
        from core.config import rule_set_version
        try:
            store.add_generated_document(
                project_id=project_id,
                revision_id=revision_id,
                doc_id=doc_id,
                filename=filename,
                rule_set_version=rule_set_version(),
                created_by=user["user_id"],
            )
        except Exception:
            shutil.rmtree(temp_dir, ignore_errors=True)
            raise
    return FileResponse(
        output_path,
        media_type=XLSX_CONTENT_TYPE,
        filename=filename,
        background=BackgroundTask(shutil.rmtree, temp_dir, ignore_errors=True),
    )



@app.post("/api/deliverable/template/validate")
async def validate_deliverable_template(
    template: UploadFile = File(...),
    user: dict = Depends(require_user),
):
    """Validate an uploaded DXF template; the upload is temporary and never retained."""
    _docgraph_limit(user)
    if not (template.filename or "").lower().endswith(".dxf"):
        raise HTTPException(status_code=400, detail="Expected a .dxf file")
    content_type = (template.content_type or "").split(";", 1)[0].strip().lower()
    if content_type not in {"application/dxf", "image/vnd.dxf", "application/octet-stream", "application/x-autocad"}:
        raise HTTPException(status_code=400, detail="Expected DXF content")
    data = await template.read(MAX_FILE_SIZE + 1)
    if len(data) > MAX_FILE_SIZE:
        raise HTTPException(status_code=413, detail="File exceeds 50 MB limit")
    from core.templates_engine.dxf_renderer import validate_template
    with tempfile.TemporaryDirectory(prefix="scan2cad_validate_dxf_") as temp_dir:
        path = os.path.join(temp_dir, "uploaded_template.dxf")
        with open(path, "wb") as target:
            target.write(data)
        problems = validate_template(path)
    return {"ok": not problems, "problems": problems}


@app.get("/api/deliverable/capabilities")
def deliverable_capabilities(user: dict = Depends(require_user)):
    _docgraph_limit(user)
    return {"doc_sheets": RENDER["doc_sheets"], "doc_drawings": RENDER["doc_drawings"]}


@app.get("/api/deliverable/drawing")
@app.post("/api/deliverable/drawing")
def deliverable_drawing(project_id: str, revision_id: str, doc_id: str, record: bool = True,
                        reference_id: str | None = None,
                        user: dict = Depends(require_user)):
    """Render and stream a configured hook-up or loop DXF."""
    _docgraph_limit(user)
    _require_project_owner(project_id, user)
    revision = store.get_revision(revision_id)
    if revision is None or revision["project_id"] != project_id:
        raise HTTPException(status_code=404, detail="Project revision not found")
    graph = docgraph.load_graph()
    node = next((item for item in graph["nodes"] if item["id"] == doc_id), None)
    if node is None:
        raise HTTPException(status_code=404, detail="Document node not found")
    drawing_type = RENDER["doc_drawings"].get(doc_id)
    if drawing_type not in {"hookup", "loop"}:
        raise HTTPException(status_code=400, detail="No drawing renderer exists for this document")
    from dataclasses import asdict, is_dataclass
    from core.models.adapters import instrument_from_extracted
    from core.engineering_rules.signal_inference import infer_signal
    from core.engineering_rules.cable_calculator import build_cables
    from core.engineering_rules.hookup_selector import select_hookup
    from core.templates_engine.dxf_renderer import (
        render_hookup_dxf, render_loop_dxf, default_template_fingerprint, validate_template,
    )
    template_path = None
    selected_template_fingerprint = default_template_fingerprint()
    if reference_id:
        reference = store.get_project_reference(project_id, reference_id)
        if reference is None:
            raise HTTPException(status_code=400, detail={"message": "Reference not found for this project", "problems": ["Unknown reference_id"]})
        if reference["kind"] != "dxf_template":
            raise HTTPException(status_code=400, detail={"message": "Reference is not a DXF template", "problems": ["reference kind must be dxf_template"]})
        template_path = str(project_references_directory(project_id) / f"{reference['id']}_{reference['filename']}")
        if not os.path.isfile(template_path):
            raise HTTPException(status_code=400, detail={"message": "Reference file is unavailable", "problems": ["Stored DXF file is missing"]})
        problems = validate_template(template_path)
        if problems:
            raise HTTPException(status_code=400, detail={"message": "Invalid DXF template", "problems": problems})
        selected_template_fingerprint = template_fingerprint(template_path)
    instruments, signals, hookups = [], [], []
    pdf_path = store.get_pdf_path(revision_id)
    if pdf_path and os.path.isfile(pdf_path):
        with tempfile.TemporaryDirectory(prefix="scan2cad_drawing_extract_") as extract_dir:
            from scan2cad import run as extract_pdf
            _pages, extracted = extract_pdf(pdf_path, extract_dir)
        for item in extracted:
            raw = asdict(item) if is_dataclass(item) else dict(item)
            try:
                instrument = instrument_from_extracted(raw)
            except ValueError:
                continue
            instruments.append(instrument)
            signal, _ = infer_signal(instrument)
            signal.parameters["tag"] = instrument.tag
            signals.append(signal)
            hookup, _ = select_hookup(instrument)
            hookups.append(hookup)
    cables, _ = build_cables(signals)
    temp_dir = tempfile.mkdtemp(prefix="scan2cad_drawing_")
    output_path = os.path.join(temp_dir, "deliverable.dxf")
    try:
        if drawing_type == "hookup":
            render_hookup_dxf(hookups or [{}], output_path, template_path=template_path)
        else:
            render_loop_dxf(instruments or [{}], signals, cables, output_path, template_path=template_path)
    except Exception:
        shutil.rmtree(temp_dir, ignore_errors=True)
        raise
    filename = f"{_safe_filename_part(revision['project_name'])}_{_safe_filename_part(doc_id)}_r{_safe_filename_part(revision['rev'])}.dxf"
    if record:
        from core.config import rule_set_version
        try:
            store.add_generated_document(
                project_id, revision_id, doc_id, filename,
                rule_set_version(), user["user_id"],
                template_fingerprint=selected_template_fingerprint,
            )
        except Exception:
            shutil.rmtree(temp_dir, ignore_errors=True)
            raise
    return FileResponse(output_path, media_type="application/dxf", filename=filename,
                         background=BackgroundTask(shutil.rmtree, temp_dir, ignore_errors=True))


@app.get("/api/deliverable/history")
def deliverable_history(
    project_id: str,
    doc_id: str | None = None,
    limit: int | None = None,
    offset: int | None = None,
    user: dict = Depends(require_user),
):
    """List generated deliverables newest first.

    With neither pagination parameter supplied, preserve the legacy bare-list
    response. Supplying limit or offset returns {items,total,limit,offset}.
    """
    _docgraph_limit(user)
    _require_project_owner(project_id, user)
    if doc_id is not None:
        graph = docgraph.load_graph()
        if not any(item["id"] == doc_id for item in graph["nodes"]):
            raise HTTPException(status_code=404, detail="Document node not found")
    rows = store.list_generated_documents(project_id, doc_id)
    if limit is None and offset is None:
        return rows
    effective_limit = 50 if limit is None else limit
    effective_offset = 0 if offset is None else offset
    if effective_limit < 1 or effective_limit > 200:
        raise HTTPException(status_code=422, detail="limit must be between 1 and 200")
    if effective_offset < 0:
        raise HTTPException(status_code=422, detail="offset must be non-negative")
    return {
        "items": rows[effective_offset:effective_offset + effective_limit],
        "total": len(rows),
        "limit": effective_limit,
        "offset": effective_offset,
    }
