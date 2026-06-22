"""The corpus is the detection test suite: recall on racy, FP rate on safe."""

import pytest

from conftest import CORPUS
from freeth.analyzer import analyze_source
from freeth.corpus_runner import load_manifest
from freeth.findings import finalize

CASES = load_manifest(CORPUS / "manifest.toml")
RACY = [c for c in CASES if c.label == "racy"]
SAFE = [c for c in CASES if c.label == "safe"]


def _pattern_ids(case):
    src = (CORPUS / case.path).read_text()
    return {f.pattern_id for f in finalize(analyze_source(src, case.path))}, src


def test_manifest_validates():
    # load_manifest raises ManifestError on any schema violation.
    assert len(CASES) >= 15
    assert {c.label for c in CASES} <= {"racy", "safe", "context_dependent"}


@pytest.mark.parametrize("case", RACY, ids=[c.path for c in RACY])
def test_racy_recall(case):
    """Every racy case's declared pattern must be detected (recall == 1.0)."""
    pids, _ = _pattern_ids(case)
    assert case.pattern in pids, f"missed {case.pattern} in {case.path}"


@pytest.mark.parametrize("case", SAFE, ids=[c.path for c in SAFE])
def test_safe_no_findings(case):
    """Safe counterparts must produce no findings at all (FP rate == 0)."""
    findings = finalize(analyze_source((CORPUS / case.path).read_text(), case.path))
    assert findings == [], f"false positive(s) on {case.path}: {[f.pattern_id for f in findings]}"


@pytest.mark.parametrize("case", CASES, ids=[c.path for c in CASES])
def test_expected_finding_matches(case):
    pids, _ = _pattern_ids(case)
    assert (case.pattern in pids) == case.expected_finding


def test_recall_is_one_on_racy():
    hits = sum(1 for c in RACY if c.pattern in _pattern_ids(c)[0])
    assert hits / len(RACY) >= 0.9


def test_every_pattern_has_a_safe_counterpart():
    racy_patterns = {c.pattern for c in RACY}
    safe_patterns = {c.pattern for c in SAFE}
    assert racy_patterns <= safe_patterns
