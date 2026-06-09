# PR 2 Subplan: Document Upload DLP Using The Shared Core

Version observed: `0.241.008`
Target branch: `Development`
Implementation branch: `feature/dlp-upload-ingestion`
Worktree: `C:/Users/Zachary.Arguelles/.config/superpowers/worktrees/simplechat/dlp-upload-ingestion`

## Current-State Notes

- This branch is stacked on `feature/dlp-web-search-egress` at commit `cc57a6e` because upload DLP depends on `application/single_app/functions_dlp.py`.
- The preferred upstream flow remains PR 1 merge into `Development`, then PR 2 retarget/rebase. Until then, PR 2 is a local stacked review branch.
- `CONTRIBUTOR_GUIDE.md` and upload proposal docs were read from the planning checkout; they are not present on `origin/Development`.
- Docker Python 3.12 is available and is the validation runtime.
- Upload processing entry points converge on `application/single_app/functions_documents.py`, especially `save_chunks()`, `save_chunks_batch()`, and `save_video_chunk()`.

## Scope

This PR wires upload DLP into document chunk indexing and safe processing logs while reusing the PR1 shared core.

Files:

- Modify `application/single_app/functions_dlp.py`.
- Modify `application/single_app/functions_documents.py`.
- Modify `application/single_app/functions_settings.py`.
- Modify `application/single_app/route_frontend_admin_settings.py`.
- Modify `application/single_app/templates/admin_settings.html`.
- Modify `application/single_app/static/js/admin/admin_settings.js`.
- Create `functional_tests/test_upload_dlp_redaction.py`.
- Create `functional_tests/test_upload_dlp_workspace_scopes.py`.
- Extend `functional_tests/test_dlp_review_events.py`.
- Extend `functional_tests/test_dlp_telemetry.py`.
- Create `docs/explanation/features/DLP_UPLOAD_STAGING.md`.
- Modify `docs/explanation/release_notes.md`.
- Modify `application/single_app/config.py`.

## UX

Upload DLP safe states:

- Pending: DLP status is not final while upload processing runs.
- Accepted with redactions: text chunks were sanitized before embeddings/search indexing.
- Blocked: upload content matched policy and indexing was skipped.
- Scanner failed: scanner unavailable and fail-closed mode prevented indexing.

This PR exposes safe state metadata for document records and processing logs. It does not implement a brand-new review UI or raw-match display.

## Review And Audit

- `dlp_review_destination` remains `none` by default.
- Optional review summaries use `policy_type = dlp_upload`.
- Review summaries store entity counts, action, engine, scope, document identifiers, and timestamps only.
- Raw matches, raw chunk text, raw OCR/vision text, and raw filenames are not stored in review summaries.

## Access Control

- Admin settings remain behind existing admin settings authorization.
- Upload DLP review events, if routed to the existing Safety Violations area in a future PR, should either reuse `SafetyViolationAdmin` with explicit DLP labeling or introduce a DLP-specific role. This PR keeps review routing disabled in the UI.

## Telemetry And Logging

- Emit structured DLP telemetry through `log_event(...)` for upload redact/block/scanner-error outcomes.
- Use bounded properties: `dlp_surface = upload`, `dlp_action`, `dlp_engine`, `dlp_mode`, `workspace_scope`, `scanner_status`, `dlp_total_replacements`, and counts-only entity metadata.
- File-processing logs may include safe summaries such as document id, workspace scope, DLP action, engine, counts, replacement total, page number, and text length.
- File-processing logs must not include `page_text_content`, raw matched values, raw OCR/vision text, or raw filenames if filenames can contain sensitive data.

## Retention

- Upload DLP metadata lives on existing document records as counts-only summaries.
- File-processing log retention follows the existing file-processing log container behavior.
- Telemetry retention follows Application Insights workspace retention.
- This PR does not create a dedicated DLP record container.

## Performance And Failure Modes

- Scan chunk-by-chunk at save boundaries rather than whole-document by default.
- Use `dlp_max_scan_chars` and `dlp_scanner_timeout_seconds` from PR1.
- Default scanner failure behavior remains fail-open; strict environments can enable fail-closed.
- If fail-closed blocks indexing, store safe scanner-failed state and emit safe telemetry.
- Presidio service unavailability falls back through shared core behavior unless fail-closed is enabled.

## TDD Sequence

1. Write `test_upload_dlp_redaction.py` and verify failure before production edits.
2. Write `test_upload_dlp_workspace_scopes.py` and verify failure before production edits.
3. Extend review and telemetry tests for upload and verify failure before production edits.
4. Extend `functions_dlp.py` with upload helpers and safe summary builders.
5. Integrate DLP into `save_chunks()`, `save_chunks_batch()`, and `save_video_chunk()` before embeddings and Azure AI Search document construction.
6. Replace raw `page_text_content` file-processing log content with safe summaries.
7. Add upload-specific admin settings and controls.
8. Bump version to `0.241.009`, update docs/release notes/test headers.
9. Run full PR2 validation with Docker Python 3.12.

## Validation Checklist

- `docker run --rm -v C:/Users/Zachary.Arguelles/.config/superpowers/worktrees/simplechat/dlp-upload-ingestion:/workspace -w /workspace python:3.12 python -m compileall application/single_app`
- `docker run --rm -v C:/Users/Zachary.Arguelles/.config/superpowers/worktrees/simplechat/dlp-upload-ingestion:/workspace -w /workspace python:3.12 python functional_tests/test_upload_dlp_redaction.py`
- `docker run --rm -v C:/Users/Zachary.Arguelles/.config/superpowers/worktrees/simplechat/dlp-upload-ingestion:/workspace -w /workspace python:3.12 python functional_tests/test_upload_dlp_workspace_scopes.py`
- `docker run --rm -v C:/Users/Zachary.Arguelles/.config/superpowers/worktrees/simplechat/dlp-upload-ingestion:/workspace -w /workspace python:3.12 python functional_tests/test_dlp_control_plane.py`
- `docker run --rm -v C:/Users/Zachary.Arguelles/.config/superpowers/worktrees/simplechat/dlp-upload-ingestion:/workspace -w /workspace python:3.12 python functional_tests/test_dlp_review_events.py`
- `docker run --rm -v C:/Users/Zachary.Arguelles/.config/superpowers/worktrees/simplechat/dlp-upload-ingestion:/workspace -w /workspace python:3.12 python functional_tests/test_dlp_telemetry.py`

## Local Review Handoff

- Summarize changed files and stacked dependency on PR1.
- Summarize validation command results.
- Include admin UI screenshots if a dev server/browser pass is feasible.
- Do not push or open a PR until the user gives explicit go/no-go approval.

## Push And PR Checklist

- Add a fork remote only after the user provides the fork URL.
- Push only after explicit approval: `git push -u fork feature/dlp-upload-ingestion`.
- Open the PR against `microsoft/simplechat:Development`.
- If PR1 is not merged, mark PR2 as stacked and describe the dependency clearly in the PR body.
