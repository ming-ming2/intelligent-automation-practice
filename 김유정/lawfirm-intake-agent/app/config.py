"""전역 설정. .env 파일 또는 환경변수로 덮어쓸 수 있다."""
from __future__ import annotations

import os
from pathlib import Path

try:
    from dotenv import load_dotenv
except ImportError:  # python-dotenv 미설치 시에도 동작
    load_dotenv = None

ROOT = Path(__file__).resolve().parent.parent
if load_dotenv:
    load_dotenv(ROOT / ".env")

DATA_DIR = ROOT / "data"
PUBLIC_DIR = DATA_DIR / "public"
INTERNAL_DIR = DATA_DIR / "internal"
CACHE_DIR = DATA_DIR / ".cache"
DB_PATH = Path(os.getenv("AGENT_DB", str(DATA_DIR / "app.db")))          # 회원·상담 기록
CHECKPOINT = os.getenv("AGENT_CHECKPOINT", "sqlite")                     # sqlite | memory
CHECKPOINT_PATH = DATA_DIR / "checkpoints.db"                            # LangGraph 대기 상태 저장

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
OPENAI_EMBED_MODEL = os.getenv("OPENAI_EMBED_MODEL", "text-embedding-3-small")
# AGENT_OFFLINE=1 이면 API 키가 있어도 규칙 기반(오프라인) 모드로 실행
FORCE_OFFLINE = os.getenv("AGENT_OFFLINE", "0") == "1"

# Workflow 한도
MAX_INFO_ROUNDS = 2          # 추가 질문 최대 횟수
MAX_RETRIEVAL_ROUNDS = 2     # 재검색 최대 횟수 (최초 검색 포함 총 3회)
RELEVANCE_THRESHOLD = 0.45   # 검색 품질 기준 (0~1)
MAX_GUARD_RETRIES = 1        # 기밀 필터 위반 시 재생성 횟수
DEADLINE_ALERT_DAYS = 30     # 법정 기한이 이 일수 이내면 긴급
HIGH_AMOUNT_KRW = 100_000_000

FIELD_LABELS = {
    "labor": "노동(해고·임금·퇴직금)",
    "lease": "임대차·부동산",
    "family": "가사(이혼·양육)",
    "inheritance": "상속(유류분·상속포기)",
    "criminal": "형사(사기·명예훼손 등)",
    "traffic": "교통사고·손해배상",
    "contract": "민사·계약(매매·대여금)",
    "patent": "특허·지식재산",
    "tax": "조세",
    "immigration": "출입국·비자",
    "overseas": "해외 소송",
    "unknown": "분류 불가",
}
