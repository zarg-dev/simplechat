# functions_dlp.py

import hashlib
import logging
import re
from collections import OrderedDict

try:
    from functions_appinsights import log_event
except Exception:
    def log_event(message, extra=None, level=logging.INFO, exceptionTraceback=False):
        logging.log(level, "%s %s", message, extra or {})


WEB_SEARCH_BLOCKED_MESSAGE = "Web search was blocked because the message appears to contain non-public information."
WEB_SEARCH_REDACTED_MESSAGE = "Sensitive details were removed before web search."

DEFAULT_MAX_SCAN_CHARS = 200000
DEFAULT_SCANNER_TIMEOUT_SECONDS = 5
SUPPORTED_WEB_SEARCH_MODES = {"monitor", "redact", "block"}

_SSN_PATTERN = re.compile(
    r"(?<!\d)(?!000|666|9\d{2})(\d{3})[- ](?!00)(\d{2})[- ](?!0000)(\d{4})(?!\d)"
)
_CREDIT_CARD_PATTERN = re.compile(r"(?<!\d)(?:\d[ -]?){13,19}(?!\d)")
_INTERNAL_PHRASE_PATTERN = re.compile(
    r"\b(?:confidential|internal[- ]only|non[- ]public|project secret|secret roadmap)\b",
    re.IGNORECASE,
)


def _bool_setting(settings, key, default=False):
    return bool((settings or {}).get(key, default))


def _safe_int(value, default):
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _safe_float(value, default):
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _normalize_engine(settings):
    """Return the implemented DLP engine for this release."""
    requested = str((settings or {}).get("dlp_default_engine", "regex") or "regex").lower()
    if requested != "regex":
        return "regex"
    return "regex"


def _normalize_mode(settings, surface):
    if surface == "web_search":
        mode = str((settings or {}).get("web_search_dlp_mode", "monitor") or "monitor").lower()
    elif surface == "upload":
        mode = str((settings or {}).get("upload_dlp_mode", "monitor") or "monitor").lower()
    else:
        mode = str((settings or {}).get("dlp_mode", "monitor") or "monitor").lower()

    return mode if mode in SUPPORTED_WEB_SEARCH_MODES else "monitor"


def _empty_result(text, enabled=False, engine="regex", mode="monitor", decision="allow", scanner_status="ok"):
    safe_text = str(text or "")
    return {
        "enabled": enabled,
        "engine": engine,
        "mode": mode,
        "decision": decision,
        "text": safe_text,
        "redacted_text": safe_text,
        "total_replacements": 0,
        "match_counts": {},
        "matches": [],
        "metadata": {},
        "scanner_status": scanner_status,
    }


def _luhn_valid(candidate):
    digits = [int(char) for char in re.sub(r"\D", "", candidate or "")]
    if len(digits) < 13 or len(digits) > 19:
        return False

    checksum = 0
    reverse_digits = list(reversed(digits))
    for index, digit in enumerate(reverse_digits):
        if index % 2 == 1:
            digit *= 2
            if digit > 9:
                digit -= 9
        checksum += digit
    return checksum % 10 == 0


def _append_match(matches, entity_type, count=1):
    matches.append({"entity_type": entity_type, "count": count})


def _replace_with_count(pattern, text, entity_type, replacement, validator=None):
    counts = 0

    def replace(match):
        nonlocal counts
        value = match.group(0)
        if validator and not validator(value):
            return value
        counts += 1
        return replacement

    redacted = pattern.sub(replace, text)
    return redacted, counts


def _apply_regex_engine(text, settings=None):
    redacted_text = str(text or "")
    match_counts = OrderedDict()
    matches = []

    redacted_text, ssn_count = _replace_with_count(
        _SSN_PATTERN,
        redacted_text,
        "US_SSN",
        "[REDACTED_US_SSN]",
    )
    if ssn_count:
        match_counts["US_SSN"] = ssn_count
        _append_match(matches, "US_SSN", ssn_count)

    redacted_text, card_count = _replace_with_count(
        _CREDIT_CARD_PATTERN,
        redacted_text,
        "CREDIT_CARD",
        "[REDACTED_CREDIT_CARD]",
        validator=_luhn_valid,
    )
    if card_count:
        match_counts["CREDIT_CARD"] = card_count
        _append_match(matches, "CREDIT_CARD", card_count)

    return redacted_text, dict(match_counts), matches


def _decision_from_counts(match_counts, mode):
    if not match_counts:
        return "allow"
    if mode == "block":
        return "block"
    if mode == "redact":
        return "redact"
    return "monitor"


def normalize_presidio_results(text, recognizer_results, mode="redact", engine="presidio_service"):
    """Normalize Presidio-style entity offsets into the shared counts-only result."""
    source_text = str(text or "")
    sorted_results = sorted(
        [
            item for item in (recognizer_results or [])
            if isinstance(item, dict) and item.get("entity_type") and item.get("start") is not None and item.get("end") is not None
        ],
        key=lambda item: int(item.get("start")),
    )
    match_counts = OrderedDict()
    redacted_parts = []
    cursor = 0

    for item in sorted_results:
        start = max(0, min(len(source_text), int(item.get("start"))))
        end = max(start, min(len(source_text), int(item.get("end"))))
        entity_type = str(item.get("entity_type"))
        if start < cursor:
            continue
        redacted_parts.append(source_text[cursor:start])
        redacted_parts.append(f"[REDACTED_{entity_type}]")
        cursor = end
        match_counts[entity_type] = match_counts.get(entity_type, 0) + 1

    redacted_parts.append(source_text[cursor:])
    redacted_text = "".join(redacted_parts)
    counts = dict(match_counts)
    decision = _decision_from_counts(counts, mode)

    return {
        "enabled": True,
        "engine": engine,
        "mode": mode,
        "decision": decision,
        "text": redacted_text if counts else source_text,
        "redacted_text": redacted_text if counts else source_text,
        "total_replacements": sum(counts.values()),
        "match_counts": counts,
        "matches": [{"entity_type": key, "count": value} for key, value in counts.items()],
        "metadata": {"adapter": "presidio"},
        "scanner_status": "ok",
    }


def evaluate_dlp_text(text, settings=None, context=None, surface="generic"):
    """Evaluate text against the configured DLP policy and return a safe result."""
    settings = settings or {}
    context = context or {}
    original_text = str(text or "")
    engine = _normalize_engine(settings)
    mode = _normalize_mode(settings, surface)
    max_scan_chars = _safe_int(settings.get("dlp_max_scan_chars"), DEFAULT_MAX_SCAN_CHARS)

    if not _bool_setting(settings, "enable_dlp_control_plane", False):
        return _empty_result(original_text, enabled=False, engine=engine, mode=mode, decision="allow")

    scan_text = original_text[:max_scan_chars]
    skipped_chars = max(0, len(original_text) - len(scan_text))

    if skipped_chars and surface in {"web_search", "upload"} and mode in {"redact", "block"}:
        return {
            "enabled": True,
            "engine": engine,
            "mode": mode,
            "decision": "block",
            "text": "",
            "redacted_text": "",
            "total_replacements": 0,
            "match_counts": {},
            "matches": [],
            "metadata": {"skipped_chars": skipped_chars},
            "scanner_status": "truncated",
        }

    try:
        redacted_text, match_counts, matches = _apply_regex_engine(scan_text, settings)
    except Exception as exc:
        log_event(
            "[DLP] Scanner error",
            extra={
                "dlp_surface": surface,
                "dlp_engine": engine,
                "scanner_status": "error",
                "error_type": type(exc).__name__,
            },
            level=logging.WARNING,
            exceptionTraceback=False,
        )
        fail_closed = _bool_setting(settings, "dlp_fail_closed_on_scanner_error", True)
        return {
            "enabled": True,
            "engine": engine,
            "mode": mode,
            "decision": "block" if fail_closed else "allow",
            "text": "" if fail_closed else original_text,
            "redacted_text": "" if fail_closed else original_text,
            "total_replacements": 0,
            "match_counts": {},
            "matches": [],
            "metadata": {"error_hash": hashlib.sha256(str(exc).encode("utf-8")).hexdigest()[:16]},
            "scanner_status": "error",
        }

    force_block = False
    if surface == "web_search" and _bool_setting(settings, "web_search_dlp_block_on_internal_phrases", False):
        if _INTERNAL_PHRASE_PATTERN.search(scan_text):
            match_counts["INTERNAL_PHRASE"] = match_counts.get("INTERNAL_PHRASE", 0) + 1
            matches.append({"entity_type": "INTERNAL_PHRASE", "count": 1})
            force_block = mode != "monitor"

    if skipped_chars and mode == "monitor":
        return {
            "enabled": True,
            "engine": engine,
            "mode": mode,
            "decision": "allow",
            "text": original_text,
            "redacted_text": original_text,
            "total_replacements": sum(match_counts.values()),
            "match_counts": dict(match_counts),
            "matches": matches,
            "metadata": {"skipped_chars": skipped_chars},
            "scanner_status": "truncated",
        }

    decision = "block" if force_block else _decision_from_counts(match_counts, mode)
    safe_text = "" if decision == "block" else (redacted_text if match_counts else original_text)
    safe_redacted_text = "" if decision == "block" else (redacted_text if match_counts else original_text)

    return {
        "enabled": True,
        "engine": engine,
        "mode": mode,
        "decision": decision,
        "text": safe_text,
        "redacted_text": safe_redacted_text,
        "total_replacements": sum(match_counts.values()),
        "match_counts": dict(match_counts),
        "matches": matches,
        "metadata": {"skipped_chars": skipped_chars} if skipped_chars else {},
        "scanner_status": "truncated" if skipped_chars else "ok",
    }


def evaluate_web_search_egress(text, settings=None, context=None):
    """Evaluate and shape DLP decisions for web-search egress."""
    settings = settings or {}
    context = context or {}

    if not _bool_setting(settings, "enable_web_search_dlp", False):
        result = _empty_result(
            text,
            enabled=_bool_setting(settings, "enable_dlp_control_plane", False),
            engine=_normalize_engine(settings),
            mode=_normalize_mode(settings, "web_search"),
            decision="allow",
        )
    else:
        result = evaluate_dlp_text(text, settings=settings, context=context, surface="web_search")

    decision = result.get("decision", "allow")
    web_search_allowed = decision != "block"
    if decision == "block":
        status_message = WEB_SEARCH_BLOCKED_MESSAGE
        web_search_query_text = ""
    elif decision == "redact":
        status_message = WEB_SEARCH_REDACTED_MESSAGE
        web_search_query_text = result.get("redacted_text", "")
    else:
        status_message = ""
        web_search_query_text = str(text or "")

    shaped = dict(result)
    shaped.update(
        {
            "web_search_allowed": web_search_allowed,
            "web_search_query_text": web_search_query_text,
            "status_message": status_message,
        }
    )
    return shaped


def _safe_entity_counts(match_counts):
    return {
        str(entity_type): int(count)
        for entity_type, count in (match_counts or {}).items()
        if entity_type and int(count) > 0
    }


def _error_hash(result):
    metadata = result.get("metadata") if isinstance(result, dict) else {}
    raw_error = ""
    if isinstance(metadata, dict):
        raw_error = str(metadata.get("error") or metadata.get("error_hash") or "")
    if not raw_error:
        raw_error = "scanner_error"
    return hashlib.sha256(raw_error.encode("utf-8")).hexdigest()[:16]


def build_dlp_telemetry_properties(result, surface, context=None):
    """Build App Insights-safe DLP telemetry properties."""
    result = result or {}
    context = context or {}
    properties = {
        "activity_type": "dlp_decision",
        "dlp_surface": str(surface or "unknown"),
        "dlp_action": str(result.get("decision") or "allow"),
        "dlp_engine": str(result.get("engine") or "unknown"),
        "dlp_mode": str(result.get("mode") or "monitor"),
        "workspace_scope": str(context.get("workspace_scope") or context.get("document_scope") or "unknown"),
        "scanner_status": str(result.get("scanner_status") or "ok"),
        "dlp_total_replacements": int(result.get("total_replacements") or 0),
        "dlp_entity_counts": _safe_entity_counts(result.get("match_counts")),
    }

    for key in ("conversation_id", "chat_type", "document_scope", "document_id"):
        if context.get(key):
            properties[key] = str(context.get(key))

    if properties["scanner_status"] != "ok":
        properties["scanner_error"] = _error_hash(result)

    return properties


def should_emit_dlp_telemetry(result, settings=None):
    settings = settings or {}
    result = result or {}
    if not _bool_setting(settings, "dlp_enable_structured_telemetry", True):
        return False
    action = str(result.get("decision") or "allow")
    if action in {"block", "redact"}:
        return True
    if str(result.get("scanner_status") or "ok") != "ok":
        return True
    if _safe_int(result.get("total_replacements"), 0) > 0:
        return True
    if _safe_entity_counts(result.get("match_counts")):
        return True
    return _bool_setting(settings, "dlp_telemetry_sample_allow_events", False)


def build_dlp_review_event_summary(result, surface, context=None):
    """Build a counts-only review payload for optional DLP review routing."""
    result = result or {}
    context = context or {}
    normalized_surface = str(surface or "unknown")
    policy_type = "dlp_web_search" if normalized_surface == "web_search" else f"dlp_{normalized_surface}"

    summary = {
        "policy_type": policy_type,
        "violation_type": "dlp",
        "surface": normalized_surface,
        "action": str(result.get("decision") or "allow"),
        "engine": str(result.get("engine") or "unknown"),
        "mode": str(result.get("mode") or "monitor"),
        "entity_counts": _safe_entity_counts(result.get("match_counts")),
        "total_replacements": int(result.get("total_replacements") or 0),
        "scanner_status": str(result.get("scanner_status") or "ok"),
        "raw_matches": None,
    }

    for key in ("conversation_id", "user_id", "document_id", "chat_type", "document_scope"):
        if context.get(key):
            summary[key] = str(context.get(key))

    return summary


def evaluate_upload_content(text, settings=None, context=None):
    """PR2-facing helper for upload DLP; upload wiring is added later."""
    settings = settings or {}
    context = context or {}

    if not _bool_setting(settings, "enable_upload_dlp", False):
        result = _empty_result(
            text,
            enabled=_bool_setting(settings, "enable_dlp_control_plane", False),
            engine=str(settings.get("dlp_default_engine", "regex") or "regex"),
            mode=_normalize_mode(settings, "upload"),
            decision="allow",
        )
    else:
        result = evaluate_dlp_text(text, settings=settings, context=context, surface="upload")

    if (
        _bool_setting(settings, "upload_dlp_fail_upload_on_match", False)
        and int(result.get("total_replacements") or 0) > 0
    ):
        result = dict(result)
        result["decision"] = "block"
        result["text"] = ""
        result["redacted_text"] = ""

    decision = result.get("decision", "allow")
    scanner_status = result.get("scanner_status", "ok")
    upload_allowed = decision != "block" and scanner_status != "blocked"
    if scanner_status != "ok" and decision == "block":
        status = "scanner_failed"
    elif decision == "block":
        status = "blocked"
    elif decision == "redact":
        status = "accepted_with_redactions"
    elif decision == "monitor":
        status = "accepted_with_dlp_monitoring"
    else:
        status = "accepted"

    if decision == "block":
        sanitized_text = ""
    elif decision == "redact":
        sanitized_text = result.get("redacted_text", "")
    else:
        sanitized_text = str(text or "")

    shaped = dict(result)
    shaped.update(
        {
            "upload_allowed": upload_allowed,
            "sanitized_text": sanitized_text,
            "status": status,
            "dlp_metadata": build_dlp_metadata_summary(result, surface="upload", context=context),
        }
    )
    return shaped


def build_dlp_metadata_summary(result, surface, context=None):
    """Build counts-only DLP metadata safe for document records."""
    result = result or {}
    context = context or {}
    summary = {
        "dlp_surface": str(surface or "unknown"),
        "dlp_action": str(result.get("decision") or "allow"),
        "dlp_engine": str(result.get("engine") or "unknown"),
        "dlp_mode": str(result.get("mode") or "monitor"),
        "scanner_status": str(result.get("scanner_status") or "ok"),
        "total_replacements": int(result.get("total_replacements") or 0),
        "entity_counts": _safe_entity_counts(result.get("match_counts")),
    }
    for key in ("workspace_scope", "document_id"):
        if context.get(key):
            summary[key] = str(context.get(key))
    return summary


def build_upload_dlp_file_log_summary(result, context=None):
    """Build a safe file-processing log summary for upload DLP decisions."""
    result = result or {}
    context = context or {}
    summary = build_dlp_metadata_summary(result, surface="upload", context=context)
    for key in ("document_id", "workspace_scope", "page_number", "text_length"):
        if context.get(key) is not None:
            summary[key] = context.get(key)
    return summary
