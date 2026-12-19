# Hard-baseline diagnostics

Run the diagnostic script against the generated hard baseline:

```bash
python -c "from tests.make_synthetic_pid import make_hard_pid; make_hard_pid('samples/generated/hard_150dpi.pdf')"
python scripts/diagnose_hard.py --input samples/generated/hard_150dpi.pdf --dpi 150 --out /tmp/hard-bubble-diagnostics
```

The output directory must be outside the repository. The script calls the existing
`preprocess`, `detect_bubbles`, `OcrEngine.prepare_tag_crop`, and
`OcrEngine.read_tag` functions. It does not replace or tune those functions.

## Output files

- `diagnostics.json`: one record per Hough candidate, including its center,
  radius and radius bucket, crop dimensions, measured glyph height, effective
  glyph height after the existing crop-upscale factor, OCR result, parser result,
  diagnostic checks, and rejection reason.
- `effective_height_histogram.json`: counts of effective glyph heights.
- `radius_bucket_counts.json`: candidate counts grouped into five-pixel radius
  buckets (for example, `6-10px`).

Each candidate's `diagnostic_checks` records whether a crop exists, dark glyph
rows were measured, the effective glyph height reaches the configured OCR crop
target, OCR returned text, and `parse_tag` accepted the text. The effective
height target comparison is observational only, not a new pipeline gate.
`passed_pipeline` reflects successful tag parsing. The rejection reason
identifies the first failed stage in the diagnostic sequence.

## Upscale target

The report records both the configured 300-DPI crop-height target and the
DPI-scaled target actually used by `OcrEngine.prepare_tag_crop`. With the
current 80-pixel reference target at 150 DPI, the scaled target is 40.0 px.
This is the crop-height target used to calculate the existing enlargement
factor, not a claim that every glyph itself becomes exactly 40 px high.

## Review rule

These reports are evidence, not tuning instructions. **Do not change any
threshold, radius range, Hough parameter, OCR setting, or pipeline behaviour
until the hard-baseline candidate records and histograms have been reviewed.**


## CI jobs and log summary

CI separates the fast hard-baseline diagnostic from the longer calibration
measurements:

- **`diagnostics`** prepares only the generated 150-DPI hard-baseline sample,
  runs `scripts/diagnose_hard.py --no-calibration`, prints the
  `format_summary()` output directly to stdout, and uploads the
  `hard-bubble-diagnostics` artifact. This is the job to read when you need
  the candidate count, radius buckets, effective glyph-height histogram,
  applied upscale target, the closest candidate and first rejecting filter
  for each of the six expected tags, and the final `RECALL n/6` line.
- **`measure`** remains the slower, non-blocking calibration sweep for the
  synthetic, ibiblio, and Wikimedia samples. It no longer owns or uploads the
  hard-baseline diagnostics artifact.

Both jobs are non-blocking. The hard-baseline summary is available in the
`diagnostics` job log under **Run hard-baseline diagnostics**, rather than
waiting for the calibration sweep in `measure`. The artifact contains the
JSON diagnostics and histogram files for later inspection.

The summary is observational evidence only. It does not change or gate the OCR
pipeline, and it is not permission to tune thresholds before reviewing the
candidate records.


## OCR evidence and input image metadata

Each candidate in `diagnostics.json` now includes:

- `raw_ocr_text`: the exact string returned by the existing
  `OcrEngine.read_tag` call, without diagnostic normalization.
- `ocr_confidence`: the confidence value returned by the active OCR backend,
  or `null` when no OCR result was produced.
- `upscale_factor`: measured effective glyph height divided by native glyph
  height (1.0 when no glyph height could be measured).
- `crop_saved`: repository-relative-to-output path of the candidate PNG,
  such as `crops/candidate_001.png`. All crops are written beneath the
  external `--out` directory.
- `parse_tag_reason`: parser-derived diagnostic classification. `no match`
  means the existing `parse_tag` returned no parsed tag; for a parsed result,
  `wrong letters` or `wrong digits` identifies the mismatch against the
  closest expected hard-baseline tag. `null` means the letters and digits
  match an expected tag.

The top-level `input_image` object records `width_px`, `height_px`,
`dpi_if_known`, and `configured_minimum_dpi`. The latter reports the
340-DPI documented input floor from `core/config.py`; it is informational
only and does not reject or alter the image-processing pipeline.

The CI summary retains its existing sections and `RECALL n/6` line, then
prints one `TAG: raw_ocr_text=...` line per expected hard tag and the input
image dimensions/DPI metadata. Use the raw text and saved crops together to
distinguish OCR recognition errors from parser-format rejection.
