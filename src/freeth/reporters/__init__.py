"""Reporters are pure projections of ``list[Finding]``."""

from __future__ import annotations

from ..findings import Finding
from .json_reporter import render as _render_json
from .prompt import render as _render_prompt
from .report_md import render as _render_report
from .sarif import render as _render_sarif

FORMATS = ("json", "sarif", "report", "prompt")

_RENDERERS = {
    "json": _render_json,
    "sarif": _render_sarif,
    "report": _render_report,
    "prompt": _render_prompt,
}


def render(fmt: str, findings: list[Finding], *, root: str = ".") -> str:
    if fmt not in _RENDERERS:
        raise ValueError(f"unknown format {fmt!r}; choose from {FORMATS}")
    if fmt in {"report", "prompt"}:
        return _RENDERERS[fmt](findings, root=root)
    return _RENDERERS[fmt](findings)


__all__ = ["FORMATS", "render"]
