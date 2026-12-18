import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.ai import CURRENCY_RE, _extract_json, _normal_span, validate_grounding  # noqa: E402

SOURCE = "Data Analyst — Acme\nSalary: ₹12 LPA\nDeadline: October 20, 2026.\nRequired: 3 months of SQL work. Build dashboards with SQL."


def span(text: str) -> dict:
    start = SOURCE.index(text)
    return {"start": start, "end": start + len(text), "text": text}


def test_keeps_exact_spans_and_drops_fabricated_salary():
    payload = {
        "summary": {"text": "The role builds dashboards with SQL.", "source_span": span("Build dashboards with SQL.")},
        "deadline": {"text": "Deadline: October 20, 2026.", "source_span": span("Deadline: October 20, 2026.")},
    }
    clean = validate_grounding(SOURCE, payload)
    assert clean["grounded"] and clean["sourceSpans"]["summary"]["text"] == "Build dashboards with SQL."
    payload["summary"] = {"text": "Salary is $999K", "source_span": span("Data Analyst")}
    clean = validate_grounding(SOURCE, payload)
    assert clean["summary"] == "" and clean["sourceSpans"]["summary"] is None


def test_months_are_not_money():
    assert not CURRENCY_RE.search("3 months of SQL work and 5 minutes")
    assert CURRENCY_RE.search("₹12 LPA") and CURRENCY_RE.search("$999K")
    clean = validate_grounding(SOURCE, {"required": [{"text": "3 months of SQL work", "source_span": span("Required: 3 months of SQL work.")}]})
    assert clean["required"] == ["3 months of SQL work"]


def test_wrong_offsets_are_relocated_but_text_must_exist():
    copied = "Build dashboards with SQL."
    relocated = _normal_span(SOURCE, {"start": 0, "end": 3, "text": copied})
    assert relocated and SOURCE[relocated["start"] : relocated["end"]] == copied
    assert _normal_span(SOURCE, {"start": 0, "end": 4, "text": "Text that is not in the posting"}) is None


def test_json_extraction_tolerates_prose_and_fences():
    assert _extract_json('Here you go:\n```json\n{"a": 1}\n```') == {"a": 1}
