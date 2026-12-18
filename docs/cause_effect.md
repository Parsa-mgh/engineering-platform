# Cause & Effect engine

The deterministic engine converts instrument causes and related equipment data into a traceable Cause & Effect matrix. Each row retains its own rule decisions and confidence evidence; the returned decision list is the duplicate-free flattened union of those row decisions.

## Rules

| Rule | Purpose | Behavior |
|---|---|---|
| CE-001 | Cause detection | Configured PSH/PSL/LSH/LSL/TSH/TSL/FAL/LAH/LAL instrument types produce alarm causes; ESD/SIS subsystem instruments produce trip causes. |
| CE-002 | Effect detection | Resolves an effect from related equipment type, then subsystem mapping. Supported effects are close valve, stop pump, open valve, start, and alarm only. |
| CE-003 | SIL assignment | Uses configured tag-prefix mapping and validates the level against configured SIL bounds. Insufficient data returns null with confidence 0.0. |
| CE-004 | Logic selection | Selects OR, AND, or 2oo3 using configured cause-count thresholds for each effect. |
| CE-005 | Unknown effect | An unmapped effect is UNKNOWN, requires review, and has confidence 0.0. |

Every rule decision includes the evidence phrase `provisional value from RULES` when it relies on the configured cause, effect, SIL, or logic tables. The corresponding configuration tables are marked `source="assumed"`.

## Matrix schema

- `CauseEffectMatrix`: `rows: CauseEffectRow[]`, `generated_from: string[]`.
- `CauseEffectRow`: `cause_tag`, `cause_type` (alarm/trip), `effect`, `logic` (AND/OR/2oo3), `sil` (integer or null), `needs_review`, and `decisions: Decision[]`.
- Both models implement `to_dict()` and `from_dict()`. Each row owns its decisions; the engine's returned `list[Decision]` is their flattened union with exact duplicates removed.

**Engineering basis:** RULES values are provisional until confirmed against the project Design Basis and applicable Cause & Effect / SIS philosophy. They are not approved trip logic, cause-and-effect assignments, or SIL determinations.
