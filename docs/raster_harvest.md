# Raster harvest report

The raster harvest is a **measurement-only diagnostic**. Its JSON output is not an input to the extraction bridge, engineering rules, deliverable generator, or any production endpoint.

## Coverage and provenance

The harvester accepts PDF files or directories and visits every page in every discovered PDF. Page indices are zero-based; each page records its document page count. Every retained candidate is grouped by document, page, category, and normalised text. Its `observations` array retains every occurrence, including repeated matches in one tile.

Each observation records the document name, zero-based page index, tile number, zero-based tile row and column, OCR pass, exact matched OCR string, complete raw OCR line, and candidate bounding box in PDF page coordinates (points). The box is obtained by translating the TSV word boxes from tile pixels through the configured render DPI and adding the tile's page-space origin.

OCR confidence filtering is not used to discard candidate evidence. Discovery runs against raw OCR lines; confidence-filtered text remains diagnostic metadata only.

## Candidate states

- `valid`: the normalised candidate matches the configured authoritative validation pattern **and** has the required independent confirmation.
- `rejected`: the candidate was discovered in raw OCR but fails its authoritative validation pattern.
- `needs_review`: the candidate matches its authoritative validation pattern but does not have the required independent confirmation.

**Pattern match is not semantic truth.** In particular, `valid` means only that a string conforms to the configured pattern. It does not prove that the string is an instrument tag, a real equipment identifier, or an engineering value. `PID-0110` is a positive false-positive example for semantic interpretation: it matches the authoritative `EXTRACTION["TAG_PATTERN"]` (letters=`PID`, loop=`0110`) even though it is a drawing/document identifier, not an instrument tag. The report therefore describes pattern conformance, never semantic validation.

## Normalisation and independent evidence

Normalisation uppercases text and collapses whitespace. It does not round numbers, remove decimal places, or otherwise merge different numeric values. Thus `17.4 bar` and `17.45 bar` remain separate candidates and neither is selected as the winner.

For numeric identifier/value categories (tags, line numbers, sizes, setpoints, and equipment identifiers), at least two observations with identical normalised text are required for confirmation. Two observations are independent only when they originate from different tiles **OR** different OCR passes. Repeated matches in the same tile during the same OCR pass are not independent. Every occurrence remains in the observation list even when it does not add independent evidence.

## Noise rate and counts

For every document/page/category and every document/category total, the report includes integer counts for `all`, `valid`, `rejected`, and `needs_review`.

The report defines noise rate as:

`NoiseRate = RejectedCandidates / AllCandidates * 100`

Both the numerator (rejected candidates) and denominator (all deduplicated candidates) are emitted as integers beside the percentage. An empty category has a noise rate of 0.00% with numerator 0 and denominator 0.

## CI artifact

The CI log prints one compact summary row per document/page/category. The full report is written to `out/raster_harvest.json` and uploaded as the `raster-harvest` artifact. If no PDF fixture is available, the report explicitly says `fixture_absent`; zero measured candidates must not be interpreted as measured zero OCR output.
