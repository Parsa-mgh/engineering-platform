import type { ExtractResult, Health, PendingRevision, ProjectCreated, Revision, RevisionChange, RevisionCreated, TagDiff } from "./types";
export const API_BASE = process.env.NEXT_PUBLIC_API_BASE ?? "http://localhost:8000";

function authHeaders(headers?: HeadersInit): Headers {
  const result = new Headers(headers);
  if (typeof window !== "undefined") {
    const token = window.localStorage.getItem("pid_auth_token");
    if (token) result.set("Authorization", "Bearer " + token);
  }
  return result;
}
export function saveAuthToken(token: string): void {
  if (typeof window !== "undefined") window.localStorage.setItem("pid_auth_token", token);
}
export function clearAuthToken(): void {
  if (typeof window !== "undefined") window.localStorage.removeItem("pid_auth_token");
}
function apiUrl(path: string) {
  return API_BASE === "/api" ? path : `${API_BASE}${path}`;
}

export class ApiError extends Error { constructor(message: string, public readonly status: number) { super(message); this.name = "ApiError"; } }
async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try { response = await fetch(apiUrl(path), { ...init, headers: authHeaders(init?.headers) }); }
  catch { throw new Error("ارتباط با API برقرار نشد. وضعیت بک‌اند و آدرس API را بررسی کنید."); }
  if (!response.ok) {
    let message = `درخواست ناموفق بود (HTTP ${response.status})`;
    try {
      const body = await response.json();
      if (typeof body.detail === "string") message = body.detail;
      else if (body.detail) message = JSON.stringify(body.detail);
    } catch { /* Keep HTTP status message. */ }
    throw new ApiError(message, response.status);
  }
  return response.json() as Promise<T>;
}
export function getHealth(): Promise<Health> { return request<Health>("/health", { cache: "no-store" }); }
export function postDiff(oldFile: File, newFile: File): Promise<TagDiff> {
  const form = new FormData(); form.append("old_pdf", oldFile); form.append("new_pdf", newFile);
  return request<TagDiff>("/api/diff", { method: "POST", body: form });
}
export function postExtract(file: File): Promise<ExtractResult> {
  const form = new FormData(); form.append("file", file);
  return request<ExtractResult>("/api/extract", { method: "POST", body: form });
}
export async function postTemplate(templateFile: File, context: Record<string, unknown>): Promise<Blob> {
  const form = new FormData(); form.append("template.xlsx", templateFile); form.append("context", JSON.stringify(context));
  let response: Response;
  try { response = await fetch(apiUrl("/api/template"), { method: "POST", body: form, headers: authHeaders() }); }
  catch { throw new Error("ارتباط با API برقرار نشد. وضعیت بک‌اند و آدرس API را بررسی کنید."); }
  if (!response.ok) {
    let message = `ساخت فایل اکسل ناموفق بود (HTTP ${response.status})`;
    try { const body = await response.json(); if (typeof body.detail === "string") message = body.detail; }
    catch { /* Keep HTTP status message. */ }
    throw new Error(message);
  }
  return response.blob();
}

export async function getDefaultTemplate(): Promise<Blob> {
  let response: Response;
  try { response = await fetch(apiUrl("/api/template/default"), { headers: authHeaders() }); }
  catch { throw new Error("ارتباط با API برقرار نشد. وضعیت بک‌اند و آدرس API را بررسی کنید."); }
  if (!response.ok) {
    let message = `دریافت قالب پیش‌فرض ناموفق بود (HTTP ${response.status})`;
    try { const body = await response.json(); if (typeof body.detail === "string") message = body.detail; }
    catch { /* Keep HTTP status message. */ }
    throw new Error(message);
  }
  return response.blob();
}

export function createProject(name: string): Promise<ProjectCreated> {
  return request<ProjectCreated>("/api/projects", {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ name }),
  });
}
export function createRevision(oldFile: File, newFile: File, projectId: string, rev: string): Promise<RevisionCreated> {
  const form = new FormData();
  form.append("old_pdf", oldFile); form.append("new_pdf", newFile);
  form.append("project_id", projectId); form.append("rev", rev);
  return request<RevisionCreated>("/api/revisions", { method: "POST", body: form });
}
export function getProjectRevisions(projectId: string): Promise<Revision[]> {
  return request<Revision[]>("/api/projects/" + encodeURIComponent(projectId) + "/revisions", { cache: "no-store" });
}
export function getPendingRevisions(): Promise<PendingRevision[]> {
  return request<PendingRevision[]>("/api/revisions/pending", { cache: "no-store" });
}

export function getRevisionChanges(revisionId: string): Promise<RevisionChange[]> {
  return request<RevisionChange[]>("/api/revisions/" + encodeURIComponent(revisionId) + "/changes", { cache: "no-store" });
}

export async function getRevisionOverlay(revisionId: string): Promise<Blob> {
  let response: Response;
  try {
    response = await fetch(apiUrl("/api/revisions/" + encodeURIComponent(revisionId) + "/overlay"), {
      headers: authHeaders(), cache: "no-store",
    });
  } catch {
    throw new Error("ارتباط با API برقرار نشد. وضعیت بک‌اند و آدرس API را بررسی کنید.");
  }
  if (!response.ok) {
    let message = `دریافت تصویر overlay ناموفق بود (HTTP ${response.status})`;
    try {
      const body = await response.json();
      if (typeof body.detail === "string") message = body.detail;
    } catch { /* Keep HTTP status message. */ }
    throw new ApiError(message, response.status);
  }
  return response.blob();
}

export function postRevisionStatus(revisionId: string, action: "approve" | "reject"): Promise<{ revision_id: string; status: string }> {
  return request<{ revision_id: string; status: string }>("/api/revisions/" + encodeURIComponent(revisionId) + "/" + action, { method: "POST" });
}

export interface Project { project_id: string; name: string; created_at: string; revision_count: number; }
export function getProjects(): Promise<Project[]> {
  return request<Project[]>("/api/projects", { cache: "no-store" });
}

export async function login(email: string, password: string): Promise<{ token: string }> {
  const result = await request<{ token: string }>("/api/auth/login", { method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify({email,password}) });
  saveAuthToken(result.token); return result;
}
export function register(email: string, password: string): Promise<{user_id:string;api_key:string}> {
  return request<{user_id:string;api_key:string}>("/api/auth/register", { method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify({email,password}) });
}

export async function postDeliverable(oldFile: File, newFile: File, templateFile: File,
  project: string, revision: string, author: string): Promise<Blob> {
  const form = new FormData();
  form.append("old_pdf", oldFile); form.append("new_pdf", newFile);
  form.append("template", templateFile); form.append("project", project);
  form.append("revision", revision); form.append("author", author);
  let response: Response;
  try { response = await fetch(apiUrl("/api/deliverable"), { method: "POST", body: form, headers: authHeaders() }); }
  catch { throw new Error("ارتباط با API برقرار نشد. وضعیت بک‌اند و آدرس API را بررسی کنید."); }
  if (!response.ok) {
    let message = `ساخت گزارش شرکت ناموفق بود (HTTP ${response.status})`;
    try { const body = await response.json(); if (typeof body.detail === "string") message = body.detail; }
    catch { /* Keep HTTP status message. */ }
    throw new Error(message);
  }
  return response.blob();
}

export function createProjectRevision(projectId: string, newFile: File, rev: string): Promise<RevisionCreated & { compared_to: string }> {
  const form = new FormData();
  form.append("new_pdf", newFile);
  form.append("rev", rev);
  return request<RevisionCreated & { compared_to: string }>(
    "/api/projects/" + encodeURIComponent(projectId) + "/revisions",
    { method: "POST", body: form },
  );
}

export function createProjectBaseline(projectId: string, file: File, rev: string): Promise<{ revision_id: string; rev: string; status: "approved" }> {
  const form = new FormData();
  form.append("pdf", file);
  form.append("rev", rev);
  return request<{ revision_id: string; rev: string; status: "approved" }>(
    "/api/projects/" + encodeURIComponent(projectId) + "/baseline",
    { method: "POST", body: form },
  );
}



async function downloadFile(endpoint: string, projectId: string, revisionId: string, docId: string, record: boolean, fallback: string, errorLabel: string, referenceId?: string): Promise<void> {
  const params = new URLSearchParams({ project_id: projectId, revision_id: revisionId, doc_id: docId, record: String(record) });
  if (referenceId) params.set("reference_id", referenceId);
  let response: Response;
  try { response = await fetch(apiUrl(endpoint + "?" + params.toString()), { headers: authHeaders(), cache: "no-store" }); }
  catch { throw new Error("ارتباط با API برقرار نشد. وضعیت بک‌اند و آدرس API را بررسی کنید."); }
  if (!response.ok) {
    let message = errorLabel + " (HTTP " + response.status + ")";
    try { const body = await response.json(); if (typeof body.detail === "string") message = body.detail; } catch { /* Keep HTTP status message. */ }
    throw new ApiError(message, response.status);
  }
  const blob = await response.blob();
  const disposition = response.headers.get("content-disposition") || "";
  const filename = disposition.match(/filename="?([^";]+)"?/i)?.[1] || fallback;
  const objectUrl = URL.createObjectURL(blob);
  const anchor = document.createElement("a"); anchor.href = objectUrl; anchor.download = filename;
  document.body.appendChild(anchor); anchor.click(); anchor.remove(); URL.revokeObjectURL(objectUrl);
}

export function downloadWorkbook(projectId: string, revisionId: string, docId: string, record = true): Promise<void> {
  return downloadFile("/api/deliverable/workbook", projectId, revisionId, docId, record, "engineering_deliverable.xlsx", "ساخت فایل اکسل ناموفق بود");
}

export function downloadDrawing(projectId: string, revisionId: string, docId: string, record = true, referenceId?: string): Promise<void> {
  return downloadFile("/api/deliverable/drawing", projectId, revisionId, docId, record, "engineering_drawing.dxf", "ساخت فایل نقشه ناموفق بود", referenceId);
}

export interface ProjectReference {
  id: string; project_id: string; kind: "dxf_template" | "standard" | "design_basis" | "other";
  filename: string; fingerprint: string; size_bytes: number; created_at: string; created_by: string;
}
export function getProjectReferences(projectId: string): Promise<ProjectReference[]> {
  return request<ProjectReference[]>("/api/projects/" + encodeURIComponent(projectId) + "/references", { cache: "no-store" });
}
export function uploadProjectReference(projectId: string, file: File, kind: ProjectReference["kind"]): Promise<ProjectReference> {
  const form = new FormData(); form.append("file", file); form.append("kind", kind);
  return request<ProjectReference>("/api/projects/" + encodeURIComponent(projectId) + "/references", { method: "POST", body: form });
}


export interface GeneratedDocument {
  id: string;
  project_id: string;
  revision_id: string;
  doc_id: string;
  filename: string;
  rule_set_version: string;
  created_at: string;
  created_by: string;
}

export function getDeliverableHistory(projectId: string, docId: string): Promise<GeneratedDocument[]> {
  const params = new URLSearchParams({ project_id: projectId, doc_id: docId });
  return request<GeneratedDocument[]>("/api/deliverable/history?" + params.toString(), { cache: "no-store" });
}
