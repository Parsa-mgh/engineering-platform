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


## CI log summary

The hard-baseline diagnostic script prints a compact plain-text summary to
stdout after writing its JSON reports. In GitHub Actions, read it in the
`measure` job log under **Run calibration and diagnostics**. The output shows
the total Hough candidates and radius-bucket counts, a five-pixel effective
glyph-height histogram, and the DPI-scaled OCR upscale target actually used.
It then lists the closest candidate for each of the six expected hard-baseline
tags, including radius, measured glyph height, effective height, and the first
diagnostic stage that rejected it. The final `RECALL n/6` line counts expected
tags that were successfully parsed. A missing candidate or low recall is
diagnostic evidence only; it does not change or gate the OCR pipeline.


## CI log summary

After writing the JSON reports, `diagnose_hard.py` prints the compact
plain-text summary returned by `format_summary(report)` to stdout. In GitHub
Actions, find it in the `measure` job under **Run calibration and diagnostics**.
The candidate count is the total Hough detections; radius buckets show their
size distribution. The effective glyph-height histogram groups measured,
upscaled glyph heights into five-pixel ranges. The upscale value is the
DPI-scaled crop-height target used by the existing OCR preprocessing, not a
new threshold. Each expected tag lists its closest candidate's radius,
native glyph height, effective height, and first rejection stage. The final
`RECALL n/6` line counts exact expected tags accepted by the existing parser.
