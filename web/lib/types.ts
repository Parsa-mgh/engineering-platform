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
export interface FreeText { text: string; kind: string; bbox: number[]; }\nexport interface ExtractResult { tags: Tag[]; tag_count: number; free_text: FreeText[]; }
