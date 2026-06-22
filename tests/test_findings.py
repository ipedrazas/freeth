import pytest

from conftest import FIXTURES
from freeth.analyzer import analyze_source
from freeth.findings import (
    ConfirmationRecipe,
    Evidence,
    Finding,
    Location,
    compute_id,
    dumps,
    finalize,
    loads,
    normalize_code_span,
)


def _finding(span="x += 1", line=1, pattern="RMW001", scope="module_global"):
    return Finding(
        pattern_id=pattern,
        category="gil-atomicity-reliance",
        location=Location("a.py", line, 0, line, len(span)),
        code_span=span,
        assumption="...",
        evidence=Evidence(scope, True, False, True),
        confirmation_recipe=ConfirmationRecipe(
            "lost_update_counter", 8, 100, ("freethreaded",), "n"
        ),
        remediation_hint="lock it",
    )


def test_invalid_status_rejected():
    # "safe" is never a permitted status — epistemic honesty guardrail.
    with pytest.raises(ValueError):
        Finding(
            pattern_id="RMW001",
            category="c",
            location=Location("a.py", 1, 0, 1, 1),
            code_span="x",
            assumption="",
            evidence=Evidence("module_global", True, False, False),
            confirmation_recipe=ConfirmationRecipe("k", 1, 1, (), ""),
            remediation_hint="",
            status="safe",
        )


def test_invalid_scope_rejected():
    with pytest.raises(ValueError):
        Finding(
            pattern_id="RMW001",
            category="c",
            location=Location("a.py", 1, 0, 1, 1),
            code_span="x",
            assumption="",
            evidence=Evidence("not_a_scope", True, False, False),
            confirmation_recipe=ConfirmationRecipe("k", 1, 1, (), ""),
            remediation_hint="",
        )


def test_normalize_code_span_collapses_whitespace():
    assert normalize_code_span("if   x\n  in d:") == "if x in d:"


def test_id_stable_and_independent_of_line_number():
    a = compute_id("pkg/a.py", "RMW001", "x += 1", 0)
    b = compute_id("pkg/a.py", "RMW001", "x  +=  1", 0)  # reformatted
    assert a == b
    # Different occurrence index => different id.
    assert compute_id("pkg/a.py", "RMW001", "x += 1", 1) != a


def test_finalize_assigns_distinct_ids_to_identical_spans():
    fs = finalize([_finding(line=1), _finding(line=5)])
    assert fs[0].id != fs[1].id
    assert all(f.id for f in fs)


def test_finalize_is_canonical_order():
    fs1 = finalize([_finding(line=5), _finding(line=1)])
    fs2 = finalize([_finding(line=1), _finding(line=5)])
    assert [f.id for f in fs1] == [f.id for f in fs2]


def test_dumps_roundtrip():
    fs = finalize([_finding()])
    text = dumps(fs)
    back = loads(text)
    assert back[0].pattern_id == "RMW001"
    assert back[0].evidence.shared_scope == "module_global"


def test_determinism_byte_identical():
    src = (FIXTURES / "sample.py").read_text()
    a = dumps(finalize(analyze_source(src, "sample.py")))
    b = dumps(finalize(analyze_source(src, "sample.py")))
    assert a == b
