# Excel renderer

`core.templates_engine.excel_renderer.render_workbook(model, out_path, template_path=None, sheets=None)`
exports model data to an Excel workbook. sheets=None keeps all 13 standard
worksheets; a supplied list selects only those named worksheets. It is a presentation-only layer: it does not
infer signals, size cables, select hook-ups, or calculate Cause & Effect values.

## Sheets

The generated workbook contains these sheets, in order (unless a subset is requested):

1. Cover
2. Instrument Index
3. IO List
4. Cause & Effect
5. Cable Schedule
6. Hook-up
7. Alarm & Trip
8. Line List
9. Equipment List
10. Document Graph
11. Decisions
12. Revision Log
13. Guide

The Document Graph sheet contains both graph nodes and edges, identified by
`record_type`. Cause & Effect and Alarm & Trip are two views of the supplied
Cause & Effect rows, not separate calculations.

## Model keys

The renderer accepts these keys:

- `instruments`: instrument records
- `signals`: I/O signal records
- `cables`: cable records
- `hookups`: hook-up records
- `cause_effect`: a matrix with a `rows` collection, or a row collection
- `docgraph`: a graph with `nodes` and `edges`
- `lines`: line records
- `equipment`: equipment records
- `decisions`: auditable decision records
- `revisions`: revision records
- `metadata` (optional): key/value fields for the Cover sheet and template context

Records may be dictionaries or model objects exposing `to_dict()`. Values are
copied from the supplied model. Missing or blank values are rendered as
`NEEDS REVIEW`; numeric values remain numeric.

The Decisions sheet reads directly from `model["decisions"]` and preserves
every entry, including repeated decisions also attached to Cause & Effect rows.
It does not flatten or deduplicate row-level decisions. Its columns are
`rule_id`, `scope`, `input`, `output`, `evidence`, and `confidence`. Input and output mappings are serialized as JSON
for display; scope is taken from the decision input's `scope`, `tag`, or
`cause_tag` field.

## Customer template placeholders

When `template_path` is supplied, the renderer loads that workbook and applies
the existing `core.template` placeholder convention:

- `{{KEY}}`: replaced from a top-level scalar model key or optional
  `metadata` entry, using the upper-case key name.
- `{{TAG_ROWS}}`: expands instrument records horizontally from the marker
  cell, matching the existing template engine's behavior.
- `{{SIGNAL_ROWS}}`, `{{CABLE_ROWS}}`, `{{HOOKUP_ROWS}}`,
  `{{CAUSE_EFFECT_ROWS}}`, `{{LINE_ROWS}}`, `{{EQUIPMENT_ROWS}}`,
  `{{DECISION_ROWS}}`, and `{{REVISION_ROWS}}`: optional row markers that
  expand the corresponding supplied collection using its record keys as columns.

Unknown scalar placeholders and missing row values become `NEEDS REVIEW`.
Unrecognized placeholder text is not interpreted as engineering logic.

## Provisional engineering rules

The Guide sheet explicitly identifies all four tables currently marked
`source="assumed"` in `core/config.py`:

- `cause_effect.cause_detection`
- `cause_effect.effect_mapping`
- `cause_effect.sil_mapping`
- `cause_effect.logic_selection`

Their values are provisional. Workbook outputs based on these tables are **not
an execution basis** until the Design Basis confirms them.


## API workbook endpoint

`GET /api/deliverable/workbook?project_id={project_id}&revision_id={revision_id}&doc_id={doc_id}`

The endpoint requires the same Bearer-token or API-key authentication as the
other protected API routes and applies the document-graph rate limit. The
project must belong to the authenticated user, and the revision must belong
to that project. Unknown projects, revisions, or document nodes return `404`.
A document without a mapped renderer sheet returns `400`.

The endpoint extracts available instrument tags from the stored revision PDF,
adapts them through the existing model adapters, gathers the existing
signal/cable/hook-up/Cause & Effect outputs and decisions, and includes the
stored revision history and document graph. Missing source data is not
fabricated: the renderer writes `NEEDS REVIEW` cells. The workbook is generated
in a system temporary directory and removed after the response is streamed;
no generated workbook is written into the repository.

The response content type is
`application/vnd.openxmlformats-officedocument.spreadsheetml.sheet`.
The download filename convention is
`<project>_<doc_code>_r<revision>.xlsx`, with unsafe filename characters
replaced by underscores.

The `RENDER["doc_sheets"]` mapping in `core/config.py` selects the worksheet(s)
for each supported document ID. `render_workbook(..., doc_id=...)` uses this
mapping when `sheets=None`; an explicit `sheets` argument takes precedence.
The workbook API therefore returns only the worksheet(s) configured for the
requested document.


## Generated deliverable API and audit history

`GET /api/deliverable/workbook?project_id={project_id}&revision_id={revision_id}&doc_id={doc_id}`

The workbook endpoint uses the standard authenticated API dependency and the
document-graph per-user rate limit. The project and revision must belong
together and the project must belong to the authenticated user. It renders
the existing model/extractor outputs into a system temporary directory and
streams an XLSX response with content type
`application/vnd.openxmlformats-officedocument.spreadsheetml.sheet`.
The filename convention is
`<project>_<doc_code>_r<revision>.xlsx`; unsafe filename characters are
replaced with underscores. The temporary directory is deleted after the
response is streamed. No generated workbook is written into the repository.

Each successful generation inserts one row into `generated_documents`
before streaming. This is an audit record only: it does not create a revision,
does not change revision status, and does not read or write the revision
`changes` records. Incomplete source data is represented by `NEEDS REVIEW`
cells rather than invented engineering values.

`GET /api/deliverable/history?project_id={project_id}&doc_id={doc_id}`
returns the audit rows for that project/document pair, newest first.

The additive SQLite table has this schema:

| Column | Meaning |
|---|---|
| `id` | Generated-document record UUID, primary key |
| `project_id` | Owning project |
| `revision_id` | Source revision used to build the workbook |
| `doc_id` | Document-graph node ID |
| `filename` | Download filename returned to the client |
| `rule_set_version` | Eight-character SHA-256 fingerprint of the canonical RULES JSON |
| `created_at` | UTC generation timestamp |
| `created_by` | Authenticated user ID that requested generation |

`core.config.rule_set_version()` serializes the complete `RULES` mapping as
canonical JSON (sorted object keys, compact separators, UTF-8), hashes those
bytes with SHA-256, and returns the first eight hexadecimal characters.
This lets the audit history identify which engineering-rule configuration
was active when a workbook was generated. It is a configuration fingerprint,
not a semantic approval or a claim that provisional rules are validated.

The dashboard displays the latest generation timestamp and rule-set
fingerprint for the selected node. The timestamp is shown as returned by the
API. The download link regenerates the workbook because generated files are
temporary and are not retained.

The authoritative doc_id-to-sheets mapping is RENDER[doc_sheets] in
core/config.py. Each supported document ID maps to a list of worksheet names:

| doc_id | worksheets |
|---|---|
| LINE_LIST | Line List |
| EQUIP_LIST | Equipment List |
| INST_INDEX | Instrument Index |
| IO_LIST | IO List |
| CABLE_SCHED | Cable Schedule |
| HOOKUP | Hook-up |
| CE_MATRIX | Cause & Effect |
| ALARM_TRIP | Alarm & Trip |
| LOOP_DWG | Instrument Index, IO List, Cable Schedule |

The API passes the mapped list to render_workbook(..., sheets=...), so each
document deliverable contains only its configured worksheet(s). The UI does
not derive worksheet selection. Since workbook files are intentionally
temporary and are not retained, its download-again action regenerates the
workbook through the API rather than linking to a deleted file.


## DXF drawing renderer

`core.templates_engine.dxf_renderer` exposes two presentation-only entry
points:

- `render_hookup_dxf(hookup, out_path, template_path=None)`
- `render_loop_dxf(instrument, signals, cables, out_path, template_path=None)`

The renderer accepts model objects exposing `to_dict()` or dictionaries.
Drawing geometry is read only from explicit `geometry` collections on the
record, or from `attributes.geometry`, `connections.geometry`, or
`parameters.geometry`. Supported primitives are `line`, `circle`,
`rectangle`, and `text`. The renderer does not infer connections, dimensions,
locations, or other engineering values. Missing required model fields and
missing geometry are annotated as `NEEDS REVIEW` on the `ANNOTATIONS` layer.

The renderer reuses the layer definitions in `core.dxf_writer.LAYERS`, which
are the same layers used by the Scan2CAD DXF writer. It adds no renderer-specific
geometry layers. Coordinates use the Scan2CAD pixel-to-mm scale and Y-axis
inversion. Scale, drawing units, text heights, annotation spacing, grid layout,
origin, and default geometry-layer assignments are configured under
`RENDER["cad"]` in `core/config.py`.

### Drawing document mapping

The authoritative `RENDER["doc_drawings"]` mapping in `core/config.py` is:

| doc_id | drawing type |
|---|---|
| HOOKUP | hookup |
| LOOP_DWG | loop |

Only document IDs present in this mapping are eligible for the drawing
endpoint. The frontend reads the backend capabilities mapping and only offers
the drawing action for supported IDs.

### Drawing API endpoint

`GET /api/deliverable/drawing?project_id={project_id}&revision_id={revision_id}&doc_id={doc_id}&record=true`

The endpoint uses the same authenticated-user dependency, per-user document
graph rate limit, project ownership check, and revision/project association
check as the workbook endpoint. Unknown projects, revisions, or document
nodes return `404`; document IDs without a configured drawing renderer return
`400`.

A successful response streams a DXF file with content type
`application/dxf` and filename
`<project>_<doc_id>_r<revision>.dxf`. The output is generated in a system
temporary directory and that directory is removed after streaming. No drawing
file is written into the repository.

### Generation history and record flag

Both `GET /api/deliverable/workbook` and
`GET /api/deliverable/drawing` accept the optional boolean query parameter
`record`, which defaults to `true`.

- `record=true` inserts one `generated_documents` audit row for the
  generated file. Drawing filenames end in `.dxf`; workbook filenames end
  in `.xlsx`.
- `record=false` generates and streams the file without inserting a history
  row. The frontend uses this mode for its “Download latest” re-download link,
  so downloading again does not create duplicate audit entries.

Neither mode creates or modifies a project revision. Generated files are
temporary; the history stores metadata, not the file bytes.


## DXF customer template contract (Phase 8)

When a template_path is supplied to either DXF renderer, the file must be a
readable DXF containing these reserved block definitions:

- BUBBLE: cloned once per instrument row (for Hook-up rendering, once per
  supplied hook-up/instrument row).
- JB_TERMINAL: cloned once per explicitly supplied junction-box record.
- CABLE_ENTRY: cloned once per supplied cable row.
- TITLE_BLOCK: inserted exactly once as the drawing title block. Its insertion
  point is controlled by title_block_origin_x_mm and
  title_block_origin_y_mm under RENDER[cad]. It is not multiplied per
  instrument, junction box, or cable.

Text entities on layer ANNOTATIONS may use these case-sensitive tokens:

| Placeholder | Model value |
|---|---|
| {{TAG}} | instrument or hook-up tag |
| {{SERVICE}} | service |
| {{CABLE_NO}} | cable number/tag |
| {{CORE_COUNT}} | cable core count |
| {{SIGNAL_KIND}} | signal kind |
| {{LOOP_NO}} | loop number |
| {{PANEL}} | panel |
| {{DOC_NO}} | document number |
| {{REV}} | revision |

Values are copied only from supplied model fields or their attributes,
parameters, and connections mappings. Junction boxes must be supplied
explicitly through junction_box or junction_boxes fields; the renderer does
not infer them by parsing cable endpoint names. Missing or blank values are
replaced with RENDER[cad][placeholder_missing_text] (NEEDS REVIEW).
No {{...}} token is left in the saved drawing. Per-row block definitions are
cloned from the reserved source blocks and inserted into modelspace.

Placement is presentation-only. Clone positions use
RENDER[cad][row_pitch_mm] and col_pitch_mm, from the configured drawing
origin; these pitches position template instances and do not calculate
engineering geometry. With template_path=None, the existing model-geometry
renderer behavior is unchanged.

## DXF template provenance and validation (Phase 9)

`template_fingerprint` is an eight-character SHA-256 fingerprint of
canonical DXF content, not the raw file bytes. It includes the remaining DXF
header variables, layer definitions, and sorted entity type/layer/attribute
content. It ignores volatile DXF header metadata (`$TDCREATE`, `$TDUPDATE`,
`$TDINDWG`, `$TDUSRTIMER`, `$FINGERPRINTGUID`, and `$VERSIONGUID`) and
serialization-only handles/ownership metadata. Therefore identical drawing
content produces the same fingerprint despite different file timestamps or
volatile metadata, while geometry changes produce a different fingerprint.
This is provenance metadata, not a validity score or engineering approval.
The same content-based calculation applies to built-in seed drawings and
customer-uploaded DXF templates, preserving stable project-reference
fingerprints. Workbook generations have no DXF template and store `NULL`.

`generated_documents.template_fingerprint` is nullable and was added with an
additive SQLite migration, so existing audit rows remain valid. New drawing
audit rows carry a non-null fingerprint; workbook audit rows carry `NULL`.

A customer DXF template is valid only when it contains each reserved block
exactly once: `BUBBLE`, `JB_TERMINAL`, `CABLE_ENTRY`, and `TITLE_BLOCK`.
Every `{{...}}` token in `TEXT` or `MTEXT` entities on layer `ANNOTATIONS`
must use one of the case-sensitive placeholders documented in the Phase 8
template contract. This check covers both block definitions and modelspace.
Missing blocks, duplicate reserved names, unreadable DXF files, and unknown
placeholders are reported as validation problems.
Rendering rejects an invalid supplied template before creating the drawing.

### DXF template validation API

`POST /api/deliverable/template/validate` accepts one multipart file field
named `template` containing a `.dxf` file. It uses the standard authenticated
user dependency and the same per-user document-graph rate limit as the other
deliverable endpoints. Uploads are limited to 50 MB. The file is written only
inside a temporary directory and removed before the response; no server path
is accepted from the client and no uploaded template is persisted.

The response is JSON:

- `ok`: `true` only when the template passes all checks.
- `problems`: an array of human-readable validation messages; empty when `ok`
  is `true`.

Invalid DXF content is returned as `200` with `ok: false` and its problems.
Invalid filename/content type and oversized uploads return `400`/`413`.
Unauthenticated requests are rejected by the normal authentication
dependency.


See [Project reference library](reference_library.md) for the optional drawing `reference_id`, project-scoped storage, validation, and template fingerprint flow.
