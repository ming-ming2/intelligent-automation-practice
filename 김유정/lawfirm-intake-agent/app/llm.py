"""LLM 호출 래퍼.

- OPENAI_API_KEY 가 있으면 OpenAI 모델을 JSON 모드로 호출한다.
- 키가 없거나 호출이 실패하면 각 노드가 넘겨준 규칙 기반 fallback 결과를 쓴다.
  → 데모·테스트가 API 장애에 막히지 않고, 어떤 모드로 실행됐는지 trace 에 기록된다.
"""
from __future__ import annotations

import json
import logging
import re
from typing import Any, Callable

from . import config

log = logging.getLogger(__name__)

_llm = None          # 실제 ChatOpenAI 인스턴스 (지연 생성)
_injected = None     # 테스트용으로 주입한 가짜 LLM


def set_llm(llm) -> None:
    """테스트에서 가짜 LLM 을 주입할 때 사용. None 이면 주입 해제."""
    global _injected
    _injected = llm


def is_online() -> bool:
    if _injected is not None:
        return True
    return bool(config.OPENAI_API_KEY) and not config.FORCE_OFFLINE


def _get_llm():
    global _llm
    if _injected is not None:
        return _injected
    if _llm is None:
        from langchain_openai import ChatOpenAI

        kwargs: dict[str, Any] = {"model": config.OPENAI_MODEL}
        # gpt-5 / o-시리즈 추론 모델은 temperature 지정을 지원하지 않음
        if not re.match(r"^(o\d|gpt-5)", config.OPENAI_MODEL):
            kwargs["temperature"] = 0
        _llm = ChatOpenAI(**kwargs)
    return _llm


def _parse_json(text: str) -> dict:
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?", "", text).rstrip("`").strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", text, re.S)
        if m:
            return json.loads(m.group(0))
        raise


def llm_json(system: str, user: str, fallback: Callable[[], dict]) -> tuple[dict, str]:
    """(결과 dict, 모드) 반환. 모드는 'llm' 또는 'rule'."""
    if not is_online():
        return fallback(), "rule"
    try:
        from langchain_core.messages import HumanMessage, SystemMessage

        llm = _get_llm()
        runnable = llm.bind(response_format={"type": "json_object"}) if _injected is None else llm
        msg = runnable.invoke([SystemMessage(content=system), HumanMessage(content=user)])
        content = msg.content if hasattr(msg, "content") else str(msg)
        return _parse_json(content), "llm"
    except Exception as e:  # 네트워크, 파싱 실패 등
        log.warning("LLM 호출 실패 → 규칙 기반으로 대체: %s", e)
        return fallback(), "rule(fallback)"


def llm_text(system: str, user: str, fallback: Callable[[], str]) -> tuple[str, str]:
    if not is_online():
        return fallback(), "rule"
    try:
        from langchain_core.messages import HumanMessage, SystemMessage

        msg = _get_llm().invoke([SystemMessage(content=system), HumanMessage(content=user)])
        content = msg.content if hasattr(msg, "content") else str(msg)
        return content.strip(), "llm"
    except Exception as e:
        log.warning("LLM 호출 실패 → 규칙 기반으로 대체: %s", e)
        return fallback(), "rule(fallback)"
