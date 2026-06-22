"""report — human Markdown triage. An inventory and map, not a flat warning list.

Groups by module with a blast-radius sense and ranks candidates by risk. Per the
guardrails it never uses the word "safe": every location is a *candidate*.
"""

from __future__ import annotations

from collections import Counter, defaultdict

from ..analyzer.patterns import PATTERNS_BY_ID
from ..findings import Finding

_RISK_WEIGHT = {"high": 3, "medium": 2, "low": 1}
_RISK_ORDER = {"high": 0, "medium": 1, "low": 2}
# Scopes whose blast radius is widest first (shared cache > worker > init path).
_SCOPE_WEIGHT = {
    "module_global": 3,
    "class_attr": 3,
    "thread_arg": 2,
    "closure_capture": 2,
    "instance_attr": 1,
}


def _blast_radius(findings: list[Finding]) -> int:
    return sum(
        _RISK_WEIGHT[f.risk] + _SCOPE_WEIGHT.get(f.evidence.shared_scope, 0) for f in findings
    )


def _finding_sort_key(f: Finding):
    return (_RISK_ORDER[f.risk], f.location.start_line, f.id)


def render(findings: list[Finding], *, root: str = ".") -> str:
    lines: list[str] = []
    lines.append("# freeth — free-threading triage report")
    lines.append("")
    lines.append(f"Audited: `{root}`")
    lines.append("")

    if not findings:
        lines.append(
            "No candidate patterns matched. This is **not** a statement of safety: "
            "the static pass only reports patterns it recognizes, and absence of a "
            "candidate is not evidence of correctness under free-threading."
        )
        lines.append("")
        return "\n".join(lines)

    # -- summary --------------------------------------------------------
    lines.append(
        f"**{len(findings)} candidate(s)** found. None are verdicts of "
        "safety; each is a location to confirm dynamically."
    )
    lines.append("")

    by_pattern = Counter(f.pattern_id for f in findings)
    by_scope = Counter(f.evidence.shared_scope for f in findings)
    by_risk = Counter(f.risk for f in findings)

    lines.append("## Summary")
    lines.append("")
    lines.append(
        "By risk: " + ", ".join(f"{r}: {by_risk.get(r, 0)}" for r in ("high", "medium", "low"))
    )
    lines.append("")
    lines.append("| Pattern | Count | Description |")
    lines.append("|---------|-------|-------------|")
    for pid in sorted(by_pattern):
        desc = PATTERNS_BY_ID[pid].assumption.split(".")[0] if pid in PATTERNS_BY_ID else ""
        lines.append(f"| `{pid}` | {by_pattern[pid]} | {desc} |")
    lines.append("")
    lines.append("| Shared scope | Count |")
    lines.append("|--------------|-------|")
    for scope in sorted(by_scope, key=lambda s: -_SCOPE_WEIGHT.get(s, 0)):
        lines.append(f"| `{scope}` | {by_scope[scope]} |")
    lines.append("")

    # -- clustering by module, ranked by blast radius -------------------
    by_module: dict[str, list[Finding]] = defaultdict(list)
    for f in findings:
        by_module[f.location.file].append(f)

    ranked_modules = sorted(
        by_module.items(),
        key=lambda kv: (-_blast_radius(kv[1]), kv[0]),
    )

    lines.append("## Candidates by module (ranked by blast radius)")
    lines.append("")
    for module, mod_findings in ranked_modules:
        lines.append(f"### `{module}`  ·  blast-radius {_blast_radius(mod_findings)}")
        lines.append("")
        for f in sorted(mod_findings, key=_finding_sort_key):
            lines.extend(_render_finding(f))
        lines.append("")

    return "\n".join(lines)


def _render_finding(f: Finding) -> list[str]:
    loc = f.location
    out = [
        f"- **`{f.pattern_id}`** · risk **{f.risk}** · `{f.id}` "
        f"— line {loc.start_line}:{loc.start_col}",
        f"  - `{f.code_span}`",
        f"  - scope: `{f.evidence.shared_scope}` · "
        f"reachable_from_thread: {str(f.evidence.reachable_from_thread).lower()} · "
        f"lock_in_scope: {str(f.evidence.lock_in_scope).lower()} · "
        f"written_elsewhere: {str(f.evidence.written_elsewhere).lower()}",
        f"  - {f.assumption}",
        f"  - _remediation_: {f.remediation_hint}",
    ]
    return out
