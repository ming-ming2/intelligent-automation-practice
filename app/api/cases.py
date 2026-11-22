from typing import Any, Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.api.case_store import CaseNotFound, CaseNotWaiting, case_store

router = APIRouter(prefix="/cases", tags=["cases"])

INPUT_LIMIT = 2000


class NewCase(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    input_text: str = Field(min_length=1, max_length=INPUT_LIMIT)


class Answer(BaseModel):
    """interrupt_id는 사례 상세의 waiting.id다. 지난 대기에 대한 늦은 요청을 거르는 데 쓴다."""

    model_config = ConfigDict(str_strip_whitespace=True)
    interrupt_id: str
    answer: str = Field(max_length=INPUT_LIMIT)  # 빈 답변은 무응답으로 처리된다(hold_case)


class Review(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    interrupt_id: str
    status: Literal["APPROVED", "REVISION_REQUESTED", "REJECTED"]
    feedback: str = Field(default="", max_length=INPUT_LIMIT)

    @model_validator(mode="after")
    def revision_needs_feedback(self) -> "Review":
        if self.status == "REVISION_REQUESTED" and not self.feedback:
            raise ValueError("수정할 내용을 입력해 주세요.")
        return self


@router.post("", status_code=202)
def create_case(body: NewCase) -> dict[str, str]:
    return {"case_id": case_store().create(body.input_text)}


@router.get("")
def list_cases() -> list[dict[str, Any]]:
    return case_store().list()


@router.get("/{case_id}")
def get_case(case_id: str) -> dict[str, Any]:
    try:
        return case_store().detail(case_id)
    except CaseNotFound:
        raise HTTPException(404, "사례가 없습니다.")


@router.post("/{case_id}/answer", status_code=202)
def answer_case(case_id: str, body: Answer) -> dict[str, str]:
    return resume(lambda: case_store().answer(case_id, body.interrupt_id, body.answer), case_id)


@router.post("/{case_id}/review", status_code=202)
def review_case(case_id: str, body: Review) -> dict[str, str]:
    return resume(
        lambda: case_store().review(case_id, body.interrupt_id, body.status, body.feedback), case_id
    )


def resume(action, case_id: str) -> dict[str, str]:
    try:
        action()
    except CaseNotFound:
        raise HTTPException(404, "사례가 없습니다.")
    except CaseNotWaiting:
        raise HTTPException(409, "사례 상태가 바뀌었습니다. 다시 불러온 뒤 제출해 주세요.")
    return {"case_id": case_id}
