from functools import cache
from typing import Any

from fastapi import APIRouter

from app.agent.graph import build_graph

router = APIRouter(tags=["graph"])


@cache
def drawable_graph() -> dict[str, Any]:
    """그래프의 노드와 연결을 반환한다. 조건부 연결에는 분기 함수의 결과를 표시한다."""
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
