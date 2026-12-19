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


## Crop geometry and context evidence (Phase 17)

Each candidate record adds source-image pixel geometry:

- `crop_box`: actual image-clipped `[x0, y0, x1, y1]` crop bounds.
- `bubble_center` and `bubble_radius`: the Hough-detected bubble geometry.
- `crop_center_offset_px`: Euclidean distance from the actual crop-box centre
  to the detected bubble centre. A nonzero value can occur when clipping shifts
  the crop at an image edge.
- `crop_padding_px`: existing OCR white-border padding in native pixels,
  calculated with the configured `ocr_padding_factor`.
- `image_size`: source image `[width, height]`; `crop_clipped` indicates
  whether the intended, unclipped crop extended beyond those bounds.
- `ocr_text_padded`: diagnostic-only OCR read of the same crop after adding
  one additional border whose width equals the existing configured padding.
  The normal OCR path and its configured padding remain unchanged.
- `ocr_text_binary` is present when the existing Otsu/binarized crop variant
  is available. It records a separate read of that variant and does not change
  the production variant-selection order.

The summary reports `CROP_GEOMETRY: max_offset=... clipped=...` across the
six selected hard-tag matches. It also groups identical raw OCR strings as
`DUPLICATE_OCR_TEXT` lines. These are evidence for reviewing whether crop
placement or neighbouring context may explain OCR output; duplicate strings
alone do not prove that the crop is off-centre.

The six selected hard-tag crops are additionally written as
`hard_PT-1001.png`, `hard_FT-2005.png`, `hard_LSHH-401.png`,
`hard_FCV-120.png`, `hard_TT-3002.png`, and `hard_PDT-900.png` under
the external `--out` directory. Existing per-candidate crop files remain.


## Phase 18: trustworthy mapping and DPI-qualified baseline

The hard fixture generator now produces the same six-tag artwork at 150 DPI
and 340 DPI. The existing `hard_150dpi.pdf` fixture remains unchanged.
The 150-DPI fixture is below the configured 340-DPI input floor and is kept
intentionally as a negative test. Its low-resolution OCR recall is expected
to be poor and must not be treated as a regression. **Read baseline recall
from the 340-DPI fixture**, which meets the configured minimum.

The diagnostic maps each expected tag to the nearest detected bubble centre
relative to the fixture's known six tag centres, scaled from the generator's
150-DPI coordinate system. The mapping tolerance is 0.75 times the designed
28-pixel bubble radius at the requested DPI. If multiple expected tags
independently select the same nearest candidate, the mapping is reported as a
conflict and all tags in that conflict are counted unmatched. A candidate is
never assigned to more than one tag. Tags with no candidate inside tolerance
are explicitly marked `no_candidate_within_tolerance`.

The summary's `MAPPING` line reports assigned tags, unique candidate count,
and unmatched tags. `BINDING` lines show the candidate index for each tag.
`RECALL` counts only one-to-one assignments whose parsed tag exactly matches
the expected tag. CI prints separate sections for the 150-DPI negative test
and the 340-DPI valid-resolution baseline.


## Phase 19: OCR engine input evidence

Each candidate records the actual engine-call input dimensions and PIL mode,
grayscale mean/min/max, the fraction darker than midpoint 127.5, PSM/language,
whether the returned text was empty, and exception stderr. Tesseract's wrapper
does not expose stderr for successful subprocesses; when an exception occurs,
stderr is captured when available, otherwise the exception text is recorded.
The engine API does not silently swallow subprocess errors in this path.

For each expected tag at both 150 and 340 DPI, the external output directory
contains `hard_<TAG>_<dpi>_ocr_input.png` and
`hard_<TAG>_<dpi>_pre_binary.png`. When no Hough candidate maps to a tag,
the latter uses the fixture's known reference centre; the OCR-input image is
then the first prepared variant, not an actual OCR call from a missing candidate.

The diagnostic-only `OCR_VARIANT` lines compare the current pipeline result,
a raw source crop, and inverted polarity. These extra reads never affect tag
selection. The rejection breakdown counts each candidate's first rejection
reason, quantifying detector/OCR losses without threshold changes.

## Phase 20: crop-window extent and OCR stage measurements

WINDOW compares each expected tag's actual crop window with dark-pixel ink
bounds. ink_bbox uses crop-relative half-open coordinates. touches=left or
touches=right means dark pixels reach a horizontal crop edge and is direct
evidence consistent with a narrow window. The ink mask also includes bubble
outlines and nearby drawing marks, so inspect the saved crop before concluding
that a character was clipped.

STAGE reports OCR after the raw crop, after the first upscaled raw variant,
after the configured rotation sweep, and after Otsu binarisation when enabled.
ROTATION gives the selected angle and OCR confidence score. These are
measurement-only reads and do not alter read_tag selection or pipeline settings.

WIDER keeps the bubble centre and crop height fixed while expanding width by
1 + 2 * ocr_padding_factor. With the current 0.5 per-side padding factor this
is 2.0x. Improvement supports H1; no improvement weakens it. The production
window remains unchanged.

DETECTOR reports a separate Hough pass with radius bounds opened up, counts
circles below, within and above the configured radius range, and prints the
pre-filter radius distribution alongside the normal configured detector
count. This quantifies radius-range rejection without changing detector
settings. H2 is supported when raw OCR survives but a later preprocessing
stage becomes empty or materially worse. Neither hypothesis is accepted from
one metric alone.


Detector interpretation: the unbounded Hough pass is a diagnostic comparison, not the production candidate list. Radius rejection counts classify that pass against the exact scaled min/max radius limits. The compact radius distribution shows only the in-range unbounded circles; the configured Hough call count is reported separately because OpenCV's Hough search itself changes when minRadius and maxRadius are constrained. There are no additional post-Hough radius filters in detect_bubbles, so post_hough_rejected is zero. The unbounded count is not expected to equal the configured detector count.
