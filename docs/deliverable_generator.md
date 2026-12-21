# Deliverable generation

## Scope

Generation is driven by the built-in catalogue. Only the family codes in
`GENERATION["DELIVERABLE_FAMILIES"]` are advertised by
`GET /api/deliverable/supported`. The current phase supports:

| Section | Family | Catalogue code | Required extracted inputs |
|---|---|---:|---|
| INS | Instrument Index | INS-002 | tag, type, service |
| INS | IO List | INS-003 | tag, signal_kind |
| INS | Instrument Cable Schedule | INS-004 | tag, signal_kind, from_tag, to_tag |
| INS | Cause & Effect | INS-005 | cause_tag, effect_tag |
| INS | Alarm & Trip Set Point List | INS-006 | tag, alarm_type, setpoint |
| INS | Loop Sketch | INS-007 | tag, type |
| INS | Instrument Hook-Up | INS-008 | tag, type, service |
| FG | F&G Cause & Effect | FG-002 | cause_tag, effect_tag |
| FG | F&G IO List | FG-003 | tag, signal_kind |
| FG | F&G Cable Schedule | FG-005 | tag, signal_kind, from_tag, to_tag |
| TEL | Telecom Cable Schedule | TEL-008 | tag, signal_kind, from_tag, to_tag |
| TEL | Telecom Load List | TEL-007 | tag, load |
| TEL | Telecom Device List | TEL-010 | tag, type |
| ELE | Load List | ELE-006 | tag, load |
| ELE | Cable Schedule | ELE-007 | tag, from_tag, to_tag, cable_type, size |
| ELE | Motor List | ELE-009 | tag, power_kw, voltage |
| PROC | MTO | PROC-002 | item, quantity, unit |
| PROC | Valve List | PROC-004 | tag, type, size, rating |
| PROC | Line List | PROC-005 | tag, service, size, from_equipment, to_equipment |
| PROC | Equipment List | PROC-006 | tag, type, service |

The catalogue's remaining families are not generatable in this phase. They include
all other layout/drawing families, document-control and project-management
documents, HVAC and Civil deliverables, Telecom layouts and drum allocation,
Electrical single-line/panel/lighting/earthing and other unlisted schedules,
Instrument junction-box/device/drum/MTO deliverables, F&G layouts/device/MTO/drum
deliverables, PID source diagrams, and procurement bulk material/MR families.

## Required-input and review contract

The matrix above is the exact minimum required-input matrix, maintained in
`core/config.py`. Optional fields are retained only when extraction supplies them.
Every emitted row has a `source` field containing the source tag(s) or source item
identifiers. A missing required value is set to `NEEDS REVIEW`; the row remains in
the output and contributes one to the `needs_review` count. The per-sheet row cap
is configured by `GENERATION["MAX_ROWS_PER_SHEET"]`; truncated output is called
out in `notes`.

No loop numbers, cable sizes, set points, lengths, loads, or quantities are
invented. For example, cable core/type selection may be derived by the existing
cable calculator, but a cable size remains blank/review-required without an
extracted length. A blank source collection produces no synthetic placeholder rows.

## Existing engineering rules

The generator calls the existing `signal_inference`, `cable_calculator`,
`cause_effect_engine`, and hook-up selector modules. Their rules are not copied
into the generator. Cause/effect mappings and logic marked provisional by the
existing rule engine must be confirmed against the approved design basis.

## API and revision behavior

- `GET /api/deliverable/supported` lists the catalogue family codes with generators.
- `POST /api/projects/{project_id}/deliverables/generate` returns generated rows
  and review metadata for one family.
- `POST /api/projects/{project_id}/deliverables/generate-workbook` returns one
  workbook with one sheet per requested family.

Generation extracts the selected revision's stored PDF and renders the already
generated rows. It does not create a revision, modify revision metadata, or change
`store.get_changes`. The Excel renderer only writes supplied columns and rows;
it does not infer, classify, or calculate engineering values.
