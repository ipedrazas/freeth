"""Stage 2 — shared-state classification.

Best-effort, confidence-annotated. In rough confidence order (per the build
plan §5):

1. Module-level globals mutated via ``global`` — high confidence shared.
2. Objects passed as ``args``/``kwargs`` to a thread target, or captured in a
   thread-target closure — shared.
3. Class attributes (class body, not per-instance) — medium confidence.
4. Instance attributes set in ``__init__`` — shared only if the instance
   escapes to a thread; lower confidence, flagged accordingly.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass

import libcst as cst

_LOCK_FACTORIES = {"Lock", "RLock", "Semaphore", "BoundedSemaphore", "Condition"}


@dataclass(frozen=True)
class SharedClassification:
    scope: str  # one of findings.SHARED_SCOPES
    confidence: str  # high | medium | low
    written_elsewhere: bool


def _last_attr_or_name(expr: cst.BaseExpression) -> str | None:
    if isinstance(expr, cst.Name):
        return expr.value
    if isinstance(expr, cst.Attribute):
        return expr.attr.value
    return None


def _is_lock_factory(call: cst.Call) -> bool:
    func = call.func
    name = None
    if isinstance(func, cst.Name):
        name = func.value
    elif isinstance(func, cst.Attribute):
        name = func.attr.value
    return name in _LOCK_FACTORIES


@dataclass
class SharedState:
    module_globals: set[str]  # names assigned at module top level
    global_decls: set[str]  # names appearing in any `global` statement
    class_attrs: set[str]  # names assigned directly in a class body
    instance_attrs: set[str]  # self.X assigned anywhere in a method
    function_locals: dict[str, set[str]]  # funcname -> assigned/param names
    name_assign_count: Counter  # bare name -> assignment-site count
    attr_assign_count: Counter  # self attr -> assignment-site count
    lock_var_names: set[str]  # locals/globals bound to a lock factory
    lock_attr_names: set[str]  # self.X bound to a lock factory
    thread_arg_names: set[str] = None  # populated by the runner from ThreadGraph

    # ------------------------------------------------------------------

    @classmethod
    def build(cls, module: cst.Module) -> SharedState:
        c = _Collector()
        module.visit(c)
        return cls(
            module_globals=c.module_globals,
            global_decls=c.global_decls,
            class_attrs=c.class_attrs,
            instance_attrs=c.instance_attrs,
            function_locals=c.function_locals,
            name_assign_count=c.name_assign_count,
            attr_assign_count=c.attr_assign_count,
            lock_var_names=c.lock_var_names,
            lock_attr_names=c.lock_attr_names,
            thread_arg_names=set(),
        )

    # ------------------------------------------------------------------

    def is_lock_reference(self, expr: cst.BaseExpression) -> bool:
        name = _last_attr_or_name(expr)
        if name is None:
            return False
        return name in self.lock_var_names or name in self.lock_attr_names

    def classify_name(
        self,
        name: str,
        *,
        enclosing_funcs: tuple[str, ...] = (),
        innermost_is_thread_target: bool = False,
    ) -> SharedClassification | None:
        """Classify a bare-name access. ``None`` means "not plausibly shared"."""
        written = self.name_assign_count.get(name, 0) > 1
        if name in self.global_decls:
            return SharedClassification("module_global", "high", written)
        if name in (self.thread_arg_names or set()):
            return SharedClassification("thread_arg", "high", written)
        if name in self.module_globals:
            return SharedClassification("module_global", "medium", written)
        if innermost_is_thread_target and enclosing_funcs:
            for outer in enclosing_funcs[:-1]:
                if name in self.function_locals.get(outer, set()):
                    return SharedClassification("closure_capture", "medium", written)
        return None

    def classify_self_attr(self, attr: str) -> SharedClassification | None:
        """Classify a ``self.<attr>`` access."""
        written = self.attr_assign_count.get(attr, 0) > 1
        if attr in self.class_attrs:
            return SharedClassification("class_attr", "medium", written)
        if attr in self.instance_attrs:
            return SharedClassification("instance_attr", "low", written)
        return None


class _Collector(cst.CSTVisitor):
    def __init__(self) -> None:
        self.module_globals: set[str] = set()
        self.global_decls: set[str] = set()
        self.class_attrs: set[str] = set()
        self.instance_attrs: set[str] = set()
        self.function_locals: dict[str, set[str]] = {}
        self.name_assign_count: Counter = Counter()
        self.attr_assign_count: Counter = Counter()
        self.lock_var_names: set[str] = set()
        self.lock_attr_names: set[str] = set()
        # scope tracking: 'module' | 'class' | 'function'
        self._scope_stack: list[str] = ["module"]
        self._func_stack: list[str] = []

    # -- scope management ----------------------------------------------

    def visit_ClassDef(self, node: cst.ClassDef) -> None:
        self._scope_stack.append("class")

    def leave_ClassDef(self, node: cst.ClassDef) -> None:
        self._scope_stack.pop()

    def visit_FunctionDef(self, node: cst.FunctionDef) -> None:
        self._scope_stack.append("function")
        self._func_stack.append(node.name.value)
        self.function_locals.setdefault(node.name.value, set())
        for param in node.params.params:
            self.function_locals[node.name.value].add(param.name.value)

    def leave_FunctionDef(self, node: cst.FunctionDef) -> None:
        self._scope_stack.pop()
        self._func_stack.pop()

    @property
    def _scope(self) -> str:
        return self._scope_stack[-1]

    # -- global statements ---------------------------------------------

    def visit_Global(self, node: cst.Global) -> None:
        for item in node.names:
            self.global_decls.add(item.name.value)

    # -- assignments ---------------------------------------------------

    def visit_Assign(self, node: cst.Assign) -> None:
        is_lock = isinstance(node.value, cst.Call) and _is_lock_factory(node.value)
        for target in node.targets:
            self._record_target(target.target, is_lock=is_lock)

    def visit_AnnAssign(self, node: cst.AnnAssign) -> None:
        if node.value is None:
            return
        is_lock = isinstance(node.value, cst.Call) and _is_lock_factory(node.value)
        self._record_target(node.target, is_lock=is_lock)

    def visit_AugAssign(self, node: cst.AugAssign) -> None:
        self._record_target(node.target, is_lock=False)

    def _record_target(self, target: cst.BaseExpression, *, is_lock: bool) -> None:
        if isinstance(target, cst.Name):
            name = target.value
            if self._scope == "module":
                self.module_globals.add(name)
            elif self._scope == "function" and self._func_stack:
                self.function_locals[self._func_stack[-1]].add(name)
            elif self._scope == "class":
                self.class_attrs.add(name)
            self.name_assign_count[name] += 1
            if is_lock:
                self.lock_var_names.add(name)
        elif isinstance(target, cst.Attribute):
            # self.X = ...
            if isinstance(target.value, cst.Name) and target.value.value == "self":
                attr = target.attr.value
                self.instance_attrs.add(attr)
                self.attr_assign_count[attr] += 1
                if is_lock:
                    self.lock_attr_names.add(attr)
        elif isinstance(target, (cst.Tuple, cst.List)):
            for el in target.elements:
                if isinstance(el, (cst.Element, cst.StarredElement)):
                    self._record_target(el.value, is_lock=False)
