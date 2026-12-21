# Extraction Bridge

The extraction bridge converts a stored revision PDF into the plain dictionary consumed by
`core.deliverable_generator.generate()`. It is read-only with respect to the database.

## Source kinds

- **Vector:** the bridge first reuses Phase 21's `core.vector_tags.extract_tags` glyph decoder.
  When it yields no usable tags, the existing `scan2cad.run` path may read native PDF text
  through `core.vector_text`. No glyph decoder is duplicated in this bridge.
- **Raster:** the bridge delegates to the existing `scan2cad.run` OCR path. It does not add
  another OCR engine.
- **None:** a document with neither a native text layer nor embedded raster content produces
  empty tag, line, and equipment lists and an explanatory note.

## What is read

A tag is accepted only when it matches the configured ISA-style tag pattern and configured
length bounds. Its instrument type comes from the tag's ISA letters, its unit is included only
when a numeric unit prefix is present, and `signal_kind` is obtained from the existing
`signal_inference` rule. Each tag includes its source page. Service is attached only when a
configured service keyword occurs on the same native text line as the tag. Line and equipment
records are extracted only from native PDF text matching configured patterns and prefixes.

Fields that are not present in the drawing remain absent. In particular, loop numbers are not
invented, and the bridge does not calculate cable sizes or set points.

## NEEDS REVIEW contract

The bridge does not fill missing engineering fields. It passes only observed or rule-derived
values to the Phase 25 generator. The generator marks missing required fields as `NEEDS REVIEW`
and counts affected rows. OCR/vector extraction limitations are included in `notes`; they are
not silently converted into engineering assumptions.

## Revision and database behavior

`extract_from_pdf(path)` is a file-reading operation. `extract_for_revision(project_id,
revision_id)` resolves the stored PDF using the existing store layer, verifies that the
revision belongs to the project, and calls the same extractor. Neither function writes to the
database, creates a revision, nor changes `store.get_changes`.
