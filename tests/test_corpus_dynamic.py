"""Dynamic confirmation: racy cases tear under amplification; safe cases hold.

This is the hand-verified property behind M1 and the asymmetric verdicts of M5,
run here under the available (GIL) interpreter with a tiny switch interval and
yield injection. Authoritative confirmation of the freethreaded environment
requires python3.14t.
"""

import pytest

from conftest import CORPUS
from freeth.corpus_runner import load_case_module, load_manifest
from freeth.verify import _amplified

CASES = load_manifest(CORPUS / "manifest.toml")
TEAR = [c for c in CASES if c.expect_gil_low_switch == "tears"]
HOLD = [c for c in CASES if c.expect_gil_low_switch == "holds"]

_ATTEMPTS = 8


@pytest.mark.parametrize("case", TEAR, ids=[c.path for c in TEAR])
def test_racy_tears_under_amplification(case):
    mod = load_case_module(CORPUS, case)
    with _amplified():
        reproduced = any(mod.reproduce(case.threads, case.iterations) for _ in range(_ATTEMPTS))
    assert reproduced, f"{case.path} did not reproduce in {_ATTEMPTS} attempts"


@pytest.mark.parametrize("case", HOLD, ids=[c.path for c in HOLD])
def test_safe_holds(case):
    mod = load_case_module(CORPUS, case)
    with _amplified():
        # A holding case must never report a torn invariant.
        assert not mod.reproduce(case.threads, case.iterations)
