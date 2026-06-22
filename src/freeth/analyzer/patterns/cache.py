"""CACHE001 — mutable container used as a shared cache, mutated outside a lock.

Shapes: ``d[k] = v``, ``del d[k]``, and mutating method calls (``append``,
``add``, ``update``, ``pop``, ``setdefault``, …) on a shared dict/set/list when
no lock is in scope. Concurrent mutation can trigger a resize/rehash mid-update
and drop entries, or corrupt internal state.

Membership-guarded subscript writes (``if k not in d: d[k] = ...``) are deferred
to CTA001 to avoid double-reporting the same logical bug.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import libcst as cst

from ...recipes import recipe_for
from .base import ContextVisitor, Pattern

if TYPE_CHECKING:
    from ..context import ModuleContext

_MUTATORS = {
    "append",
    "extend",
    "insert",
    "add",
    "update",
    "pop",
    "popitem",
    "clear",
    "remove",
    "discard",
}
# Note: dict.setdefault is deliberately excluded — it is the atomic remedy CTA001
# recommends, so flagging it would flag the fix.

_ASSUMPTION = (
    "A shared mutable container (dict/set/list) used as a cache is mutated "
    "without a lock. The GIL currently serializes the individual C-level "
    "mutations; under free-threading concurrent mutations can interleave with a "
    "resize/rehash and lose updates or corrupt the container."
)
_REMEDIATION = (
    "Guard all mutations of the shared container with a single threading.Lock, "
    "or use a thread-safe structure (queue.Queue, or a lock-wrapped wrapper)."
)


def _container_target(expr: cst.BaseExpression):
    if isinstance(expr, cst.Name):
        return ("name", expr.value)
    if (
        isinstance(expr, cst.Attribute)
        and isinstance(expr.value, cst.Name)
        and expr.value.value == "self"
    ):
        return ("self_attr", expr.attr.value)
    return None


class CACHE001(Pattern):
    pattern_id = "CACHE001"
    assumption = _ASSUMPTION
    remediation_hint = _REMEDIATION

    def find(self, ctx: ModuleContext) -> list[Finding]:  # noqa: F821
        v = _Visitor(ctx, self)
        ctx.wrapper.module.visit(v)
        return v.findings


class _Visitor(ContextVisitor):
    def __init__(self, ctx: ModuleContext, pattern: CACHE001) -> None:
        super().__init__(ctx)
        self.pattern = pattern
        # Containers currently inside an `if k (not) in d:` membership guard.
        self._guarded: list[str] = []
        self._if_guard_stack: list[str | None] = []

    # Track membership guards so CTA001 owns those subscript writes.
    def visit_If(self, node: cst.If) -> None:
        guarded = self._membership_container(node.test)
        self._if_guard_stack.append(guarded)
        if guarded is not None:
            self._guarded.append(guarded)

    def leave_If(self, node: cst.If) -> None:
        if self._if_guard_stack.pop() is not None:
            self._guarded.pop()

    @staticmethod
    def _membership_container(test: cst.BaseExpression) -> str | None:
        if not isinstance(test, cst.Comparison) or len(test.comparisons) != 1:
            return None
        if not isinstance(test.comparisons[0].operator, (cst.In, cst.NotIn)):
            return None
        target = _container_target(test.comparisons[0].comparator)
        return target[1] if target else None

    # d[k] = v
    def visit_Assign(self, node: cst.Assign) -> None:
        if len(node.targets) != 1:
            return
        target = node.targets[0].target
        if not isinstance(target, cst.Subscript):
            return
        self._maybe_emit(node, target.value)

    # del d[k]
    def visit_Del(self, node: cst.Del) -> None:
        if isinstance(node.target, cst.Subscript):
            self._maybe_emit(node, node.target.value)

    # d.append(...), d.add(...), ...
    def visit_Call(self, node: cst.Call) -> None:
        func = node.func
        if isinstance(func, cst.Attribute) and func.attr.value in _MUTATORS:
            self._maybe_emit(node, func.value)

    def _maybe_emit(self, node: cst.CSTNode, container: cst.BaseExpression) -> None:
        if self.lock_in_scope:
            return  # mutating under a lock is the intended path; LOCK001 covers misuse
        target = _container_target(container)
        if target is None:
            return
        kind, key = target
        if key in self._guarded:
            return  # deferred to CTA001
        classification = (
            self.classify_self_attr(key) if kind == "self_attr" else self.classify_name(key)
        )
        if not self.gate(classification):
            return
        self.emit(
            node,
            pattern=self.pattern,
            classification=classification,
            recipe=recipe_for("lost_update_membership"),
        )
