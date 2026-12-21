# Vector tag decoder

The decoder reads vector paths from PDF pages, detects near-square bubble outlines, assigns small stroke glyphs by bounding-box centre, groups rows, and classifies from segment count, aspect ratio, closure, and horizontal, vertical, and diagonal stroke placement. Unknown glyphs and invalid tags go to needs_review rather than being guessed.

Row 0 and row 1 use disjoint vocabularies: row 0 is the letter table; row 1 is the digit table, including the specified P/C prefix glyph forms. Cluster IDs are not used.

The CI CLI writes JSON and a two-sheet XLSX report under out/. Review findings are report-only and do not fail CI.

Out of scope: DXF/CAD drawing generation.
