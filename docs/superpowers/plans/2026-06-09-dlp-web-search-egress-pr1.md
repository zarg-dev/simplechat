# PR 1 Subplan: Web-Search Egress DLP MVP

Version observed: `0.241.007`
Target branch: `Development`
Implementation branch: `feature/dlp-web-search-egress`
Worktree: `C:/Users/Zachary.Arguelles/.config/superpowers/worktrees/simplechat/dlp-web-search-egress`

## Current-State Notes

- `origin` points to `https://github.com/microsoft/simplechat`; pushes require a contributor fork remote and explicit user approval.
- `CONTRIBUTOR_GUIDE.md` and the proposal docs are present in the main checkout as local planning artifacts, but not on `origin/Development`.
- `application/single_app/requirements.txt` has no Presidio, spaCy, stanza, or transformers dependency, so this PR keeps Presidio optional and dependency-free.
- `py -3.12` is unavailable locally. Docker is available, so validation uses `docker run --rm -v <worktree>:/workspace -w /workspace python:3.12 ...`.
- Baseline compile passed with Docker Python 3.12 before implementation.

## Scope

This PR introduces the reusable DLP core and wires it only into web-search egress. Upload DLP settings may be seeded disabled for schema compatibility, but upload processing remains unwired until PR 2.

Files:

- Create `application/single_app/functions_dlp.py`.
- Modify `application/single_app/functions_settings.py`.
- Modify `application/single_app/route_frontend_admin_settings.py`.
- Modify `application/single_app/templates/admin_settings.html`.
- Modify `application/single_app/static/js/admin/admin_settings.js`.
- Modify `application/single_app/route_backend_chats.py`.
- Create `functional_tests/test_dlp_control_plane.py`.
- Create `functional_tests/test_dlp_telemetry.py`.
- Create `functional_tests/test_dlp_admin_settings_ui.py`.
- Create `functional_tests/test_dlp_review_events.py`.
- Create `functional_tests/test_web_search_dlp_egress.py`.
- Create `docs/explanation/features/DLP_WEB_SEARCH_EGRESS_CONTROL.md`.
- Modify `docs/explanation/release_notes.md`.
- Modify `application/single_app/config.py`.

## UX

- Monitor mode preserves web search and emits safe telemetry.
- Redact mode sends sanitized text to the Foundry web-search agent and exposes: `Sensitive details were removed before web search.`
- Block mode skips Foundry web search and exposes: `Web search was blocked because the message appears to contain non-public information.`
- User-facing messages must not include raw matches, raw snippets, recognizer names, scores, or policy IDs.

## Review And Audit

- Default `dlp_review_destination` is `none`; DLP findings stay out of Safety Violations unless explicitly enabled.
- This PR may expose `safety_violations` only if stored records carry a clear DLP discriminator and review pages remain reachable when DLP review is enabled but content safety is disabled.
- If the existing safety review surface cannot be made clear within this PR, keep the destination hidden from UI and document the future integration.
- Review records, if enabled, store entity types, counts, policy type, action, surface, identifiers, and timestamps only.
- Tests must prove raw matched values are not persisted in review payload builders.

## Access Control

- Admin settings are managed by existing admin-only settings routes.
- Optional Safety Violations reuse would use the existing `SafetyViolationAdmin` role for this MVP and must be documented as a compatibility choice rather than a DLP-specific governance model.
- No new Flask route should be added without `@swagger_route(security=get_auth_security())`.

## Telemetry And Logging

- Use `log_event(...)` through `functions_appinsights.py`.
- Emit bounded properties for block, redact, and scanner-error outcomes:
  `activity_type`, `dlp_surface`, `dlp_action`, `dlp_engine`, `dlp_mode`, `workspace_scope`, `scanner_status`, `dlp_total_replacements`, and safe entity counts.
- Allow-event telemetry is sampled off by default.
- Do not log raw prompts, web-search query text, raw snippets, raw matches, Presidio explanations, or raw filenames.
- Existing web-search debug output must avoid raw query text when DLP is enabled.

## Retention

- This PR does not create a dedicated DLP storage container.
- Telemetry retention follows Application Insights workspace retention.
- Optional Safety Violations records, if used, follow the existing safety-review container retention/TTL behavior.
- Activity/audit persistence is counts-only and should not create indefinite raw-content records.

## Performance And Failure Modes

- Default scanner timeout: 5 seconds.
- Default max scan size: 200000 characters.
- Default scanner failure behavior: fail open with safe scanner-error telemetry; admins can opt into fail-closed.
- Regex patterns must be bounded and tested on long non-matching input to reduce ReDoS risk.
- Presidio embedded imports are lazy; service mode is optional. If Presidio is unavailable, fall back to regex unless strict fail-closed is configured.

## TDD Sequence

1. Write `test_dlp_control_plane.py` and `test_dlp_telemetry.py`; run and confirm failure because `functions_dlp.py` does not exist.
2. Write `test_web_search_dlp_egress.py`; run and confirm web-search DLP integration fails before code changes.
3. Write `test_dlp_admin_settings_ui.py` and `test_dlp_review_events.py`; run and confirm settings/UI/review expectations fail before code changes.
4. Implement `functions_dlp.py`; run DLP core and telemetry tests to green.
5. Add settings/admin UI; run settings and review tests to green.
6. Gate non-streaming and streaming web search; run web-search tests to green.
7. Bump version to `0.241.008`, update test headers, docs, and release notes.
8. Run full PR1 validation with Docker Python 3.12.

## Validation Checklist

- `docker run --rm -v C:/Users/Zachary.Arguelles/.config/superpowers/worktrees/simplechat/dlp-web-search-egress:/workspace -w /workspace python:3.12 python -m compileall application/single_app`
- `docker run --rm -v C:/Users/Zachary.Arguelles/.config/superpowers/worktrees/simplechat/dlp-web-search-egress:/workspace -w /workspace python:3.12 python functional_tests/test_dlp_control_plane.py`
- `docker run --rm -v C:/Users/Zachary.Arguelles/.config/superpowers/worktrees/simplechat/dlp-web-search-egress:/workspace -w /workspace python:3.12 python functional_tests/test_dlp_admin_settings_ui.py`
- `docker run --rm -v C:/Users/Zachary.Arguelles/.config/superpowers/worktrees/simplechat/dlp-web-search-egress:/workspace -w /workspace python:3.12 python functional_tests/test_dlp_review_events.py`
- `docker run --rm -v C:/Users/Zachary.Arguelles/.config/superpowers/worktrees/simplechat/dlp-web-search-egress:/workspace -w /workspace python:3.12 python functional_tests/test_dlp_telemetry.py`
- `docker run --rm -v C:/Users/Zachary.Arguelles/.config/superpowers/worktrees/simplechat/dlp-web-search-egress:/workspace -w /workspace python:3.12 python functional_tests/test_web_search_dlp_egress.py`

## Local Review Handoff

- Summarize changed files and security/data-handling impact.
- Include validation command results.
- Include admin UI screenshots if a dev server/browser pass is feasible.
- Do not push or open a PR until the user gives explicit go/no-go approval.

## Push And PR Checklist

- Add a fork remote only after the user provides the fork URL.
- Push only after explicit approval: `git push -u fork feature/dlp-web-search-egress`.
- Open the PR against `microsoft/simplechat:Development`, not `main` or `Staging`.
- PR description must include summary, why this slice is independent, changed files, data handling, telemetry, deployment/config impact, tests, screenshots, and reviewer notes.
