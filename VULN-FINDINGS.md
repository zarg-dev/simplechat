# Security Audit - DLP Upload Ingestion

**Scanned:** 2026-06-10 - 11 scoped files
**Branch:** `feature/dlp-upload-ingestion`
**Head:** `2009be5`
**Researchers:** 2 - **Findings verified:** 2/2 - **After remediation:** 0 open

## Summary

No exploitable vulnerabilities remain in the final scanned scope. The scan found two medium-severity upload DLP enforcement edge cases during review; both were verified, fixed in `2009be5`, and re-verified closed.

---

## Remediated During Scan

### [MEDIUM] Scanner-fail blocks retain raw blobs

`application/single_app/functions_documents.py:73` - Sensitive data exposure - confidence 0.84

Upload DLP scanner errors can block ingestion when fail-closed behavior is enabled. Before `2009be5`, monitor-mode upload DLP with fail-closed scanner errors did not disable enhanced citations before processors could write raw source blobs.

**Resolution:** `_should_disable_enhanced_citations_for_upload_dlp()` now treats fail-closed scanner errors as upload DLP enforcement. Verifier result: CLOSED (confidence 10/10).

### [MEDIUM] Truncated upload bypasses fail-on-match

`application/single_app/functions_dlp.py:204` - DLP enforcement bypass - confidence 0.88

Before `2009be5`, monitor-mode upload DLP with fail-on-match could allow oversized uploads when sensitive content appeared after `dlp_max_scan_chars`, because the unscanned tail produced zero replacements.

**Resolution:** `evaluate_dlp_text()` now treats upload fail-on-match as an enforcing condition for truncation and returns a blocking decision. Verifier result: CLOSED (confidence 9/10).

---

## Dropped Findings

_None._

