"""RMW001 — read-modify-write on shared state.

Shapes: ``x += 1``, ``self.x += 1``, ``d[k] += 1``, and the desugared
``x = x + 1`` form, where the target is module-global or escapes to a thread.

A read-modify-write compiles to load + op + store. The GIL happens to keep
those three bytecodes from interleaving today; under free-threading it does not,
so concurrent increments drop updates.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import libcst as cst

from ...recipes import recipe_for
from .base import ContextVisitor, Pattern

if TYPE_CHECKING:
    from ..context import ModuleContext

_ASSUMPTION = (
    "Read-modify-write on a shared value relies on the GIL keeping load+op+store "
    "from interleaving. Under free-threading this sequence is not atomic, so "
    "concurrent updates can be lost."
)
_REMEDIATION = (
    "Guard the read-modify-write with a threading.Lock, or use an atomic "
    "alternative (e.g. itertools.count(), a queue.Queue, or collections.Counter "
    "behind a lock)."
)


class RMW001(Pattern):
    pattern_id = "RMW001"
    assumption = _ASSUMPTION
    remediation_hint = _REMEDIATION

    def find(self, ctx: ModuleContext) -> list[Finding]:  # noqa: F821
        v = _Visitor(ctx, self)
        ctx.wrapper.module.visit(v)
        return v.findings


def _base_name(expr: cst.BaseExpression) -> str | None:
    if isinstance(expr, cst.Name):
        return expr.value
    if isinstance(expr, cst.Subscript):
        return _base_name(expr.value)
    if isinstance(expr, cst.Attribute):
        return _base_name(expr.value)
    return None


class _Visitor(ContextVisitor):
    def __init__(self, ctx: ModuleContext, pattern: RMW001) -> None:
        super().__init__(ctx)
        self.pattern = pattern

    def visit_AugAssign(self, node: cst.AugAssign) -> None:
        classification = self._classify_target(node.target)
        if self.gate(classification):
            self.emit(
                node,
                pattern=self.pattern,
                classification=classification,
                recipe=recipe_for("lost_update_counter"),
            )

    def visit_Assign(self, node: cst.Assign) -> None:
        # Desugared form: x = x + 1 / x = x - 1 / x = f(x)
        if len(node.targets) != 1:
            return
        target = node.targets[0].target
        if not isinstance(target, (cst.Name, cst.Attribute, cst.Subscript)):
            return
        target_repr = self.ctx.module.code_for_node(target).strip()
        # The RHS must read the same target back.
        if target_repr not in {
            self.ctx.module.code_for_node(n).strip() for n in _expr_subtargets(node.value)
        }:
            return
        classification = self._classify_target(target)
        if self.gate(classification):
            self.emit(
                node,
                pattern=self.pattern,
                classification=classification,
                recipe=recipe_for("lost_update_counter"),
            )

    def _classify_target(self, target: cst.BaseExpression):
        # self.attr
        if (
            isinstance(target, cst.Attribute)
            and isinstance(target.value, cst.Name)
            and target.value.value == "self"
        ):
            return self.classify_self_attr(target.attr.value)
        # bare name
        if isinstance(target, cst.Name):
            return self.classify_name(target.value)
        # d[k] or obj.attr — classify the root container/object name
        root = _base_name(target)
        if root is not None and root != "self":
            return self.classify_name(root)
        return None


def _expr_subtargets(expr: cst.BaseExpression) -> list[cst.BaseExpression]:
    """Names/attributes/subscripts appearing in an RHS expression."""
    out: list[cst.BaseExpression] = []

    class _C(cst.CSTVisitor):
        def visit_Name(self, node: cst.Name) -> None:
            out.append(node)

        def visit_Attribute(self, node: cst.Attribute) -> None:
            out.append(node)

        def visit_Subscript(self, node: cst.Subscript) -> None:
            out.append(node)

    expr.visit(_C())
    return out
