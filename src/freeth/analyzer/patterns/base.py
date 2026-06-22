"""Base machinery for pattern detectors.

A pattern is a self-contained recipe: it declares its libcst shape, the
``assumption`` text, the ``shared_scope`` it cares about, a confirmation recipe
template, and a remediation hint. Adding a pattern = adding one module here and
registering it; nothing else changes.

:class:`ContextVisitor` tracks the lexical context every detector needs:
enclosing functions/classes (for reachability + closure capture) and enclosing
lock-guarded ``with`` blocks (for ``lock_in_scope``).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import libcst as cst

from ...findings import Evidence, Finding
from ..shared_state import SharedClassification

if TYPE_CHECKING:
    from ..context import ModuleContext

_CONFIDENCE_SCORE = {"high": 2, "medium": 1, "low": 0}


def derive_risk(evidence: Evidence, confidence: str) -> str:
    """risk = f(scope confidence, reachable, written_elsewhere, lock_in_scope).

    A lock in scope *lowers* risk but never suppresses — the lock may be the
    wrong lock or inconsistently applied (that is exactly ``LOCK001``).
    """
    score = _CONFIDENCE_SCORE.get(confidence, 0)
    if evidence.reachable_from_thread:
        score += 2
    if evidence.written_elsewhere:
        score += 1
    if evidence.lock_in_scope:
        score -= 2
    if score >= 3:
        return "high"
    if score >= 1:
        return "medium"
    return "low"


class Pattern:
    """A detector. Subclasses set the class attributes and implement ``find``."""

    pattern_id: str = ""
    category: str = "gil-atomicity-reliance"
    assumption: str = ""
    remediation_hint: str = ""

    def find(self, ctx: ModuleContext) -> list[Finding]:  # pragma: no cover
        raise NotImplementedError


class ContextVisitor(cst.CSTVisitor):
    """Tracks enclosing functions, classes and lock-guarded ``with`` blocks."""

    def __init__(self, ctx: ModuleContext) -> None:
        self.ctx = ctx
        self.func_stack: list[str] = []
        self.class_stack: list[str] = []
        self._lock_with_depth: int = 0
        self._with_lock_stack: list[bool] = []
        self.findings: list[Finding] = []

    # -- context tracking ----------------------------------------------

    def visit_FunctionDef(self, node: cst.FunctionDef) -> None:
        self.func_stack.append(node.name.value)

    def leave_FunctionDef(self, node: cst.FunctionDef) -> None:
        self.func_stack.pop()

    def visit_ClassDef(self, node: cst.ClassDef) -> None:
        self.class_stack.append(node.name.value)

    def leave_ClassDef(self, node: cst.ClassDef) -> None:
        self.class_stack.pop()

    def visit_With(self, node: cst.With) -> None:
        # libcst nodes are frozen; track enter/leave with a paired stack.
        holds = self._with_holds_lock(node)
        self._with_lock_stack.append(holds)
        if holds:
            self._lock_with_depth += 1

    def leave_With(self, node: cst.With) -> None:
        if self._with_lock_stack.pop():
            self._lock_with_depth -= 1

    def _with_holds_lock(self, node: cst.With) -> bool:
        for item in node.items:
            expr = item.item
            # `with lock:` — context expr is the lock object.
            if self.ctx.shared_state.is_lock_reference(expr):
                return True
            # `with lock.acquire():` is unusual but be lenient on `.acquire()`.
            if (
                isinstance(expr, cst.Call)
                and isinstance(expr.func, cst.Attribute)
                and expr.func.attr.value == "acquire"
                and self.ctx.shared_state.is_lock_reference(expr.func.value)
            ):
                return True
        return False

    # -- helpers for detectors -----------------------------------------

    @property
    def lock_in_scope(self) -> bool:
        return self._lock_with_depth > 0

    @property
    def innermost_func(self) -> str | None:
        return self.func_stack[-1] if self.func_stack else None

    def innermost_is_thread_target(self) -> bool:
        return (
            self.innermost_func is not None
            and self.innermost_func in self.ctx.thread_graph.entry_target_names
        )

    def reachable_from_thread(self) -> bool:
        return self.ctx.thread_graph.is_reachable(self.innermost_func)

    def classify_name(self, name: str) -> SharedClassification | None:
        return self.ctx.shared_state.classify_name(
            name,
            enclosing_funcs=tuple(self.func_stack),
            innermost_is_thread_target=self.innermost_is_thread_target(),
        )

    def classify_self_attr(self, attr: str) -> SharedClassification | None:
        return self.ctx.shared_state.classify_self_attr(attr)

    def make_evidence(self, classification: SharedClassification) -> Evidence:
        return Evidence(
            shared_scope=classification.scope,
            reachable_from_thread=self.reachable_from_thread(),
            lock_in_scope=self.lock_in_scope,
            written_elsewhere=classification.written_elsewhere,
        )

    def gate(self, classification: SharedClassification | None) -> bool:
        """Emit only when plausibly shared *and* the module touches threads.

        Reachability implies threads, so this is the join that keeps the
        false-positive rate tolerable. Cross-module sharing is a documented
        blind spot in v0.1.
        """
        if classification is None:
            return False
        if self.ctx.thread_graph.has_threads or self.reachable_from_thread():
            return True
        return False

    def emit(
        self,
        node: cst.CSTNode,
        *,
        pattern: Pattern,
        classification: SharedClassification,
        recipe,
    ) -> None:
        evidence = self.make_evidence(classification)
        self.findings.append(
            Finding(
                pattern_id=pattern.pattern_id,
                category=pattern.category,
                location=self.ctx.location(node),
                code_span=self.ctx.code_span(node),
                assumption=pattern.assumption,
                evidence=evidence,
                confirmation_recipe=recipe,
                remediation_hint=pattern.remediation_hint,
                risk=derive_risk(evidence, classification.confidence),
            )
        )
