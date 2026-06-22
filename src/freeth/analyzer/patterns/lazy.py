"""LAZY001 — lazy init / singleton without a lock.

Shape: ``if _inst is None: _inst = ...`` on a shared name (module global,
``self.X`` or ``cls.X``) with no lock in scope. Under free-threading two threads
can both observe ``None`` and both run the initializer, yielding duplicate
singletons / lost setup.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import libcst as cst

from ...recipes import recipe_for
from .base import ContextVisitor, Pattern

if TYPE_CHECKING:
    from ..context import ModuleContext

_ASSUMPTION = (
    "Lazy initialization guarded only by an `is None` check relies on the GIL to "
    "keep two threads from both seeing the unset value. Under free-threading the "
    "check and the assignment can interleave, running the initializer twice."
)
_REMEDIATION = (
    "Use double-checked locking with a threading.Lock, initialize eagerly at "
    "import time, or use functools.cache / a module-level constant."
)


def _is_none(expr: cst.BaseExpression) -> bool:
    return isinstance(expr, cst.Name) and expr.value == "None"


def _none_check_target(test: cst.BaseExpression):
    """If `test` is `X is None` / `X == None`, return the target ('name'|'self', key)."""
    if not isinstance(test, cst.Comparison) or len(test.comparisons) != 1:
        return None
    comp = test.comparisons[0]
    if not isinstance(comp.operator, (cst.Is, cst.Equal)):
        return None
    if not _is_none(comp.comparator):
        return None
    left = test.left
    if isinstance(left, cst.Name):
        return ("name", left.value)
    if (
        isinstance(left, cst.Attribute)
        and isinstance(left.value, cst.Name)
        and left.value.value in {"self", "cls"}
    ):
        return ("self_attr", left.attr.value)
    return None


class LAZY001(Pattern):
    pattern_id = "LAZY001"
    assumption = _ASSUMPTION
    remediation_hint = _REMEDIATION

    def find(self, ctx: ModuleContext) -> list[Finding]:  # noqa: F821
        v = _Visitor(ctx, self)
        ctx.wrapper.module.visit(v)
        return v.findings


class _Visitor(ContextVisitor):
    def __init__(self, ctx: ModuleContext, pattern: LAZY001) -> None:
        super().__init__(ctx)
        self.pattern = pattern

    def visit_If(self, node: cst.If) -> None:
        target = _none_check_target(node.test)
        if target is None:
            return
        kind, key = target
        # The body must assign to the same target (an actual init).
        if not _body_assigns(node.body, kind, key):
            return
        classification = (
            self.classify_self_attr(key) if kind == "self_attr" else self.classify_name(key)
        )
        if not self.gate(classification):
            return
        self.emit(
            node,
            pattern=self.pattern,
            classification=classification,
            recipe=recipe_for("double_init"),
        )


def _body_assigns(body: cst.BaseSuite, kind: str, key: str) -> bool:
    found = {"hit": False}

    class _C(cst.CSTVisitor):
        def visit_Assign(self, node: cst.Assign) -> None:
            for t in node.targets:
                if _matches(t.target, kind, key):
                    found["hit"] = True

        def visit_AnnAssign(self, node: cst.AnnAssign) -> None:
            if node.value is not None and _matches(node.target, kind, key):
                found["hit"] = True

    body.visit(_C())
    return found["hit"]


def _matches(target: cst.BaseExpression, kind: str, key: str) -> bool:
    if kind == "name":
        return isinstance(target, cst.Name) and target.value == key
    return (
        isinstance(target, cst.Attribute)
        and isinstance(target.value, cst.Name)
        and target.value.value in {"self", "cls"}
        and target.attr.value == key
    )
