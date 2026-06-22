"""freeth.toml configuration."""

from __future__ import annotations

import sys
from dataclasses import dataclass, field
from pathlib import Path

if sys.version_info >= (3, 11):
    import tomllib
else:  # pragma: no cover
    import tomli as tomllib

DEFAULT_CONFIG_NAME = "freeth.toml"

DEFAULT_TOML = """\
# freeth configuration. See https://peps.python.org/pep-0703/

[freeth]
# Patterns to run. Empty / omitted means all.
enabled = ["RMW001", "CTA001", "LAZY001", "CACHE001", "LOCK001"]

# Extra bare callable names to treat as thread entry-point targets,
# for thread starts freeth cannot resolve statically.
thread_entry_hints = []

# Glob patterns (relative to the audit root) to skip.
ignore = ["**/tests/**", "**/test_*.py"]

[freeth.risk]
# Minimum risk to include in output: low | medium | high.
threshold = "low"
"""


@dataclass
class Config:
    enabled: list[str] = field(default_factory=list)
    thread_entry_hints: list[str] = field(default_factory=list)
    ignore: list[str] = field(default_factory=list)
    risk_threshold: str = "low"

    @classmethod
    def load(cls, path: str | Path | None) -> Config:
        if path is None:
            return cls()
        p = Path(path)
        if not p.exists():
            raise FileNotFoundError(f"config not found: {p}")
        data = tomllib.loads(p.read_text(encoding="utf-8"))
        section = data.get("freeth", {})
        risk = section.get("risk", {})
        return cls(
            enabled=list(section.get("enabled", [])),
            thread_entry_hints=list(section.get("thread_entry_hints", [])),
            ignore=list(section.get("ignore", [])),
            risk_threshold=risk.get("threshold", "low"),
        )
