"""Drive the analyzer over source / paths and produce finalized findings."""

from __future__ import annotations

import os
from pathlib import Path

import libcst as cst

from ..findings import Finding, finalize
from .context import parse_module
from .patterns import ALL_PATTERNS, PATTERNS_BY_ID, Pattern


def _select_patterns(enabled: list[str] | None) -> list[Pattern]:
    if not enabled:
        return ALL_PATTERNS
    return [PATTERNS_BY_ID[p] for p in enabled if p in PATTERNS_BY_ID]


def analyze_source(
    source: str,
    relpath: str = "<source>",
    *,
    enabled: list[str] | None = None,
) -> list[Finding]:
    """Analyze a single source string. Findings are *not* finalized here."""
    ctx = parse_module(source, relpath)
    # Wire thread args discovered in stage 1 into the shared-state classifier.
    ctx.shared_state.thread_arg_names = set(ctx.thread_graph.thread_arg_names)
    findings: list[Finding] = []
    for pattern in _select_patterns(enabled):
        findings.extend(pattern.find(ctx))
    return findings


def _iter_py_files(root: Path, ignore: list[str] | None) -> list[Path]:
    ignore = ignore or []
    if root.is_file():
        return [root] if root.suffix == ".py" else []
    files: list[Path] = []
    for dirpath, dirnames, filenames in os.walk(root):
        # Deterministic traversal order.
        dirnames.sort()
        # Skip common noise directories.
        dirnames[:] = [
            d
            for d in dirnames
            if d not in {".git", "__pycache__", ".venv", "venv", ".tox", "build", "dist"}
        ]
        for name in sorted(filenames):
            if name.endswith(".py"):
                files.append(Path(dirpath) / name)
    return files


def analyze_path(
    path: str | os.PathLike,
    *,
    enabled: list[str] | None = None,
    ignore: list[str] | None = None,
) -> list[Finding]:
    """Analyze a file or directory tree and return finalized findings."""
    root = Path(path)
    findings: list[Finding] = []
    for file in _iter_py_files(root, ignore):
        relpath = _relpath(file, root)
        source = file.read_text(encoding="utf-8")
        try:
            findings.extend(analyze_source(source, relpath, enabled=enabled))
        except cst.ParserSyntaxError:
            # Unparseable file — skip rather than crash a whole-tree audit.
            continue
    return finalize(findings)


def _relpath(file: Path, root: Path) -> str:
    if root.is_file():
        return file.name
    try:
        return str(file.relative_to(root))
    except ValueError:
        return str(file)
