import json

from conftest import FIXTURES, GOLDEN
from freeth.analyzer import analyze_source
from freeth.findings import finalize
from freeth.reporters import FORMATS, render
from freeth.reporters.sarif import SARIF_VERSION


def _findings():
    return finalize(analyze_source((FIXTURES / "sample.py").read_text(), "sample.py"))


def _golden(fmt):
    ext = {"json": "json", "sarif": "sarif", "report": "md", "prompt": "md"}[fmt]
    return (GOLDEN / f"{fmt}.{ext}").read_text()


def test_all_formats_match_golden():
    findings = _findings()
    for fmt in FORMATS:
        assert render(fmt, findings, root="sample.py") == _golden(fmt), f"{fmt} drift"


def test_json_is_valid_and_schema_versioned():
    payload = json.loads(render("json", _findings()))
    assert payload["schema_version"] == "1.0"
    assert all("id" in f and f["status"] == "candidate" for f in payload["findings"])


def test_sarif_structure():
    doc = json.loads(render("sarif", _findings()))
    assert doc["version"] == SARIF_VERSION
    assert doc["$schema"].endswith("sarif-2.1.0.json")
    run = doc["runs"][0]
    assert run["tool"]["driver"]["name"] == "freeth"
    assert run["tool"]["driver"]["rules"]
    for res in run["results"]:
        assert res["ruleId"]
        assert res["level"] in {"error", "warning", "note"}
        assert res["message"]["text"]
        assert res["locations"][0]["physicalLocation"]["region"]["startLine"] >= 1
        assert res["properties"]["confirmation_recipe"]["invariant_kind"]


def test_report_never_says_safe():
    text = render("report", _findings(), root="x")
    lowered = text.lower()
    # The report may deny safety ("verdicts of safety") but must never assert it.
    assert "is safe" not in lowered
    assert "no issues" not in lowered
    assert "candidate" in lowered


def test_empty_report_does_not_claim_safety():
    text = render("report", [], root="x")
    assert "not** a statement of safety" in text or "not a statement of safety" in text


def test_prompt_carries_structured_data():
    text = render("prompt", _findings(), root="x")
    start = text.index("```json") + len("```json")
    end = text.index("```", start)
    payload = json.loads(text[start:end])
    assert payload["candidates"]
    assert all("confirmation_recipe" in c and "id" in c for c in payload["candidates"])
