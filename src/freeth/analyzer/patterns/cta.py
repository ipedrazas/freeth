"""CTA001 — check-then-act / TOCTOU on a shared container.

Shapes: ``if k in d: <use d[k]>`` and ``if k not in d: d[k] = ...`` where ``d``
is a shared dict/set. The membership test and the action are separate
operations; under free-threading another thread can change the container in the
window between them, so the precondition the branch relied on no longer holds
when the body runs.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import libcst as cst

from ...recipes import recipe_for
from .base import ContextVisitor, Pattern

if TYPE_CHECKING:
    from ..context import ModuleContext

_ASSUMPTION = (
    "Check-then-act on a shared container relies on the GIL not interleaving the "
    "membership test and the dependent action. Under free-threading another "
    "thread can mutate the container between the check and the act (TOCTOU), so "
    "the branch precondition no longer holds."
)
_REMEDIATION = (
    "Hold a single lock across both the check and the act, or use an atomic "
    "primitive (dict.setdefault, dict.pop(k, default), or collections.defaultdict)."
)


def _container_target(comparator: cst.BaseExpression):
    """Return ('name', name) or ('self_attr', attr) for a container expr."""
    if isinstance(comparator, cst.Name):
        return ("name", comparator.value)
    if (
        isinstance(comparator, cst.Attribute)
        and isinstance(comparator.value, cst.Name)
        and comparator.value.value == "self"
    ):
        return ("self_attr", comparator.attr.value)
    return None


class CTA001(Pattern):
    pattern_id = "CTA001"
    assumption = _ASSUMPTION
    remediation_hint = _REMEDIATION

    def find(self, ctx: ModuleContext) -> list[Finding]:  # noqa: F821
        v = _Visitor(ctx, self)
        ctx.wrapper.module.visit(v)
        return v.findings


class _Visitor(ContextVisitor):
    def __init__(self, ctx: ModuleContext, pattern: CTA001) -> None:
        super().__init__(ctx)
        self.pattern = pattern

    def visit_If(self, node: cst.If) -> None:
        test = node.test
        if not isinstance(test, cst.Comparison):
            return
        if len(test.comparisons) != 1:
            return
        op = test.comparisons[0].operator
        if not isinstance(op, (cst.In, cst.NotIn)):
            return
        container = test.comparisons[0].comparator
        target = _container_target(container)
        if target is None:
            return
        kind, key = target
        classification = (
            self.classify_self_attr(key) if kind == "self_attr" else self.classify_name(key)
        )
        if not self.gate(classification):
            return
        invariant = "double_act" if isinstance(op, cst.NotIn) else "precondition_violated"
        self.emit(
            node,
            pattern=self.pattern,
            classification=classification,
            recipe=recipe_for(invariant),
        )
