import type { ExtractResult, Health, TagDiff } from "./types";
export const API_BASE = process.env.NEXT_PUBLIC_API_BASE ?? "http://localhost:8000";

function apiUrl(path: string) {
  return API_BASE === "/api" ? path : `${API_BASE}${path}`;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try { response = await fetch(apiUrl(path), init); }
  catch { throw new Error("ارتباط با API برقرار نشد. وضعیت بک‌اند و آدرس API را بررسی کنید."); }
  if (!response.ok) {
    let message = `درخواست ناموفق بود (HTTP ${response.status})`;
    try {
      const body = await response.json();
      if (typeof body.detail === "string") message = body.detail;
      else if (body.detail) message = JSON.stringify(body.detail);
    } catch { /* Keep HTTP status message. */ }
    throw new Error(message);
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
  try { response = await fetch(apiUrl("/api/template"), { method: "POST", body: form }); }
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
  try { response = await fetch(apiUrl("/api/template/default")); }
  catch { throw new Error("ارتباط با API برقرار نشد. وضعیت بک‌اند و آدرس API را بررسی کنید."); }
  if (!response.ok) {
    let message = `دریافت قالب پیش‌فرض ناموفق بود (HTTP ${response.status})`;
    try { const body = await response.json(); if (typeof body.detail === "string") message = body.detail; }
    catch { /* Keep HTTP status message. */ }
    throw new Error(message);
  }
  return response.blob();
}
