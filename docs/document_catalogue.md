# Standard document catalogue

The built-in catalogue is a generic industry-standard master list authored by this platform. It is not derived from or populated from any customer file.

## Sections

The catalogue reuses the nine ordered sections in TAXONOMY. Telecom (TEL) is an independent first-class section, not part of Electrical (ELE).

## Status workflow

Project documents move through Not Started, In Progress, Issued For Review, Issued For Design, As-Built, and Cancelled. Seeding is idempotent and preserves existing statuses and notes. No project progress or document counts are fabricated.

## Classification and review

Preparable classes and precedence layers reuse the existing taxonomy semantics. They are inferred metadata, not approval. GEN documents need manual review.

## Extending the catalogue

Edit family specifications in core/config.py only. Use existing section codes and preparable classes from TAXONOMY; precedence comes from TAXONOMY[PRECEDENCE], with its existing manual-input fallback. Do not duplicate taxonomy regexes.
