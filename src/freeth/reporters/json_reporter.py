"""json — the canonical machine contract: the raw findings array (enveloped)."""

from __future__ import annotations

from ..findings import Finding, dumps


def render(findings: list[Finding]) -> str:
    return dumps(findings)
