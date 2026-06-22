"""Recipe registry. Adding a pattern = adding a module and listing it here."""

from __future__ import annotations

from .base import Pattern
from .cache import CACHE001
from .cta import CTA001
from .lazy import LAZY001
from .lock_consistency import LOCK001
from .rmw import RMW001

# Order is for discovery only; output ordering is canonicalized in findings.finalize.
ALL_PATTERNS: list[Pattern] = [
    RMW001(),
    CTA001(),
    LAZY001(),
    CACHE001(),
    LOCK001(),
]

PATTERNS_BY_ID = {p.pattern_id: p for p in ALL_PATTERNS}

__all__ = [
    "Pattern",
    "ALL_PATTERNS",
    "PATTERNS_BY_ID",
    "RMW001",
    "CTA001",
    "LAZY001",
    "CACHE001",
    "LOCK001",
]
