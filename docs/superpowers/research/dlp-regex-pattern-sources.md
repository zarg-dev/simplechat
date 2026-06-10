# DLP Regex Pattern Source Review

Reviewed: 2026-06-10

## Sources

- https://github.com/ventz/pii-scan
- https://github.com/testpatterndev/patterns

## Source Revisions

- `ventz/pii-scan`: `823a8e6016860d83d25b74a1b91cc4eb765c9c2c`
- `testpatterndev/patterns`: `3370bef25ce01c5ac034efcf0368ee3ebf4ee4ab`

## Review Rules

- Do not copy patterns blindly.
- Record each repository license before adopting patterns.
- Prefer patterns that are short, bounded, deterministic, and understandable.
- Reject patterns with nested quantifiers, broad dot-star forms, or unclear provenance.
- Add tests and sample data for each adopted default pattern.

## License Notes

Both inspected repositories are MIT licensed. License posture is acceptable for copying or adapting patterns if SimpleChat preserves required notices for copied substantial portions. For this MVP, no external pattern was copied verbatim; the repositories were used as design references and backlog sources.

## Selected For MVP Defaults

| Entity | Source | Pattern Decision | Reason |
| --- | --- | --- | --- |
| US_SSN | Existing SimpleChat pattern, cross-checked against source samples | Keep current bounded pattern | Excludes invalid area/group/serial values and is already covered by tests. |
| CREDIT_CARD | Existing SimpleChat pattern plus Luhn validator | Keep regex candidate plus Luhn validation | Luhn validation avoids many random-number false positives and supports common separator forms. |

## Candidate Backlog

| Entity | Source | Status | Notes |
| --- | --- | --- | --- |
| EMAIL_ADDRESS | External review | Candidate | Useful later, but can be noisy in enterprise docs. |
| PHONE_NUMBER | External review | Candidate | Needs country and formatting policy before default enablement. |
| API_KEY_OR_TOKEN | External review | Candidate | Needs app-specific allowlist, provider-specific patterns, and confidence keywords. |

## Rejected For MVP Defaults

| Pattern | Reason |
| --- | --- |
| Generic words such as confidential/internal-only/non-public | Too broad; admin-defined custom rules are safer. |
| Person/name regexes | Regex-only person detection creates high false-positive risk; reserve for Presidio. |
| Harvard ID style eight-digit identifiers | Extremely high false-positive risk outside that institution. |
| Broad API key or DB connection string regexes | Too noisy for MVP defaults; better as explicit admin-configured rules. |

## Confidence Shaping Notes

The MVP configurable rule engine supports keyword proximity confidence:

- A regex match creates candidate evidence.
- Validators such as Luhn can reject candidates before confidence scoring.
- Nearby positive keywords within a configured character window can raise confidence.
- Rules can require high confidence before redaction or blocking.

Future work should add negative keywords such as `sample`, `example`, `placeholder`, `dummy`, `mock`, `tutorial`, `demo`, and `test data` for suppression or confidence reduction.
