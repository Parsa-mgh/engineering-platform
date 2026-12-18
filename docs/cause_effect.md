# Cause & Effect engine

The deterministic engine converts instrument causes and related equipment data into a traceable Cause & Effect matrix. Each row retains rule decisions and confidence evidence.

## Rules

| Rule | Purpose | Behavior |
|---|---|---|
| CE-001 | Cause detection | Configured pressure/level/temperature/flow alarm tags produce alarm causes; ESD/SIS subsystem records produce trip causes. |
| CE-002 | Effect detection | Resolves an effect from related equipment type, then subsystem mapping. Supported outputs are close valve, stop pump, open valve, start, and alarm only. |
| CE-003 | SIL assignment | Uses configured tag-prefix mapping and validates the configured level against the SIL range. Insufficient data returns null with confidence 0.0. |
| CE-004 | Logic selection | Selects OR, AND, or 2oo3 from the configured cause-count thresholds for each effect. |
| CE-005 | Unknown effect | Unmapped effects become UNKNOWN, require review, and have confidence 0.0. |

All configurable tables carry `source="assumed"`; the source is copied into the relevant Decision evidence.

## Matrix schema

- `CauseEffectMatrix`: `rows: CauseEffectRow[]`, `generated_from: string[]`.
- `CauseEffectRow`: `cause_tag`, `cause_type` (alarm/trip), `effect`, `logic` (AND/OR/2oo3), `sil` (integer or null), `needs_review`, and `decisions: Decision[]`.
- Both models provide `to_dict()` and `from_dict()`; each row's decisions preserve rule IDs, inputs, outputs, evidence, and confidence.

**Engineering basis:** RULES values are provisional assumptions until confirmed against the project Design Basis and applicable Cause & Effect / SIS philosophy. They must not be treated as approved trip logic or SIL assignments.
