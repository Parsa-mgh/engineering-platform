# Raster text harvest (measurement only)

## What was measured

A local inspection of page 0 of
`1902-05-ED-PR-PID-0110-B0.pdf` found only 16 native text-layer words: grid
numbers 1–16 in ArialMT at approximately 19.8 pt. The engineering annotations
are primarily vector strokes, so PyMuPDF `get_text()` does not expose useful
engineering text for this sheet.

A separate tiled raster render at 300 DPI (3 rows × 2 columns) followed by
Tesseract with page segmentation mode 11 produced readable candidates, including
instrument/tag text (for example `FV-050069`, `PIC 050069`, `LSHH`),
line identifiers (for example `05-93L-1 1/2"-Is`, `05-83C-3"`), equipment
(`C-501`, `V-501`, `F-501`), sizes (`3/4"`, `3"`, `8"`), setpoints
(`8.27 bar (265 PSIG)`, `27.93 bar (405 PSIG)`), and text links
(`FROM ...`, `TO RELIEF HDR`, `LOCATE NEAR FV-050069`).

The observed loop identifiers in this document use **six digits** (for example
`050069`), not five. This is recorded as evidence only. Existing tag patterns
and regexes are deliberately unchanged in this phase.

## Implementation

`core/raster_text.py` divides each PDF page into a configured tile grid, renders
each tile at the configured DPI, checks the rendered image against Pillow's
decompression-bomb safeguards, and invokes the Tesseract executable using
`subprocess` (not pytesseract). Each tile record includes page, tile number,
page-coordinate rectangle, raw OCR text, confidence-filtered text, and word
confidence values.

All numeric controls and candidate patterns are additive entries in
`RASTER_TEXT` in `core/config.py`: grid rows/columns, DPI, PSM, minimum
confidence, maximum tile count, image pixel ceiling, and the candidate patterns.

`scripts/harvest_raster_text.py` reports candidate strings only, grouped into
tags, line numbers, sizes, setpoints, equipment, and FROM/TO links. Each
candidate retains its raw string, page, and tile. It writes
`out/raster_text.json`, exits successfully when the fixture is absent, and
records zero candidates rather than inventing evidence. A measurement error is
also reported as data and does not become an extraction behavior gate.

## Deliberate non-goals

**This phase measures only.** It does not modify the existing extractor, vector
decoder, generator, tag regex, or any review thresholds. Candidate text is not
promoted into structured extraction records and does not affect deliverables.
Wiring validated raster candidates into `extraction_bridge` is a separate,
evidence-backed phase, with its own validation and tests.
