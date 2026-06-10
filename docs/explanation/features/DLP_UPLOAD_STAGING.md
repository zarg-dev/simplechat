# DLP Upload Staging

## Overview

Version: 0.241.010
Dependencies: shared DLP core, document processing pipeline, Azure AI Search, Azure OpenAI embeddings, optional Microsoft Presidio service or package.

SimpleChat now applies DLP to extracted upload text before embeddings and Azure AI Search indexing. The feature reuses the shared DLP core introduced for web-search egress and applies it to `save_chunks()`, `save_chunks_batch()`, and `save_video_chunk()`.

Regex DLP remains the no-dependency baseline. Microsoft Presidio remains the recommended engine for production PII detection when deployment constraints allow an embedded package or internal service.

## Technical Specifications

Protected processing points:

- `save_chunks()` evaluates DLP after metadata and vision text are combined, before `generate_embedding(...)`.
- `save_chunks_batch()` evaluates DLP for each enhanced chunk before `generate_embeddings_batch(...)`.
- `save_video_chunk()` evaluates transcript and OCR text before transcript embedding and AI Search indexing.
- Safe DLP metadata is attached to chunk documents and document records as counts-only summaries.
- File-processing logs replace raw chunk logging with safe DLP and text-length summaries.

Upload DLP states:

- `accepted`: no DLP findings.
- `accepted_with_dlp_monitoring`: findings observed in monitor mode.
- `accepted_with_redactions`: redacted text was embedded and indexed.
- `blocked`: DLP policy blocked indexing.
- `scanner_failed`: scanner failure blocked indexing in fail-closed mode.

## Admin Settings

Upload controls are available under Admin Settings > Data Loss Prevention:

- Enable Upload DLP.
- Upload mode: `monitor`, `redact`, or `block`.
- Disable enhanced citations for redacted files.
- Fail upload on match.
- Track upload review events.

Review routing defaults to `none`. Optional review summaries are typed as `dlp_upload` and contain entity counts only.

## Telemetry And Logs

Upload DLP telemetry uses `log_event(...)` with safe dimensions:

- `activity_type = dlp_decision`
- `dlp_surface = upload`
- `dlp_action`
- `dlp_engine`
- `dlp_mode`
- `workspace_scope`
- `scanner_status`
- `dlp_total_replacements`
- `dlp_entity_counts`

File-processing logs may include safe DLP summaries such as action, engine, counts, document id, workspace scope, page number, and text length. They do not include raw chunk text, raw OCR text, raw vision text, or raw matched values.

Example Azure Monitor alert concepts:

```kusto
customEvents
| where tostring(customDimensions.activity_type) == "dlp_decision"
| where tostring(customDimensions.dlp_surface) == "upload"
| where tostring(customDimensions.dlp_action) == "block"
| summarize blocked_uploads=count() by bin(timestamp, 15m)
```

```kusto
customEvents
| where tostring(customDimensions.activity_type) == "dlp_decision"
| where tostring(customDimensions.dlp_surface) == "upload"
| where toint(customDimensions.dlp_total_replacements) > 10
| summarize high_redaction_events=count() by bin(timestamp, 15m)
```

```kusto
customEvents
| where tostring(customDimensions.activity_type) == "dlp_decision"
| where tostring(customDimensions.dlp_surface) == "upload"
| where tostring(customDimensions.scanner_status) != "ok"
| summarize scanner_failures=count() by bin(timestamp, 15m)
```

## Limitations

This PR redacts extracted text before embeddings and search indexing. It does not claim that raw binary artifacts are format-redacted. If enhanced citations or blob-backed raw source retention are enabled, a future format-aware derivative generation or quarantine workflow is needed to produce sanitized binary copies.

Regex DLP is limited to deterministic structured identifiers. It is weaker for names, addresses, contextual PII, international identifiers, and noisy document text. Presidio is recommended for stronger PII detection where operationally feasible.

## Testing And Validation

Functional coverage:

- `functional_tests/test_upload_dlp_redaction.py`
- `functional_tests/test_upload_dlp_workspace_scopes.py`
- `functional_tests/test_upload_dlp_ingestion_integration.py`
- `functional_tests/test_dlp_admin_ui_smoke.py`
- `functional_tests/test_dlp_review_events.py`
- `functional_tests/test_dlp_telemetry.py`
- Shared PR1 DLP tests remain green.

Validated with Docker Python 3.12:

- `python -m compileall application/single_app`
- The PR-specific functional tests above.

Additional review-readiness validation:

- `tools/local_dev/render_dlp_admin_preview.py` renders the shared DLP admin section and verifies upload controls are visible in the expanded preview.
- `tools/local_dev/run_dlp_local_stack.md` documents the local Cosmos emulator smoke flow inherited from the web-search DLP branch.
