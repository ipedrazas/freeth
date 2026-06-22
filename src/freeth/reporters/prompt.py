"""prompt — a paste-ready agent task.

A thin convenience layer over the findings: it carries the structured data
(IDs, recipes, evidence) so a coding agent can (a) confirm candidates
dynamically and (b) propose remediation for confirmed ones. It must not replace
the structured data with prose.
"""

from __future__ import annotations

import json

from ..findings import Finding


def render(findings: list[Finding], *, root: str = ".") -> str:
    lines: list[str] = []
    lines.append("# Task: confirm and remediate free-threading candidates")
    lines.append("")
    lines.append(
        "`freeth` statically flagged the locations below as relying on "
        "GIL-provided incidental atomicity. These are **candidates**, not "
        'confirmed races. Do not mark anything "safe".'
    )
    lines.append("")
    lines.append("## Your job")
    lines.append("")
    lines.append(
        "1. For each candidate, build the dynamic confirmation described by its "
        "`confirmation_recipe`: run the invariant under N threads × M iterations "
        "in the listed environments (`gil_low_switch`, then `freethreaded` / "
        "`python3.14t`). Amplify with a tiny `sys.setswitchinterval` and/or a "
        "`time.sleep(0)` inside the compound operation."
    )
    lines.append(
        "2. Record the verdict as `confirmed` (you observed the wrong answer) or "
        "`not_reproduced` (within the stated run budget) — never `safe`."
    )
    lines.append(
        "3. For `confirmed` candidates, propose a remediation following the hint, "
        "and re-run the invariant to show it now holds."
    )
    lines.append("")
    lines.append(f"Audited path: `{root}`  ·  {len(findings)} candidate(s).")
    lines.append("")
    lines.append("## Candidates (structured)")
    lines.append("")
    lines.append("```json")
    payload = {
        "candidates": [
            {
                "id": f.id,
                "pattern_id": f.pattern_id,
                "risk": f.risk,
                "location": {
                    "file": f.location.file,
                    "start_line": f.location.start_line,
                    "end_line": f.location.end_line,
                },
                "code_span": f.code_span,
                "assumption": f.assumption,
                "evidence": {
                    "shared_scope": f.evidence.shared_scope,
                    "reachable_from_thread": f.evidence.reachable_from_thread,
                    "lock_in_scope": f.evidence.lock_in_scope,
                    "written_elsewhere": f.evidence.written_elsewhere,
                },
                "confirmation_recipe": {
                    "invariant_kind": f.confirmation_recipe.invariant_kind,
                    "suggested_thread_count": f.confirmation_recipe.suggested_thread_count,
                    "suggested_iterations": f.confirmation_recipe.suggested_iterations,
                    "environments": list(f.confirmation_recipe.environments),
                    "notes": f.confirmation_recipe.notes,
                },
                "remediation_hint": f.remediation_hint,
            }
            for f in findings
        ]
    }
    lines.append(json.dumps(payload, indent=2, ensure_ascii=False))
    lines.append("```")
    lines.append("")
    return "\n".join(lines)
