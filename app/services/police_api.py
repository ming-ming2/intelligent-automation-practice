"""경찰청 안전Dream 공개 API 클라이언트.

실종경보(amberList)와 실종검색(findChildList)을 조회하고, 원본 응답 대신
팀 공통 형식(PoliceApiResult)으로 돌려준다. 개인 식별에 쓰일 수 있는 항목
(이름, 사진, 신체 특징)은 버리고 KEPT_FIELDS만 남긴다.
"""

import json
from datetime import datetime
from pathlib import Path
from typing import Any, Literal, Protocol, TypedDict
from zoneinfo import ZoneInfo

import httpx

from app.config import settings

Target = Literal["ALERT", "SEARCH"]
ResultStatus = Literal["SUCCESS", "NO_RESULT", "FAILED"]

BASE_URL = "https://www.safe182.go.kr/api/lcm"
ENDPOINTS: dict[Target, str] = {"ALERT": "amberList.do", "SEARCH": "findChildList.do"}
TARGET_LABELS: dict[Target, str] = {"ALERT": "실종경보", "SEARCH": "실종검색"}
SOURCE = "SAFE182_PUBLIC_API"
ROW_SIZE = 20

# writngTrgetDscds 코드: 010 정상아동(18세미만), 060 지적장애인, 070 치매질환자
TARGET_CODES = {
    "FOUND_CHILD": ["010"],
    "MISSING_CHILD": ["010"],
    "MISSING_ELDERLY": ["070"],
}
KEPT_FIELDS = (
    "occrde",
    "occrAdres",
    "age",
    "ageNow",
    "sexdstnDscd",
    "writngTrgetDscd",
    "alldressingDscd",
)
RESULT_CODE_OK = "00"


class PoliceApiResult(TypedDict):
    status: ResultStatus
    source: str
    target: Target
    conditions: dict[str, Any]
    queried_at: str
    total_count: int
    items: list[dict[str, Any]]
    error: str | None


class PoliceApiClient(Protocol):
    def lookup(self, target: Target, conditions: dict[str, Any]) -> PoliceApiResult: ...


def build_conditions(target: Target, case_type: str, seen_place: str | None) -> dict[str, Any]:
    conditions: dict[str, Any] = {}
    if codes := TARGET_CODES.get(case_type):
        conditions["writngTrgetDscds"] = codes
    if seen_place:
        conditions["occrAdres"] = seen_place[:100]
    if target == "ALERT":
        # 명세상 필수 항목이라 보낸다. 실제 호출에서 날짜를 바꿔도 결과가 같아, 조회 결과에는 영향이 없다.
        conditions["occrde"] = _now().strftime("%Y%m%d")
    return conditions


class Safe182Client:
    def __init__(self, esntl_id: str, auth_key: str, timeout: float = 10.0) -> None:
        self.esntl_id = esntl_id
        self.auth_key = auth_key
        self.timeout = timeout

    def lookup(self, target: Target, conditions: dict[str, Any]) -> PoliceApiResult:
        try:
            body = self.fetch_page(target, conditions, row_size=ROW_SIZE)
            items = [_minimized(item) for item in body.get("list") or []]
            return _result(target, conditions, items, int(body.get("totalCount") or len(items)))
        except (httpx.HTTPError, ValueError) as error:
            return _failed(target, conditions, f"{type(error).__name__}: {error}")

    def fetch_page(
        self, target: Target, conditions: dict[str, Any], *, row_size: int, page: int | None = None
    ) -> dict[str, Any]:
        form = {
            "esntlId": self.esntl_id,
            "authKey": self.auth_key,
            "rowSize": row_size,
            **conditions,
        }
        if page is not None:
            form["page"] = page
        response = httpx.post(f"{BASE_URL}/{ENDPOINTS[target]}", data=form, timeout=self.timeout)
        response.raise_for_status()
        body = response.json()
        if not isinstance(body, dict) or not isinstance(body.get("list") or [], list):
            raise ValueError("공개 API 응답 형식이 올바르지 않습니다.")
        if body.get("result") != RESULT_CODE_OK:
            raise ValueError(f"result={body.get('result')} {body.get('msg')}")
        return body


class MockPoliceApiClient:
    """인증키 발급 전과 테스트에서 쓰는 모의 클라이언트. 응답은 가상 데이터다."""

    def __init__(self, records_path: Path, mode: str) -> None:
        self.records_path = records_path
        self.mode = mode

    def lookup(self, target: Target, conditions: dict[str, Any]) -> PoliceApiResult:
        if self.mode == "error":
            return _failed(target, conditions, "ConnectError: 모의 연결 실패")
        if self.mode == "rate_limited":
            return _failed(target, conditions, "result=80 일일 조회 건수 초과")
        if self.mode == "empty":
            return _result(target, conditions, [], 0)

        records = json.loads(self.records_path.read_text(encoding="utf-8"))[target]
        codes = conditions.get("writngTrgetDscds")
        items = [record for record in records if not codes or record["writngTrgetDscd"] in codes]
        return _result(target, conditions, items, len(items))


def police_client() -> PoliceApiClient:
    if settings.police_api_mode == "live":
        return Safe182Client(settings.safe182_esntl_id, settings.safe182_auth_key)
    return MockPoliceApiClient(settings.mock_dir / "police_api.json", settings.police_api_mock_result)


def _now() -> datetime:
    return datetime.now(ZoneInfo("Asia/Seoul"))


def _minimized(item: dict[str, Any]) -> dict[str, Any]:
    return {field: item.get(field) for field in KEPT_FIELDS}


def _result(
    target: Target, conditions: dict[str, Any], items: list[dict[str, Any]], total_count: int
) -> PoliceApiResult:
    return {
        "status": "SUCCESS" if items else "NO_RESULT",
        "source": SOURCE,
        "target": target,
        "conditions": conditions,
        "queried_at": _now().isoformat(timespec="seconds"),
        "total_count": total_count,
        "items": items,
        "error": None,
    }


def _failed(target: Target, conditions: dict[str, Any], error: str) -> PoliceApiResult:
    return {
        "status": "FAILED",
        "source": SOURCE,
        "target": target,
        "conditions": conditions,
        "queried_at": _now().isoformat(timespec="seconds"),
        "total_count": 0,
        "items": [],
        "error": error,
    }
