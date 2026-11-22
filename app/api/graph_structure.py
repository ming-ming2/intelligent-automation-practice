from functools import cache
from typing import Any

from fastapi import APIRouter

from app.agent.graph import build_graph

router = APIRouter(tags=["graph"])


@cache
def drawable_graph() -> dict[str, Any]:
    """Graph의 Node와 Edge. 조건부 Edge의 label은 분기 함수가 돌려주는 값(예: emergency)이다."""
    drawable = build_graph().get_graph()
    return {
        "nodes": list(drawable.nodes),
        "edges": [
            {"source": edge.source, "target": edge.target, "label": edge.data, "conditional": edge.conditional}
            for edge in drawable.edges
        ],
    }


@router.get("/graph")
def graph_structure() -> dict[str, Any]:
    return drawable_graph()
