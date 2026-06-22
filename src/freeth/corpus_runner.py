"""Load and validate the labeled corpus; run a case's own confirmation harness.

The corpus is the detection test suite (precision/recall is measured against it)
*and* the dynamic-confirmation evidence: each case exposes ``reproduce(threads,
iterations) -> bool`` returning True iff it observed the wrong answer. Racy cases
tear under amplification; safe cases hold.
"""

from __future__ import annotations

import importlib.util
import sys
from dataclasses import dataclass
from pathlib import Path

if sys.version_info >= (3, 11):
    import tomllib
else:  # pragma: no cover
    import tomli as tomllib

LABELS = ("racy", "safe", "context_dependent")
OUTCOMES = ("tears", "holds", "unknown")
_REQUIRED = (
    "label",
    "path",
    "pattern",
    "invariant",
    "threads",
    "iterations",
    "expected_finding",
    "expect_gil_low_switch",
    "expect_freethreaded",
)


@dataclass(frozen=True)
class Case:
    label: str
    path: str
    pattern: str
    invariant: str
    threads: int
    iterations: int
    expected_finding: bool
    expect_gil_low_switch: str
    expect_freethreaded: str


class ManifestError(ValueError):
    pass


def load_manifest(manifest_path: str | Path) -> list[Case]:
    manifest_path = Path(manifest_path)
    data = tomllib.loads(manifest_path.read_text(encoding="utf-8"))
    cases_raw = data.get("case", [])
    if not cases_raw:
        raise ManifestError("manifest contains no [[case]] entries")
    root = manifest_path.parent
    cases: list[Case] = []
    for i, c in enumerate(cases_raw):
        _validate_case(c, i, root)
        cases.append(
            Case(
                label=c["label"],
                path=c["path"],
                pattern=c["pattern"],
                invariant=c["invariant"],
                threads=int(c["threads"]),
                iterations=int(c["iterations"]),
                expected_finding=bool(c["expected_finding"]),
                expect_gil_low_switch=c["expect_gil_low_switch"],
                expect_freethreaded=c["expect_freethreaded"],
            )
        )
    return cases


def _validate_case(c: dict, i: int, root: Path) -> None:
    for key in _REQUIRED:
        if key not in c:
            raise ManifestError(f"case #{i} missing required key {key!r}")
    if c["label"] not in LABELS:
        raise ManifestError(f"case #{i}: invalid label {c['label']!r}")
    for env_key in ("expect_gil_low_switch", "expect_freethreaded"):
        if c[env_key] not in OUTCOMES:
            raise ManifestError(f"case #{i}: invalid {env_key} {c[env_key]!r}")
    if not (root / c["path"]).exists():
        raise ManifestError(f"case #{i}: file not found: {c['path']}")
    # racy must tear somewhere; safe must hold everywhere and emit nothing.
    if c["label"] == "safe":
        if c["expected_finding"]:
            raise ManifestError(f"case #{i}: safe case must not expect a finding")
        if "tears" in (c["expect_gil_low_switch"], c["expect_freethreaded"]):
            raise ManifestError(f"case #{i}: safe case must not tear")
    if c["label"] == "racy" and not c["expected_finding"]:
        raise ManifestError(f"case #{i}: racy case must expect a finding")


def load_case_module(root: Path, case: Case):
    """Import a corpus case module by path (for dynamic confirmation)."""
    file = root / case.path
    name = "freeth_corpus_" + case.path.replace("/", "_").replace(".py", "")
    spec = importlib.util.spec_from_file_location(name, file)
    if spec is None or spec.loader is None:  # pragma: no cover
        raise ImportError(f"cannot load {file}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module
