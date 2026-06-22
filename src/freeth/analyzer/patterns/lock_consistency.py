"""LOCK001 — inconsistent lock discipline.

If a data attribute is accessed under a lock in at least one place and bare
(no lock) in at least one other, the bare accesses are flagged. This is a
flag-only pattern: the right invariant is case-specific (it depends on what the
guarded attribute protects), so the confirmation recipe is ``case_specific``.

We only consider attributes that are actually data (assigned somewhere), so
method calls under a lock do not masquerade as state accesses.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

import libcst as cst

from ...findings import Evidence, Finding
from ...recipes import recipe_for
from .base import ContextVisitor, Pattern, derive_risk

if TYPE_CHECKING:
    from ..context import ModuleContext

_ASSUMPTION = (
    "This attribute is guarded by a lock in some accesses but read/written bare "
    "in others. The GIL hides the inconsistency today; under free-threading the "
    "unguarded accesses race with the guarded ones, defeating the lock."
)
_REMEDIATION = (
    "Apply the lock consistently to every access of this attribute, or "
    "encapsulate the attribute behind methods that always take the lock."
)


@dataclass
class _Access:
    attr: str
    guarded: bool
    node: cst.Attribute
    func: str | None


class LOCK001(Pattern):
    pattern_id = "LOCK001"
    assumption = _ASSUMPTION
    remediation_hint = _REMEDIATION

    def find(self, ctx: ModuleContext) -> list[Finding]:
        v = _Visitor(ctx, self)
        ctx.wrapper.module.visit(v)
        return v.emit_findings()


class _Visitor(ContextVisitor):
    def __init__(self, ctx: ModuleContext, pattern: LOCK001) -> None:
        super().__init__(ctx)
        self.pattern = pattern
        # (class_path, attr) -> accesses
        self._by_attr: dict[tuple[str, str], list[_Access]] = {}

    def _class_path(self) -> str:
        return ".".join(self.class_stack)

    def visit_Attribute(self, node: cst.Attribute) -> None:
        if not (isinstance(node.value, cst.Name) and node.value.value == "self"):
            return
        if not self.class_stack:
            return
        # Initialization runs before the instance is shared; not a concurrent access.
        if self.innermost_func == "__init__":
            return
        attr = node.attr.value
        # Only data attributes; skip the lock itself and method references.
        if attr in self.ctx.shared_state.lock_attr_names:
            return
        if self.ctx.shared_state.classify_self_attr(attr) is None:
            return
        key = (self._class_path(), attr)
        self._by_attr.setdefault(key, []).append(
            _Access(attr=attr, guarded=self.lock_in_scope, node=node, func=self.innermost_func)
        )

    def emit_findings(self) -> list[Finding]:
        out: list[Finding] = []
        for (_, attr), accesses in self._by_attr.items():
            has_guarded = any(a.guarded for a in accesses)
            bare = [a for a in accesses if not a.guarded]
            if not has_guarded or not bare:
                continue
            classification = self.ctx.shared_state.classify_self_attr(attr)
            if classification is None:
                continue
            for a in bare:
                evidence = Evidence(
                    shared_scope=classification.scope,
                    reachable_from_thread=self.ctx.thread_graph.is_reachable(a.func),
                    lock_in_scope=False,
                    written_elsewhere=classification.written_elsewhere,
                )
                out.append(
                    Finding(
                        pattern_id=self.pattern.pattern_id,
                        category=self.pattern.category,
                        location=self.ctx.location(a.node),
                        code_span=self.ctx.code_span(a.node),
                        assumption=self.pattern.assumption,
                        evidence=evidence,
                        confirmation_recipe=recipe_for("case_specific"),
                        remediation_hint=self.pattern.remediation_hint,
                        # Inconsistency is itself the signal — bump a notch.
                        risk=_bump(derive_risk(evidence, classification.confidence)),
                    )
                )
        return out


def _bump(risk: str) -> str:
    return {"low": "medium", "medium": "high", "high": "high"}[risk]
