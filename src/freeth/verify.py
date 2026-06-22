"""Phase 2 — dynamic confirmation with asymmetric verdicts.

Confirmation answers "is this candidate a real race?" with **asymmetric**
evidence: observing the wrong answer **confirms** the bug; observing nothing
does **not** prove safety. Verdicts are only ever ``confirmed`` /
``not_reproduced`` (with the run budget shown) — never ``safe``.

This module runs *reference invariant harnesses* keyed by the finding's
``invariant_kind``. It deliberately does **not** execute the analyzed source
(that is a guardrail: the static path never runs user code). The corpus
confirmation runner (:mod:`freeth.corpus_runner`) runs each labeled case's own
harness for end-to-end evidence.

Two amplification levers per §9: drive ``sys.setswitchinterval`` very low and
inject ``time.sleep(0)`` to widen the race window. Run under two environments:

* ``gil_low_switch`` — normal interpreter, tiny switch interval (fast first pass;
  catches multi-bytecode RMW/CTA cases).
* ``freethreaded`` — actual ``python3.14t`` where incidental atomicity is gone
  (authoritative). Detected via ``sys._is_gil_enabled()``.
"""

from __future__ import annotations

import sys
import threading
import time
from contextlib import contextmanager
from dataclasses import dataclass

from .findings import Finding

# ---------------------------------------------------------------------------
# Environment
# ---------------------------------------------------------------------------


def current_environment() -> str:
    """Best-effort label for the interpreter we are running in."""
    is_gil_enabled = getattr(sys, "_is_gil_enabled", None)
    if callable(is_gil_enabled):
        if not is_gil_enabled():
            return "freethreaded"
        # GIL present but the build *supports* disabling it.
        return "gil_low_switch"
    return "gil_low_switch"


def gil_warning() -> str | None:
    """Warn if a C extension silently re-enabled the GIL on a free-threaded build."""
    is_gil_enabled = getattr(sys, "_is_gil_enabled", None)
    if callable(is_gil_enabled) and is_gil_enabled() and "t" in sys.version.lower():
        return "GIL appears re-enabled (a C extension may have requested it)."
    return None


@contextmanager
def _amplified():
    old = sys.getswitchinterval()
    try:
        sys.setswitchinterval(1e-9)  # force frequent thread switches
        yield
    finally:
        sys.setswitchinterval(old)


# ---------------------------------------------------------------------------
# Reference invariant harnesses
# ---------------------------------------------------------------------------


def _run_threads(target, n: int) -> None:
    threads = [threading.Thread(target=target) for _ in range(n)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()


def _inv_lost_update_counter(threads: int, iterations: int) -> bool:
    """Returns True if a dropped write was observed (the bug reproduced)."""
    state = {"counter": 0}

    def worker():
        for _ in range(iterations):
            tmp = state["counter"]
            time.sleep(0)  # widen the load→store window
            state["counter"] = tmp + 1

    _run_threads(worker, threads)
    return state["counter"] != threads * iterations


def _inv_lost_update_membership(threads: int, iterations: int) -> bool:
    bucket: list[int] = []

    def worker():
        for i in range(iterations):
            tmp = list(bucket)
            time.sleep(0)
            tmp.append(i)
            bucket[:] = tmp  # racy publish

    _run_threads(worker, threads)
    return len(bucket) != threads * iterations


def _inv_double_init(threads: int, iterations: int) -> bool:
    state = {"inst": None, "constructed": 0}
    lock = threading.Lock()

    def worker():
        for _ in range(iterations):
            with lock:
                state["inst"] = None  # reset to re-expose the window
            if state["inst"] is None:
                time.sleep(0)
                with lock:
                    state["constructed"] += 1
                state["inst"] = object()

    _run_threads(worker, threads)
    # More constructions than reset rounds means the init raced.
    return state["constructed"] > iterations


def _inv_double_act(threads: int, iterations: int) -> bool:
    d: dict[int, int] = {}
    acted = {"count": 0}

    def worker():
        for _ in range(iterations):
            if 0 not in d:
                time.sleep(0)
                acted["count"] += 1
                d[0] = 1
            d.pop(0, None)

    _run_threads(worker, threads)
    # The action ran more than the number of (re)insert windows would allow if
    # the check-then-act were atomic.
    return acted["count"] > iterations


_HARNESSES = {
    "lost_update_counter": _inv_lost_update_counter,
    "lost_update_membership": _inv_lost_update_membership,
    "double_init": _inv_double_init,
    "double_act": _inv_double_act,
    # precondition_violated shares the check-then-act window.
    "precondition_violated": _inv_double_act,
}


# ---------------------------------------------------------------------------
# Verdicts
# ---------------------------------------------------------------------------


@dataclass
class VerifyReport:
    finding_id: str
    pattern_id: str
    invariant_kind: str
    environment: str
    verdict: str  # confirmed | not_reproduced
    runs: int
    reproduced_runs: int
    note: str = ""

    def to_text(self) -> str:
        lines = [
            f"finding:     {self.finding_id} ({self.pattern_id})",
            f"invariant:   {self.invariant_kind}",
            f"environment: {self.environment}",
            f"verdict:     {self.verdict}",
            f"evidence:    reproduced {self.reproduced_runs}/{self.runs} run(s)",
        ]
        if self.note:
            lines.append(f"note:        {self.note}")
        warn = gil_warning()
        if warn:
            lines.append(f"warning:     {warn}")
        return "\n".join(lines)


def run_invariant(
    invariant_kind: str,
    *,
    thread_count: int,
    iterations: int,
    runs: int = 1,
) -> tuple[int, str]:
    """Run the reference harness ``runs`` times. Returns (reproduced_count, note)."""
    harness = _HARNESSES.get(invariant_kind)
    if harness is None:
        return 0, (
            f"no reference harness for invariant {invariant_kind!r}; this is a "
            "flag-only / case-specific pattern — confirm by hand."
        )
    reproduced = 0
    with _amplified():
        for _ in range(runs):
            if harness(thread_count, iterations):
                reproduced += 1
    return reproduced, ""


def verify_finding(finding: Finding, *, runs: int = 1) -> VerifyReport:
    recipe = finding.confirmation_recipe
    # Keep reference runs cheap; the recipe's full budget is for the real code.
    thread_count = recipe.suggested_thread_count
    iterations = min(recipe.suggested_iterations, 2000)
    reproduced, note = run_invariant(
        recipe.invariant_kind,
        thread_count=thread_count,
        iterations=iterations,
        runs=runs,
    )
    verdict = "confirmed" if reproduced > 0 else "not_reproduced"
    return VerifyReport(
        finding_id=finding.id,
        pattern_id=finding.pattern_id,
        invariant_kind=recipe.invariant_kind,
        environment=current_environment(),
        verdict=verdict,
        runs=runs,
        reproduced_runs=reproduced,
        note=note
        or (
            "reference invariant for this pattern class; authoritative "
            "confirmation runs the real code under python3.14t."
        ),
    )
