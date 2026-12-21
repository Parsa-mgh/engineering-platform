# Project document register

The document register is project-scoped data supplied by uploading the project's document-title XLSX at runtime. It is not stored in source control and is never populated from hardcoded project counts.

Each upload replaces that project's previous register atomically. Titles are classified through the shared taxonomy engine; discipline assignment and preparability are **inferred from title text**, not official document codes. Telecom (TEL) is a first-class section, separate from Electrical (ELE). GEN rows need manual review.

The workbook's Document Register sheet presents section totals and title families from already-classified rows. An empty register produces an explicit no-upload note rather than fabricated counts.
