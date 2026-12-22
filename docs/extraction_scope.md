# Extraction scope decisions

## P&ID extraction boundary

- `effect_tag` is **OUT OF SCOPE** for P&ID extraction. It is a Cause & Effect field and is not present as a P&ID extraction target.
- `effect_tag` remains part of the general Cause & Effect model. It is **not removed** from that model.
- `from_tag` and `to_tag` require connectivity tracing across drawing symbols and lines. They cannot be reliably populated by plain OCR, so their extraction is deferred.
- `size` and `rating` are present on the drawing but are not yet extracted.

## Phase 32 validation boundary

Phase 32 changes only the loop-number quantifier in `EXTRACTION["TAG_PATTERN"]`, from two-to-five digits to two-to-six digits. This is a validation correction for six-digit loop numbers, not an extraction improvement. No claim is made that OCR, vector decoding, or real-document extraction has improved.

The same pre-change pattern is also present independently in `core/isa.py` and `core/vector_tags.py`. Those copies are intentionally unchanged in this phase, as the requested scope permits changing only the authoritative `EXTRACTION["TAG_PATTERN"]` entry. The separate validation paths therefore remain a known follow-up consideration.

## Phase 33 tag-pattern ownership

The authoritative tag pattern is `EXTRACTION["TAG_PATTERN"]` in `core/config.py`. The three validation paths are now unified: `core/config.py`, `core/isa.py`, and `core/vector_tags.py` resolve to the same compiled pattern string.

The four previously known locations were:
- `core/config.py`: authoritative pattern; unchanged in Phase 33.
- `core/isa.py`: now compiles the authoritative configuration value.
- `core/vector_tags.py`: now compiles the authoritative configuration value.
- `scan2cad.py`: frozen and out of scope; its independent copy remains unchanged.

The repository guard test excludes `scan2cad.py` and tests, and fails if another source file introduces a literal copy of the authoritative pattern.
