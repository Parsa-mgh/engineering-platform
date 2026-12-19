# Project reference library

The project reference library stores project-scoped source files outside the repository. It is intended for customer DXF templates, standards, Design Basis documents, and other controlled reference material.

## Storage and schema

Files are stored under:

`PID_STORAGE_DIR/projects/<project_id>/references/<reference_id>_<filename>`

`PID_STORAGE_DIR` defaults to the user's external application-data directory when unset. The storage helper rejects a root located inside the repository tree. Project IDs are validated path components and uploaded filenames are reduced to their basename before storage.

The additive SQLite table `project_references` contains:

| Column | Meaning |
|---|---|
| `id` | Reference UUID, primary key |
| `project_id` | Owning project, foreign key to projects |
| `kind` | One of `dxf_template`, `standard`, `design_basis`, `other` |
| `filename` | Original basename used for download/display |
| `fingerprint` | First eight hexadecimal characters of SHA-256 over the stored bytes |
| `size_bytes` | Stored file size |
| `created_at` | UTC creation timestamp |
| `created_by` | Authenticated user ID |

## Endpoints

All endpoints require the standard Bearer-token or API-key authentication, apply the per-user document-graph rate limit, and enforce project ownership. A project not owned by the caller is reported as not found.

- `POST /api/projects/{id}/references`: multipart fields `file` and `kind`; maximum upload size is 50 MB. Returns metadata only. DXF-template references must have a `.dxf` filename.
- `GET /api/projects/{id}/references`: lists metadata only; file bytes and server paths are never returned.
- `GET /api/projects/{id}/references/{ref_id}/download`: streams the stored file.
- `DELETE /api/projects/{id}/references/{ref_id}`: deletes the metadata row and corresponding file.

## Drawing generation flow

The drawing endpoint accepts an optional `reference_id` query parameter:

`GET /api/deliverable/drawing?project_id=...&revision_id=...&doc_id=...&reference_id=...`

When omitted, the renderer uses the existing built-in DXF seed and records its canonical default-template fingerprint. When supplied, the API resolves the reference only within the requested project, requires kind `dxf_template`, verifies the file exists, runs `validate_template()`, and returns HTTP 400 with a `problems` list if the reference is unknown, has the wrong kind, or fails validation. The selected file is passed as `template_path` to the configured drawing renderer. The generated-document audit row stores the fingerprint calculated from those exact stored bytes. No client-supplied filesystem path is accepted.

The Document Graph UI lists the selected project's references, uploads DXF templates, and passes the selected reference ID when generating a drawing. It does not calculate fingerprints or inspect template content.
