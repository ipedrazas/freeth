"""Confirmation invariant templates.

Each finding carries a :class:`~freeth.findings.ConfirmationRecipe` describing
how a *dynamic* pass (Phase 2, :mod:`freeth.verify`) could try to tear the
candidate apart. The recipe is data, not code — the static analyzer never
executes the analyzed program.

An invariant is a checkable *wrong-answer detector*. Observing the wrong answer
**confirms** the bug; observing nothing does **not** prove safety. Verdicts are
therefore only ever ``confirmed`` / ``not_reproduced``.
"""

from __future__ import annotations

from dataclasses import dataclass

from ..findings import ConfirmationRecipe

# Both environments per §9. ``gil_low_switch`` is a fast first pass (normal
# interpreter, tiny switch interval); ``freethreaded`` is authoritative.
DEFAULT_ENVIRONMENTS = ("gil_low_switch", "freethreaded")


@dataclass(frozen=True)
class InvariantTemplate:
    kind: str
    thread_count: int
    iterations: int
    notes: str


INVARIANTS: dict[str, InvariantTemplate] = {
    "lost_update_counter": InvariantTemplate(
        kind="lost_update_counter",
        thread_count=8,
        iterations=100_000,
        notes=(
            "N threads each perform M increments on a shared counter. "
            "Assert final value == N*M; a short value proves dropped writes."
        ),
    ),
    "double_act": InvariantTemplate(
        kind="double_act",
        thread_count=8,
        iterations=50_000,
        notes=(
            "Many threads run `if k not in d: d[k] = compute()`. Count how many "
            "times the body executes for one key; >1 proves the check-then-act "
            "raced (the action happened twice)."
        ),
    ),
    "precondition_violated": InvariantTemplate(
        kind="precondition_violated",
        thread_count=8,
        iterations=50_000,
        notes=(
            "Threads run `if k in d: use(d[k])`/`del d[k]`. Assert the value read "
            "after the guard still satisfies the precondition; a KeyError or "
            "stale value proves the window was raced."
        ),
    ),
    "double_init": InvariantTemplate(
        kind="double_init",
        thread_count=16,
        iterations=2_000,
        notes=(
            "Many threads call the lazy initializer concurrently after resetting "
            "the singleton. Count constructions / compare object identities; more "
            "than one distinct instance proves the init raced."
        ),
    ),
    "lost_update_membership": InvariantTemplate(
        kind="lost_update_membership",
        thread_count=8,
        iterations=100_000,
        notes=(
            "Threads append/add to a shared list/set/dict without a lock. Assert "
            "len(container) == total operations; a short length proves lost "
            "updates from concurrent rehash/resize."
        ),
    ),
    "case_specific": InvariantTemplate(
        kind="case_specific",
        thread_count=8,
        iterations=50_000,
        notes=(
            "Inconsistent lock discipline: the invariant depends on what the "
            "guarded attribute protects. Confirm by exercising the guarded and "
            "bare access paths concurrently and checking the attribute's own "
            "invariant."
        ),
    ),
}


def recipe_for(
    invariant_kind: str,
    *,
    thread_count: int | None = None,
    iterations: int | None = None,
    environments: tuple[str, ...] = DEFAULT_ENVIRONMENTS,
) -> ConfirmationRecipe:
    """Build a :class:`ConfirmationRecipe` from a named template."""
    try:
        tmpl = INVARIANTS[invariant_kind]
    except KeyError as exc:
        raise ValueError(f"unknown invariant kind {invariant_kind!r}") from exc
    return ConfirmationRecipe(
        invariant_kind=tmpl.kind,
        suggested_thread_count=thread_count if thread_count is not None else tmpl.thread_count,
        suggested_iterations=iterations if iterations is not None else tmpl.iterations,
        environments=environments,
        notes=tmpl.notes,
    )
