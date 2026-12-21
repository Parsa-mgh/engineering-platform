# Extraction-to-generator contract audit

This phase measures the current contract. It does not reconcile fields, edit configuration,
change extraction, or alter deliverable generation.

## Extractor field matrix

`scripts/audit_contract.py` probes the record-building functions in
`core/extraction_bridge.py` to discover the fields emitted for tag, line, and equipment
records. It compares those emitted names with every field in
`GENERATION["REQUIRED_INPUTS"]`, using the source collections consumed by each generator.

- **yes**: the extractor emits the required field under the same name.
- **no**: no emitted field satisfies the required input.
- **emitted-under-a-different-name**: the generator already accepts an alias for a field
  and that alternate name is emitted by the extractor.

The matrix describes field availability at the extractor-to-generator boundary. It does
not claim that an optional field is populated on every real record. For example, a tag
record can contain `service` only when readable native text supports it.

## Synthetic demo counts

The report runs the unchanged production generator against the same synthetic dictionary
used by `scripts/run_demo_pipeline.py`. For each supported family it records:

- `rows`: generated row count.
- `needs_review`: the generator's existing review count.
- `missing_fields`: counts of required output fields that remain empty or carry the
  configured `NEEDS REVIEW` marker.
- `review_without_missing_required_fields`: review rows attributable to an existing
  rule-engine flag rather than an empty required field.

The JSON summary aggregates row, review, and missing-field counts. These figures describe
only the synthetic demonstration, not any real P&ID or project extraction.

## Output and safety posture

Run `python scripts/audit_contract.py`. The report is written to
`out/contract_audit.json`; the compact matrix and family table are printed to stdout.
The script is diagnostic-only and returns exit code 0 even if it cannot complete a
measurement. It writes no files outside `out/`, does not mutate `GENERATION` or
`EXTRACTION`, creates no revision, and does not change `store.get_changes`.

This phase deliberately changes nothing in the extractor or generator. Any reconciliation
of field names or changes intended to reduce `needs_review` must be a separate,
evidence-backed phase with its own scope and tests.
