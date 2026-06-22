"""The finding schema — the contract.

A :class:`Finding` is the unit of output. Reporters are pure projections of
``list[Finding]``. The schema is versioned (:data:`SCHEMA_VERSION`); bump it on
any breaking change and keep reporters in sync.

Determinism is a tested property: same input bytes must produce byte-identical
output. That is enforced here by

* canonical ordering (:func:`finalize`),
* stable IDs that hash the *normalized* code span and an occurrence index
  rather than absolute line numbers (so a comment added at the top of a file
  does not renumber every finding), and
* sorted-key JSON serialization (:func:`dumps`).
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import asdict, dataclass
from typing import Any

from . import SCHEMA_VERSION

# ---------------------------------------------------------------------------
# Controlled vocabularies
# ---------------------------------------------------------------------------

# Never add "safe" / "clean": epistemic honesty is non-negotiable.
STATUSES = ("candidate", "confirmed", "not_reproduced")
RISKS = ("high", "medium", "low")
SHARED_SCOPES = (
    "module_global",
    "thread_arg",
    "closure_capture",
    "class_attr",
    "instance_attr",
)

_ID_LENGTH = 12
_WS = re.compile(r"\s+")


# ---------------------------------------------------------------------------
# Schema dataclasses
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Location:
    file: str
    start_line: int
    start_col: int
    end_line: int
    end_col: int


@dataclass(frozen=True)
class Evidence:
    shared_scope: str
    reachable_from_thread: bool
    lock_in_scope: bool
    written_elsewhere: bool


@dataclass(frozen=True)
class ConfirmationRecipe:
    invariant_kind: str
    suggested_thread_count: int
    suggested_iterations: int
    environments: tuple[str, ...]
    notes: str


@dataclass
class Finding:
    pattern_id: str
    category: str
    location: Location
    code_span: str
    assumption: str
    evidence: Evidence
    confirmation_recipe: ConfirmationRecipe
    remediation_hint: str
    risk: str = "medium"
    status: str = "candidate"
    schema_version: str = SCHEMA_VERSION
    # Computed by :func:`finalize`; empty until then.
    id: str = ""

    def __post_init__(self) -> None:
        if self.status not in STATUSES:
            raise ValueError(f"invalid status {self.status!r}; allowed: {STATUSES}")
        if self.risk not in RISKS:
            raise ValueError(f"invalid risk {self.risk!r}; allowed: {RISKS}")
        if self.evidence.shared_scope not in SHARED_SCOPES:
            raise ValueError(
                f"invalid shared_scope {self.evidence.shared_scope!r}; allowed: {SHARED_SCOPES}"
            )

    # -- serialization ------------------------------------------------------

    def to_dict(self) -> dict[str, Any]:
        """Render to a plain dict in canonical key order."""
        d = asdict(self)
        # Normalize tuples to lists for JSON.
        d["confirmation_recipe"]["environments"] = list(self.confirmation_recipe.environments)
        return {
            "schema_version": d["schema_version"],
            "id": d["id"],
            "pattern_id": d["pattern_id"],
            "category": d["category"],
            "status": d["status"],
            "risk": d["risk"],
            "location": d["location"],
            "code_span": d["code_span"],
            "assumption": d["assumption"],
            "evidence": d["evidence"],
            "confirmation_recipe": d["confirmation_recipe"],
            "remediation_hint": d["remediation_hint"],
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> Finding:
        return cls(
            pattern_id=d["pattern_id"],
            category=d["category"],
            location=Location(**d["location"]),
            code_span=d["code_span"],
            assumption=d["assumption"],
            evidence=Evidence(**d["evidence"]),
            confirmation_recipe=ConfirmationRecipe(
                invariant_kind=d["confirmation_recipe"]["invariant_kind"],
                suggested_thread_count=d["confirmation_recipe"]["suggested_thread_count"],
                suggested_iterations=d["confirmation_recipe"]["suggested_iterations"],
                environments=tuple(d["confirmation_recipe"]["environments"]),
                notes=d["confirmation_recipe"]["notes"],
            ),
            remediation_hint=d["remediation_hint"],
            risk=d.get("risk", "medium"),
            status=d.get("status", "candidate"),
            schema_version=d.get("schema_version", SCHEMA_VERSION),
            id=d.get("id", ""),
        )


# ---------------------------------------------------------------------------
# Stable IDs & canonicalization
# ---------------------------------------------------------------------------


def normalize_relpath(path: str) -> str:
    """Forward-slash, no leading ``./`` — OS-independent."""
    return path.replace("\\", "/").lstrip("./") or path.replace("\\", "/")


def normalize_code_span(span: str) -> str:
    """Collapse whitespace so unrelated reformatting does not change the ID."""
    return _WS.sub(" ", span).strip()


def compute_id(relpath: str, pattern_id: str, code_span: str, occurrence_index: int) -> str:
    """Stable short hash.

    ``id = short_hash(normalized_relpath + pattern_id + normalized_code_span +
    occurrence_index)``. Deliberately omits absolute line numbers so that edits
    elsewhere in the file do not renumber findings.
    """
    payload = "\x00".join(
        (
            normalize_relpath(relpath),
            pattern_id,
            normalize_code_span(code_span),
            str(occurrence_index),
        )
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:_ID_LENGTH]


def _sort_key(f: Finding) -> tuple:
    loc = f.location
    return (
        normalize_relpath(loc.file),
        loc.start_line,
        loc.start_col,
        f.pattern_id,
        normalize_code_span(f.code_span),
    )


def finalize(findings: list[Finding]) -> list[Finding]:
    """Assign occurrence indices + stable IDs and return canonical ordering.

    Occurrence index disambiguates identical (file, pattern, span) tuples and is
    assigned in source order, so two ``self.counter += 1`` lines in one file get
    distinct, stable IDs.
    """
    ordered = sorted(findings, key=_sort_key)
    counters: dict[tuple[str, str, str], int] = {}
    for f in ordered:
        key = (
            normalize_relpath(f.location.file),
            f.pattern_id,
            normalize_code_span(f.code_span),
        )
        idx = counters.get(key, 0)
        counters[key] = idx + 1
        f.id = compute_id(f.location.file, f.pattern_id, f.code_span, idx)
    # Re-sort to make ID a tiebreaker for fully-identical sort keys.
    ordered.sort(key=lambda f: (*_sort_key(f), f.id))
    return ordered


def dumps(findings: list[Finding], *, indent: int = 2) -> str:
    """Canonical JSON envelope. Byte-identical for identical inputs."""
    payload = {
        "schema_version": SCHEMA_VERSION,
        "findings": [f.to_dict() for f in findings],
    }
    return json.dumps(payload, indent=indent, sort_keys=False, ensure_ascii=False)


def loads(text: str) -> list[Finding]:
    payload = json.loads(text)
    return [Finding.from_dict(d) for d in payload["findings"]]
