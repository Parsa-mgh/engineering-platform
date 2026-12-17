export interface Health { status: string; version: string; }
export interface Tag {
  tag?: string; text?: string; variable?: string; io_type?: string; unit?: string;
  loop?: string; suffix?: string; page?: number | string;
  bbox?: number[] | Record<string, unknown> | null;
  [key: string]: unknown;
}
export type ChangedField = [unknown, unknown];
export interface ModifiedTag { tag: string; changes: Record<string, ChangedField>; }
export interface DiffSummary { added: number; removed: number; modified: number; total_changes: number; }
export interface TagDiff { summary: DiffSummary; added: Tag[]; removed: Tag[]; modified: ModifiedTag[]; }
export interface FreeText { text: string; kind: string; bbox: number[]; }
export interface ExtractResult { tags: Tag[]; tag_count: number; free_text: FreeText[]; }

export interface ProjectCreated { project_id: string; }
export interface Revision {
  id: string; project_id: string; project_name: string; rev: string;
  pdf_sha256: string; status: "draft" | "pending" | "approved" | "rejected";
  created_at: string;
  compared_to?: string | null;
  compared_to_rev?: string | null;
  decided_by?: string | null;
  decided_at?: string | null;
  decided_by_email?: string | null;
}
export interface RevisionCreated { revision_id: string; summary: DiffSummary; status: "pending"; }
export interface RevisionChange {
  id: number; revision_id: string; tag: string; change_type: string;
  field: string; old_value: string | null; new_value: string | null;
}

export interface Project { project_id: string; name: string; created_at: string; revision_count: number; }

export interface PendingRevision {
  id: string;
  project_id: string;
  project_name: string;
  rev: string;
  created_at: string;
  change_count: number;
}
