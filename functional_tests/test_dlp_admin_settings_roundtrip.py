# test_dlp_admin_settings_roundtrip.py
#!/usr/bin/env python3
"""
Functional test for DLP admin settings roundtrip.
Version: 0.241.009
Implemented in: 0.241.009

This test ensures DLP admin settings are normalized, persisted, and rendered
through the admin settings POST contract without requiring live Azure services.
"""

import os
import sys
from pathlib import Path


ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP_DIR = os.path.join(ROOT_DIR, "application", "single_app")
ADMIN_ROUTE_FILE = os.path.join(APP_DIR, "route_frontend_admin_settings.py")
ADMIN_TEMPLATE_FILE = os.path.join(APP_DIR, "templates", "admin_settings.html")
ADMIN_TEMPLATE = Path(ADMIN_TEMPLATE_FILE)


NORMALIZED_ASSIGNMENTS = [
    "dlp_presidio_score_threshold = max(0.0, min(1.0, dlp_presidio_score_threshold))",
    "dlp_scanner_timeout_seconds = max(1, dlp_scanner_timeout_seconds)",
    "dlp_max_scan_chars = max(1000, dlp_max_scan_chars)",
    "if web_search_dlp_mode not in ('monitor', 'redact', 'block'):",
    "web_search_dlp_mode = 'monitor'",
    "if dlp_review_destination not in ('none',):",
    "dlp_review_destination = 'none'",
]


PERSISTED_DLP_FIELDS = {
    "enable_dlp_control_plane": "form_data.get('enable_dlp_control_plane') == 'on'",
    "dlp_default_engine": "form_data.get('dlp_default_engine', 'regex')",
    "dlp_presidio_use_service": "form_data.get('dlp_presidio_use_service') == 'on'",
    "dlp_presidio_endpoint": "form_data.get('dlp_presidio_endpoint', '').strip()",
    "dlp_presidio_score_threshold": "dlp_presidio_score_threshold",
    "dlp_scanner_timeout_seconds": "dlp_scanner_timeout_seconds",
    "dlp_max_scan_chars": "dlp_max_scan_chars",
    "dlp_fail_closed_on_scanner_error": "form_data.get('dlp_fail_closed_on_scanner_error') == 'on'",
    "dlp_audit_level": "'counts_only'",
    "dlp_enable_structured_telemetry": "form_data.get('dlp_enable_structured_telemetry') == 'on'",
    "dlp_telemetry_sample_allow_events": "form_data.get('dlp_telemetry_sample_allow_events') == 'on'",
    "dlp_review_destination": "dlp_review_destination",
    "dlp_review_include_redacted_preview": "form_data.get('dlp_review_include_redacted_preview') == 'on'",
    "enable_web_search_dlp": "form_data.get('enable_web_search_dlp') == 'on'",
    "web_search_dlp_mode": "web_search_dlp_mode",
    "web_search_dlp_block_on_internal_phrases": "form_data.get('web_search_dlp_block_on_internal_phrases') == 'on'",
    "web_search_dlp_redact_structured_identifiers": "form_data.get('web_search_dlp_redact_structured_identifiers') == 'on'",
    "web_search_dlp_track_review_events": "form_data.get('web_search_dlp_track_review_events') == 'on'",
}


def read_file_text(path):
    with open(path, "r", encoding="utf-8") as file_handle:
        return file_handle.read()


def test_dlp_admin_post_normalizes_untrusted_form_values():
    """Admin POST should clamp numeric inputs and fail closed on enum-like fields."""
    print("Testing DLP admin POST normalization...")
    route_source = read_file_text(ADMIN_ROUTE_FILE)

    for snippet in NORMALIZED_ASSIGNMENTS:
        assert snippet in route_source, f"Missing DLP normalization contract: {snippet}"

    assert "safe_int_with_source(" in route_source
    assert "dlp_presidio_score_threshold = float(" in route_source


def test_dlp_admin_post_persists_normalized_dlp_payload():
    """Admin POST should persist normalized values, not raw form strings."""
    print("Testing DLP admin POST persistence payload...")
    route_source = read_file_text(ADMIN_ROUTE_FILE)

    for field_name, expected_value in PERSISTED_DLP_FIELDS.items():
        expected_mapping = f"'{field_name}': {expected_value}"
        assert expected_mapping in route_source, f"Missing DLP persistence mapping: {expected_mapping}"


def test_dlp_admin_template_roundtrips_persisted_values():
    """Admin template should render the same fields that POST persists."""
    print("Testing DLP admin template roundtrip controls...")
    template_source = read_file_text(ADMIN_TEMPLATE_FILE)

    for field_name in PERSISTED_DLP_FIELDS:
        assert (
            f'id="{field_name}"' in template_source or f'name="{field_name}"' in template_source
        ), f"Missing DLP admin control: {field_name}"

    assert 'id="dlp_control_plane_settings"' in template_source
    assert 'id="web_search_dlp_mode_settings"' in template_source


def test_dlp_review_destination_stays_unreachable_until_review_flow_exists():
    """Review records should stay disabled until a reachable review destination is implemented."""
    print("Testing DLP review destination fail-closed behavior...")
    route_source = read_file_text(ADMIN_ROUTE_FILE)
    template_source = read_file_text(ADMIN_TEMPLATE_FILE)

    assert "if dlp_review_destination not in ('none',):" in route_source
    assert "dlp_review_destination = 'none'" in route_source
    assert 'value="safety_violations"' not in template_source


def test_admin_dlp_controls_only_expose_supported_regex_engine():
    template = ADMIN_TEMPLATE.read_text(encoding="utf-8")
    assert 'value="regex"' in template
    assert 'value="presidio_service"' not in template
    assert 'value="presidio_embedded"' not in template
    assert "web_search_dlp_redact_structured_identifiers" not in template


if __name__ == "__main__":
    tests = [
        test_dlp_admin_post_normalizes_untrusted_form_values,
        test_dlp_admin_post_persists_normalized_dlp_payload,
        test_dlp_admin_template_roundtrips_persisted_values,
        test_dlp_review_destination_stays_unreachable_until_review_flow_exists,
        test_admin_dlp_controls_only_expose_supported_regex_engine,
    ]

    try:
        for test in tests:
            test()
        print(f"All {len(tests)} DLP admin settings roundtrip tests passed.")
        sys.exit(0)
    except Exception as exc:
        print(f"Test failed: {exc}")
        import traceback

        traceback.print_exc()
        sys.exit(1)
