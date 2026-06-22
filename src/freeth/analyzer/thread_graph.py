"""Stage 1 — thread entry points and best-effort reachability.

We detect where threads start and, best-effort, which callables are reachable
from them (direct calls, a couple of hops within the module). Cross-module
resolution is intentionally shallow in v0.1 — we record reachability as a
heuristic, not a soundness guarantee.

Entry points detected:

* ``threading.Thread(target=fn, args=...)`` and ``Thread`` subclasses overriding
  ``run``.
* ``concurrent.futures.ThreadPoolExecutor().submit(fn, ...)`` / ``.map(fn, ...)``.
* ``threading.Timer(interval, fn, ...)``.

Resolution is by bare callable name (the last dotted component). This is a
deliberate simplification: dotted/cross-instance resolution is intractable in
dynamic Python and not the goal.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import libcst as cst

# Bare callee names that start threads. We also recognize attribute forms like
# ``threading.Thread`` / ``executor.submit`` by matching the final attribute.
_THREAD_CTORS = {"Thread", "Timer"}
_EXECUTOR_SUBMITTERS = {"submit", "map"}
_THREAD_BASE_NAMES = {"Thread"}  # base class indicating a Thread subclass

_MAX_HOPS = 2


def _callee_name(call: cst.Call) -> str | None:
    """Bare name of a call target: ``f`` and ``a.b.f`` both give ``f``."""
    func = call.func
    if isinstance(func, cst.Name):
        return func.value
    if isinstance(func, cst.Attribute):
        return func.attr.value
    return None


def _callee_full(node: cst.BaseExpression) -> str | None:
    """Dotted path of an expression used as a callable, e.g. ``threading.Thread``."""
    if isinstance(node, cst.Name):
        return node.value
    if isinstance(node, cst.Attribute):
        base = _callee_full(node.value)
        return f"{base}.{node.attr.value}" if base else node.attr.value
    return None


def _arg_callable_name(expr: cst.BaseExpression) -> str | None:
    """Bare name of an expression passed *as* a callable (a thread target)."""
    if isinstance(expr, cst.Name):
        return expr.value
    if isinstance(expr, cst.Attribute):
        return expr.attr.value
    return None


@dataclass
class ThreadGraph:
    #: Bare names used as thread targets (target=fn, submit(fn), Timer(i, fn)).
    entry_target_names: set[str] = field(default_factory=set)
    #: Bare names of expressions passed as args/kwargs into a thread target.
    thread_arg_names: set[str] = field(default_factory=set)
    #: Bare names of functions reachable from any entry point (incl. targets).
    reachable_functions: set[str] = field(default_factory=set)
    #: Names of classes that subclass Thread (their ``run`` is an entry point).
    thread_subclasses: set[str] = field(default_factory=set)
    #: True if the module starts any thread at all.
    has_threads: bool = False

    def is_reachable(self, func_name: str | None) -> bool:
        if func_name is None:
            return False
        return func_name in self.reachable_functions

    # ------------------------------------------------------------------

    @classmethod
    def build(cls, module: cst.Module) -> ThreadGraph:
        collector = _Collector()
        module.visit(collector)
        graph = cls(
            entry_target_names=set(collector.entry_target_names),
            thread_arg_names=set(collector.thread_arg_names),
            thread_subclasses=set(collector.thread_subclasses),
            has_threads=collector.has_threads,
        )
        graph.reachable_functions = _reachability(
            seeds=collector.entry_target_names | collector.run_methods,
            call_graph=collector.call_graph,
            known_funcs=set(collector.func_defs),
        )
        return graph


def _reachability(
    *, seeds: set[str], call_graph: dict[str, set[str]], known_funcs: set[str]
) -> set[str]:
    """BFS from seeds over the call graph, bounded to ``_MAX_HOPS`` hops."""
    reachable: set[str] = set()
    frontier: list[tuple[str, int]] = [(s, 0) for s in seeds if s in known_funcs]
    # Seeds themselves are reachable even if depth 0.
    reachable.update(s for s in seeds if s in known_funcs)
    while frontier:
        name, depth = frontier.pop()
        if depth >= _MAX_HOPS:
            continue
        for callee in call_graph.get(name, ()):  # direct calls from `name`
            if callee in known_funcs and callee not in reachable:
                reachable.add(callee)
                frontier.append((callee, depth + 1))
    return reachable


class _Collector(cst.CSTVisitor):
    def __init__(self) -> None:
        self.entry_target_names: set[str] = set()
        self.thread_arg_names: set[str] = set()
        self.thread_subclasses: set[str] = set()
        self.run_methods: set[str] = set()
        self.has_threads = False
        # name -> set of bare callee names invoked in its body
        self.call_graph: dict[str, set[str]] = {}
        self.func_defs: set[str] = set()
        self._func_stack: list[str] = []

    # -- track enclosing function for the call graph --------------------

    def visit_FunctionDef(self, node: cst.FunctionDef) -> None:
        name = node.name.value
        self.func_defs.add(name)
        self.call_graph.setdefault(name, set())
        self._func_stack.append(name)

    def leave_FunctionDef(self, node: cst.FunctionDef) -> None:
        self._func_stack.pop()

    def visit_ClassDef(self, node: cst.ClassDef) -> None:
        for base in node.bases:
            full = _callee_full(base.value)
            if full and full.split(".")[-1] in _THREAD_BASE_NAMES:
                self.thread_subclasses.add(node.name.value)
                self.has_threads = True
                # The class's run method becomes an entry point.
                for stmt in node.body.body:
                    fdef = _as_funcdef(stmt)
                    if fdef is not None and fdef.name.value == "run":
                        self.run_methods.add("run")

    # -- calls ----------------------------------------------------------

    def visit_Call(self, node: cst.Call) -> None:
        callee = _callee_name(node)
        if callee is not None and self._func_stack:
            self.call_graph[self._func_stack[-1]].add(callee)

        if callee in _THREAD_CTORS:
            self._record_thread_ctor(node, callee)
        elif callee in _EXECUTOR_SUBMITTERS and isinstance(node.func, cst.Attribute):
            self._record_executor(node)

    def _record_thread_ctor(self, node: cst.Call, callee: str) -> None:
        target_expr: cst.BaseExpression | None = None
        positional = [a for a in node.args if a.keyword is None and a.star == ""]
        for arg in node.args:
            if arg.keyword is not None and arg.keyword.value == "target":
                target_expr = arg.value
            if arg.keyword is not None and arg.keyword.value == "args":
                self._record_thread_args(arg.value)
        if callee == "Timer" and target_expr is None and len(positional) >= 2:
            # Timer(interval, function, args=...)
            target_expr = positional[1].value
        if target_expr is not None:
            name = _arg_callable_name(target_expr)
            if name:
                self.entry_target_names.add(name)
                self.has_threads = True

    def _record_executor(self, node: cst.Call) -> None:
        positional = [a for a in node.args if a.keyword is None and a.star == ""]
        if positional:
            name = _arg_callable_name(positional[0].value)
            if name:
                self.entry_target_names.add(name)
                self.has_threads = True
            # Remaining positional args are passed to the worker.
            for arg in positional[1:]:
                n = _arg_callable_name(arg.value)
                if n:
                    self.thread_arg_names.add(n)

    def _record_thread_args(self, value: cst.BaseExpression) -> None:
        # args=(a, b, c) — each element escapes into the thread.
        if isinstance(value, (cst.Tuple, cst.List)):
            for el in value.elements:
                n = _arg_callable_name(el.value)
                if n:
                    self.thread_arg_names.add(n)
        else:
            n = _arg_callable_name(value)
            if n:
                self.thread_arg_names.add(n)


def _as_funcdef(stmt: cst.CSTNode) -> cst.FunctionDef | None:
    if isinstance(stmt, cst.FunctionDef):
        return stmt
    return None
