# P&ID-only deliverable pipeline

## Product boundary: the P&ID is the only generation input

The generation path accepts **PDF files only**. It does not accept an instrument
list, XLSX, CSV, pre-built tag JSON, or manual tag entry.

The Unit 05 instrument list
(`1902-05-ED-IN-LIS-7001.xlsx`) is an external scoring oracle. It may be read
only by `scripts/score_pid_only.py`, after PDF-only extraction has produced
`pid_extraction.json`. The scoring script is not imported by the extraction,
mapping, or generation pipeline. The list is never used to fill missing
engineering fields.

If a value cannot be derived from the P&ID geometry, it remains absent in the
generator input. The existing deliverable generator then writes
`NEEDS REVIEW` for required fields. In particular, instrument type, service,
I/O signal kind, setpoint, cable endpoints, and other process/control data are
not guessed from a tag prefix or copied from the external list. The P&ID-only
path disables the generic tag-prefix signal fallback for these records so the
normal missing-field handling can mark the IO List for review.

## Extraction method

`core/pid_extract.py` processes vector drawing paths only. It reuses the
Phase 21 bubble geometry and glyph identity decoder, with its P&ID policy
parameters in the additive `P2ID` configuration. It does not invoke OCR,
openpyxl, pandas, network access, or the scoring script.

Every detected bubble is emitted. A bubble without a decodable glyph sequence
is retained with `valid=false` and
`needs_review=["undecoded_bubble"]`; it is not silently discarded.

`valid` means **the decoded string matches the frozen `TAG_RE` pattern only**.
It does not mean that the tag is confirmed against an instrument register or
independently verified. Confidence and review reasons remain visible in the
extraction JSON.

The tiled OCR path is not used for tag extraction. The measured OCR recall was
0.57% against 1,589 expected tags across the 15 Unit 05 P&ID pages, with 89.2%
noise. The vector bubble decoder is therefore the selected tag path. This
choice does not imply high recall: the measured vector-only ceiling was 111
bubbles per page, and the real list contains known tag-format gaps. Phase 35
does not widen `TAG_RE` or tune extraction thresholds.

## Deliverables

`scripts/run_pid_only_pipeline.py` accepts repeated `--pdf` arguments and
writes:

- `out/pid_only/pid_extraction.json`
- `out/pid_only/pid_deliverables.json`
- `out/pid_only/pid_only_workbook.xlsx`

It generates only the Instrument Index and IO List families. The generator
receives the decoded tag and provenance only. No revision is created and
`store.get_changes` is not called by the pipeline. With no PDF input, the
CLI exits successfully but writes an explicit `no_input` status report.

## External scoring oracle

Run the independent scorer after extraction:

```bash
python scripts/score_pid_only.py \
  --extraction out/pid_only/pid_extraction.json \
  --instrument-list /path/to/1902-05-ED-IN-LIS-7001.xlsx \
  --out out/pid_only/score.json
```

The scorer compares sets from the instrument tag column and the `P&ID No.`
column against pattern-matched decoded tags. It reports the three states:
in both, list only, and P&ID only, with recall and precision per document and
where the P&ID reference explicitly includes a page suffix (for example
`PAGE 2` or `/P02`), per page. If the P&ID reference names only a drawing
number and has no page identifier, page-level scoring is deliberately reported
as unavailable rather than allocating drawing-level tags to arbitrary pages.

**Measured Phase 35 score: not yet measured.** The external instrument list is
not part of the repository or CI inputs. No real per-page or aggregate recall
is claimed until the scorer is run against that external oracle and the
corresponding PDF extraction output.

## CI

CI runs the PDF-only pipeline against PDFs present in the `samples/` root and
uploads the `pid-only` artifact. When no PDF is present, it records
`no_input` and still uploads the status reports. CI does not read or require
the external instrument list.
