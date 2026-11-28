"""터미널에서 실행하는 사전상담 에이전트.

    python run_cli.py                 # 직접 입력
    python run_cli.py --case T3       # tests/test_cases.json 의 사례로 실행 (추가 질문·검토는 직접 입력)
    python run_cli.py --brief         # 변호사 브리프도 함께 출력
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from app.llm import is_online
from app.runner import path_of, resume, start


def ask_multiline(prompt: str) -> str:
    print(prompt + " (빈 줄로 입력 종료)")
    lines = []
    while True:
        line = input("> ")
        if not line.strip():
            break
        lines.append(line)
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--case", help="테스트 사례 ID (예: T3)")
    ap.add_argument("--brief", action="store_true", help="변호사 브리프 출력")
    ap.add_argument("--date", help="기준일 YYYY-MM-DD (기본: 오늘)")
    args = ap.parse_args()

    print(f"=== 김앤장 법률사무소 AI 사전상담(도입 제안 데모·가상 데이터) — 모드: {'LLM' if is_online() else '규칙 기반'} ===")
    if args.case:
        cases = {c["id"]: c for c in json.loads(Path("tests/test_cases.json").read_text(encoding="utf-8"))}
        text = cases[args.case]["input"]
        print(f"[고객 입력] {text}")
    else:
        text = ask_multiline("상담 내용을 입력하세요.")

    state, pending, tid = start(text, reference_date=args.date)
    while pending:
        if pending["type"] == "ask_client":
            print(f"\n[AI 추가 질문 {pending['round']}회차]")
            for q in pending["questions"]:
                print(f"  - {q}")
            ans = ask_multiline("답변")
            state, pending = resume(tid, ans)
        elif pending["type"] == "human_review":
            print("\n[⚠ 변호사 검토 필요]")
            print(f"  분야: {pending['field']} / 추천 담당: {pending['suggested_lawyer']}")
            for r in pending["risk"]["reasons"]:
                print(f"  - [{r['rule']}] {r['text']}")
            print(f"  AI 1차 의견: {pending['preliminary_view']}")
            for k, v in pending["options"].items():
                print(f"    {k}: {v}")
            dec = input("결정(approve/urgent_call/decline) > ").strip() or "approve"
            note = input("고객에게 전달할 메모(선택) > ").strip()
            state, pending = resume(tid, {"decision": dec, "note": note})

    print("\n[실행 경로] " + " → ".join(path_of(state)))
    print(f"[최종 상태] {state.get('final_status')}\n")
    print(state.get("client_response", ""))
    if args.brief:
        print("\n" + "=" * 60 + "\n" + state.get("lawyer_brief", ""))


if __name__ == "__main__":
    main()
