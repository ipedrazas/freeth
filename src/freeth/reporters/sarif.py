"""sarif — SARIF 2.1.0. The interchange format CI and agents consume natively.

``risk`` maps to SARIF level, ``assumption`` to the result message, and the
confirmation recipe + evidence travel in ``properties``.
"""

from __future__ import annotations

import json

from .. import __version__
from ..analyzer.patterns import ALL_PATTERNS
from ..findings import Finding

SARIF_VERSION = "2.1.0"
SARIF_SCHEMA = "https://json.schemastore.org/sarif-2.1.0.json"

_RISK_TO_LEVEL = {"high": "error", "medium": "warning", "low": "note"}


def _rules() -> list[dict]:
    rules = []
    for p in ALL_PATTERNS:
        rules.append(
            {
                "id": p.pattern_id,
                "name": p.pattern_id,
                "shortDescription": {"text": p.assumption[:120]},
                "fullDescription": {"text": p.assumption},
                "helpUri": "https://peps.python.org/pep-0703/",
                "properties": {"category": p.category},
            }
        )
    return sorted(rules, key=lambda r: r["id"])


def _result(f: Finding) -> dict:
    return {
        "ruleId": f.pattern_id,
        "level": _RISK_TO_LEVEL.get(f.risk, "warning"),
        "message": {"text": f.assumption},
        "partialFingerprints": {"freethId": f.id},
        "locations": [
            {
                "physicalLocation": {
                    "artifactLocation": {"uri": f.location.file},
                    "region": {
                        "startLine": f.location.start_line,
                        "startColumn": f.location.start_col + 1,
                        "endLine": f.location.end_line,
                        "endColumn": f.location.end_col + 1,
                        "snippet": {"text": f.code_span},
                    },
                }
            }
        ],
        "properties": {
            "freethId": f.id,
            "status": f.status,
            "risk": f.risk,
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
        },
    }


def render(findings: list[Finding]) -> str:
    doc = {
        "$schema": SARIF_SCHEMA,
        "version": SARIF_VERSION,
        "runs": [
            {
                "tool": {
                    "driver": {
                        "name": "freeth",
                        "informationUri": "https://peps.python.org/pep-0703/",
                        "version": __version__,
                        "rules": _rules(),
                    }
                },
                "results": [_result(f) for f in findings],
            }
        ],
    }
    return json.dumps(doc, indent=2, sort_keys=True, ensure_ascii=False)
