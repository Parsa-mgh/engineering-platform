# Standard document catalogue

The built-in catalogue is a generic industry-standard master list authored by this platform. It is not derived from, parsed from, or populated using any customer file.

## Sections and Telecom

The catalogue reuses the nine ordered sections in TAXONOMY. Telecom (TEL) is an independent first-class section and is not nested under Electrical (ELE).

## Status workflow

Each seeded project document starts at Not Started. Supported statuses are Not Started, In Progress, Issued For Review, Issued For Design, As-Built, and Cancelled. Seeding is idempotent and preserves existing status and notes.

## Classification and review

Preparable class and precedence layer are inferred from the platform's existing taxonomy semantics. They are guidance, not approval. GEN documents require manual review.

## Extending the catalogue

Add or edit family specifications in core/config.py only. Use existing section codes, preparable classes, and precedence layers from TAXONOMY. The document catalogue module contains only pure accessors and instantiation helpers; do not duplicate taxonomy rules.

## Relationship to uploaded registers

The catalogue-backed project document register is stored separately from the upload-based title register. Seeding adds standard families to a project; uploading titles to the existing register remains an independent workflow and its API contract is unchanged.
