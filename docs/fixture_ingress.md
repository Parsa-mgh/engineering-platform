# CI fixture ingress

This workflow can fetch the reference P&ID from a GitHub Release at runtime. The PDF is
not stored in Git, is not added to a commit, and is removed from the test runner at the
end of the job. The generated JSON files are published only as workflow artifacts.

## Owner setup

1. Create a Release in this repository with tag `fixture-pid`. A draft or published
   Release is supported.
2. Upload the reference P&ID PDF as a Release asset named exactly
   `1902-05-ED-PR-PID-0110-B0.pdf`.
3. Add a repository Actions secret named `FIXTURE_TOKEN`. Use a fine-grained
   personal access token scoped to this repository only, with read-only **Contents**
   permission. The token is used only by the fixture-fetch step to list Releases and
   download the asset. Do not put the token in workflow variables, files, or logs.
4. Trigger the `ci` workflow with **workflow_dispatch**. The fetch step runs only
   when `FIXTURE_TOKEN` is configured. Without it, the step skips and the rest of
   CI retains its normal behavior.
5. Open the completed workflow run in **Actions**, then open its
   `real-extraction-pipeline` artifact. It contains `real_extraction.json` and
   `real_deliverables.json`. The `Run real extraction and deliverable pipeline`
   log prints the compact summary: total tags, followed by each supported family
   with its row count and `needs_review` count.

The workflow-level environment currently sets these defaults:
- `FIXTURE_ASSET_NAME=1902-05-ED-PR-PID-0110-B0.pdf`
- `FIXTURE_RELEASE_TAG=fixture-pid`

If the release tag needs to change, update `FIXTURE_RELEASE_TAG` in the workflow
environment. Keep the asset name at the stated PDF filename because the existing
decode and real-pipeline steps intentionally continue to use that exact path.

The fetch step resolves the Release by tag (including draft Releases), locates the
asset by exact name, and downloads it into `samples/`. Missing Releases or assets
fail the fetch step with an explicit diagnostic. The PDF cleanup step runs with
`always()`, including after failures, and deletes top-level `samples/*.pdf`
before the job ends. No drawing-derived JSON or workbook is committed.

## Confidentiality warning

**The PDF is confidential reference material. Confirm organizational clearance
before uploading it to any GitHub Release, even in a private repository.** A private
repository is not a substitute for your organization's document-handling approval.

The token is never requested, stored, or seen by any assistant. The repository owner
creates and configures the GitHub secret directly in repository settings.
