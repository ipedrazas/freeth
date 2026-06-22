"""Per-module analysis context.

Holds the parsed CST, exact source positions (we keep libcst's
position-preserving CST precisely because findings need exact spans even though
we never autofix), and the two heuristic stages (:class:`ThreadGraph`,
:class:`SharedState`).
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

import libcst as cst
from libcst.metadata import CodeRange, MetadataWrapper, PositionProvider

from ..findings import Location, normalize_relpath
from .shared_state import SharedState
from .thread_graph import ThreadGraph


@dataclass
class ModuleContext:
    relpath: str
    source: str
    module: cst.Module
    wrapper: MetadataWrapper
    positions: Mapping[cst.CSTNode, CodeRange]
    thread_graph: ThreadGraph
    shared_state: SharedState

    def location(self, node: cst.CSTNode) -> Location:
        rng = self.positions[node]
        return Location(
            file=normalize_relpath(self.relpath),
            start_line=rng.start.line,
            start_col=rng.start.column,
            end_line=rng.end.line,
            end_col=rng.end.column,
        )

    def code_span(self, node: cst.CSTNode) -> str:
        return self.module.code_for_node(node).strip()


def parse_module(source: str, relpath: str) -> ModuleContext:
    module = cst.parse_module(source)
    wrapper = MetadataWrapper(module, unsafe_skip_copy=True)
    positions = wrapper.resolve(PositionProvider)
    thread_graph = ThreadGraph.build(wrapper.module)
    shared_state = SharedState.build(wrapper.module)
    return ModuleContext(
        relpath=relpath,
        source=source,
        module=module,
        wrapper=wrapper,
        positions=positions,
        thread_graph=thread_graph,
        shared_state=shared_state,
    )
