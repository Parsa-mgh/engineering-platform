# Synthetic demo pipeline

The `demo-deliverables` workflow artifact contains a JSON report and an Excel workbook
created by the current production `deliverable_generator.generate()` implementation and
the existing presentation-only Excel renderer.

**This artifact is synthetic. It exists only to make generator output inspectable. It is
NOT project data and is NOT evidence about any real drawing.** The script constructs
six artificial instrument tags, two artificial equipment records, and two artificial
line records in code. It intentionally omits the service field on one tag and the
signal_kind field on another so that review behavior is visible.

Every workbook sheet is marked in its first header row with the literal
`DEMO — SYNTHETIC DATA, NOT PROJECT DATA`. The JSON also carries an explicit demo
classification and warning. These outputs must not be used for design, procurement,
construction, commissioning, or project decisions.

The demo writes only beneath `out/`, creates no revision, and does not change
`store.get_changes`. A successful demo run proves only that the current generator and
renderer can produce inspectable output from the supplied synthetic records.

**Real extraction counts and deliverables require the confidential reference PDF fixture
to be configured and fetched through the process documented in
[fixture ingress](fixture_ingress.md).** Synthetic counts must never be represented as
real drawing extraction results.
