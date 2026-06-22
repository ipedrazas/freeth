"""The analyzer: parse → thread_graph → shared_state → patterns → Finding[].

A finding is emitted only when a pattern's syntactic shape matches *and* the
shared-state heuristic says the target plausibly crosses threads. That join is
what keeps the false-positive rate tolerable.
"""

from __future__ import annotations

from .context import ModuleContext, parse_module
from .runner import analyze_path, analyze_source

__all__ = ["ModuleContext", "parse_module", "analyze_path", "analyze_source"]
