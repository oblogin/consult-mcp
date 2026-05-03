"""Unit tests for parse_findings (IT-002/A-03)."""

from __future__ import annotations

from consult_mcp.tools.codereview import parse_findings

# ---- happy paths ----

def test_parse_fenced_json() -> None:
    text = """Here is the review:

```json
{
  "summary": "Found 2 issues",
  "findings": [
    {"severity": "high", "location": "foo.py:12", "title": "Race", "description": "lock missing"},
    {"severity": "low", "description": "magic number"}
  ]
}
```
"""
    parsed = parse_findings(text)
    assert parsed is not None
    assert parsed["summary"] == "Found 2 issues"
    assert len(parsed["findings"]) == 2
    assert parsed["findings"][0]["severity"] == "high"
    assert parsed["findings"][0]["title"] == "Race"
    assert parsed["findings"][1]["severity"] == "low"


def test_parse_inline_json() -> None:
    text = '{"summary":"ok","findings":[{"severity":"medium","description":"naming"}]}'
    parsed = parse_findings(text)
    assert parsed is not None
    assert parsed["findings"][0]["severity"] == "medium"


def test_parse_inline_json_with_prologue() -> None:
    """Text before the JSON object is tolerated."""
    text = (
        "Looked at the file. Here's what I found:\n"
        '{"summary":"x","findings":[{"severity":"critical","description":"SQL injection"}]}'
    )
    parsed = parse_findings(text)
    assert parsed is not None
    assert parsed["findings"][0]["severity"] == "critical"


def test_parse_handles_nested_braces_in_strings() -> None:
    """Brace-balancer must not be confused by braces inside string values."""
    text = (
        '{"summary":"Test with {braces} in summary",'
        '"findings":[{"severity":"low","description":"complex { stuff }"}]}'
    )
    parsed = parse_findings(text)
    assert parsed is not None
    assert parsed["findings"][0]["description"] == "complex { stuff }"


# ---- severity normalization ----

def test_severity_normalized_to_canonical() -> None:
    text = '{"summary":"x","findings":[{"severity":"HIGH","description":"x"}]}'
    parsed = parse_findings(text)
    assert parsed["findings"][0]["severity"] == "high"


def test_unknown_severity_becomes_info() -> None:
    text = '{"summary":"x","findings":[{"severity":"SEVERE","description":"x"}]}'
    parsed = parse_findings(text)
    assert parsed["findings"][0]["severity"] == "info"


def test_missing_severity_becomes_info() -> None:
    text = '{"summary":"x","findings":[{"description":"no severity"}]}'
    parsed = parse_findings(text)
    assert parsed["findings"][0]["severity"] == "info"


# ---- malformed handling / fallback ----

def test_invalid_json_falls_back_to_regex() -> None:
    text = (
        "[CRITICAL] SQL injection in login.py\n"
        "[HIGH] Missing CSRF token\n"
        "Some narrative line without severity\n"
        "[low] Code style nit\n"
    )
    parsed = parse_findings(text)
    assert parsed is not None
    assert len(parsed["findings"]) == 3
    severities = [f["severity"] for f in parsed["findings"]]
    assert severities == ["critical", "high", "low"]


def test_regex_fallback_handles_inline_severity_format() -> None:
    text = "**Severity: HIGH** — null pointer dereference\n**severity: low** — typo"
    parsed = parse_findings(text)
    assert parsed is not None
    assert len(parsed["findings"]) == 2
    assert parsed["findings"][0]["severity"] == "high"
    assert parsed["findings"][1]["severity"] == "low"


def test_no_findings_at_all_returns_none() -> None:
    """Plain prose without JSON or severity tags → None."""
    text = "I looked at this code and it seems fine. No issues to report."
    assert parse_findings(text) is None


def test_empty_text_returns_none() -> None:
    assert parse_findings("") is None
    assert parse_findings("   \n\n  ") is None


def test_non_string_returns_none() -> None:
    assert parse_findings(None) is None  # type: ignore[arg-type]
    assert parse_findings(42) is None  # type: ignore[arg-type]


def test_json_with_empty_findings_list_kept() -> None:
    """Valid JSON with explicit empty findings — still returned (agent said 'nothing material')."""
    text = '{"summary":"clean","findings":[]}'
    parsed = parse_findings(text)
    assert parsed is not None
    assert parsed["summary"] == "clean"
    assert parsed["findings"] == []


def test_findings_without_description_skipped() -> None:
    """Entry without description field is dropped."""
    text = (
        '{"summary":"x","findings":['
        '{"severity":"low"},'
        '{"severity":"high","description":"real one"}'
        ']}'
    )
    parsed = parse_findings(text)
    assert len(parsed["findings"]) == 1
    assert parsed["findings"][0]["description"] == "real one"


def test_optional_fields_preserved() -> None:
    text = (
        '{"summary":"x","findings":['
        '{"severity":"high","title":"T","location":"f.py:1","description":"d"}'
        ']}'
    )
    parsed = parse_findings(text)
    f = parsed["findings"][0]
    assert f["title"] == "T"
    assert f["location"] == "f.py:1"
    assert f["description"] == "d"


# ---- integration with codereview tool ----

def test_codereview_integrates_findings_parser_via_response() -> None:
    """Smoke check: parse_findings is exported from codereview module."""
    from consult_mcp.tools import codereview as cr_module
    assert callable(cr_module.parse_findings)
