# Excel renderer

`core.templates_engine.excel_renderer.render_workbook(model, out_path, template_path=None)`
exports model data to an Excel workbook. It is a presentation-only layer: it does not
infer signals, size cables, select hook-ups, or calculate Cause & Effect values.

## Sheets

The generated workbook contains these sheets, in order:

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
