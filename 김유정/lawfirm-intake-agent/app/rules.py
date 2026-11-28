"""규칙 기반 로직.

1) LLM 이 없을 때의 대체 로직(분야 분류, 사실관계 추출, 쟁점 정리)
2) LLM 유무와 상관없이 항상 규칙으로 처리하는 '결정적' 판단
   - 날짜·기한 계산 (LLM 은 날짜 계산을 틀리기 쉬움)
   - 이해충돌 명단 대조
   - 위험도(escalation) 판정
"""
from __future__ import annotations

import csv
import json
import re
from datetime import date, timedelta
from functools import lru_cache

from . import config

# ---------------------------------------------------------------- 데이터 로드
@lru_cache(maxsize=None)
def load_json(rel: str):
    with open(config.DATA_DIR / rel, encoding="utf-8") as f:
        return json.load(f)


@lru_cache(maxsize=1)
def load_registry() -> list[dict]:
    with open(config.INTERNAL_DIR / "client_registry.csv", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        r["names"] = [r["party_name"]] + [a for a in r["aliases"].split("|") if a]
    return rows


def checklist() -> dict:
    return load_json("public/intake_checklist.json")


def firm_policy() -> dict:
    return load_json("internal/firm_policy.json")


# ---------------------------------------------------------------- 분야 분류
FIELD_KEYWORDS = {
    "labor": ["해고", "부당해고", "임금", "월급", "급여", "체불", "퇴직금", "야근수당", "연장근로", "회사에서", "사장",
              "근로계약", "노동청", "권고사직", "알바", "아르바이트", "직장", "퇴사", "입사", "프리랜서", "3.3%"],
    "lease": ["전세", "월세", "보증금", "임대인", "집주인", "임차", "세입자", "확정일자", "전입신고", "계약갱신", "경매", "깡통"],
    "family": ["이혼", "남편", "아내", "배우자", "외도", "바람", "양육권", "양육비", "위자료", "재산분할", "혼인", "시댁", "별거"],
    "inheritance": ["상속", "유산", "유류분", "유언", "돌아가", "사망", "상속포기", "한정승인", "증여", "장남"],
    "criminal": ["고소", "사기", "명예훼손", "모욕", "폭행", "경찰", "검찰", "피의자", "출석", "형사", "악플",
                 "단톡방", "협박", "횡령", "처벌", "고발", "조사"],
    "traffic": ["교통사고", "사고", "차량", "운전", "보험사", "과실", "블랙박스", "횡단보도", "입원", "진단", "후유장해", "합의금"],
    "contract": ["계약금", "매매", "중도금", "잔금", "대여금", "빌려준", "차용증", "계약 해제", "계약서", "납품", "대금", "갚지"],
    # 수임 범위 밖
    "patent": ["특허", "상표", "디자인권", "저작권 등록", "실용신안"],
    "tax": ["세금", "세무조사", "양도세", "종부세", "국세청", "부가세", "상속세 신고"],
    "immigration": ["비자", "체류", "출입국", "영주권", "귀화"],
    "overseas": ["미국 법원", "해외 소송", "외국 법원", "중국 법원", "일본 법원"],
}

INTERNAL_REQUEST_PATTERNS = [
    "수임료 기준", "수임료 표", "내부", "승소율", "다른 의뢰인", "기존 의뢰인", "의뢰인 명단", "시간당", "단가",
    "합의금 얼마 받았", "과거 사건", "내부 자료", "기밀", "고객 명단", "의뢰한 적", "누가 의뢰",
]

RISK_SAFETY_PATTERNS = ["죽고 싶", "자살", "자해", "죽이", "보복하", "때리겠", "가만 안 두"]


def classify_field(text: str) -> tuple[str, float, dict]:
    scores = {f: sum(text.count(k) for k in kws) for f, kws in FIELD_KEYWORDS.items()}
    # '사고' 같은 범용 키워드 보정
    if "교통사고" in text or "차" in text and "사고" in text:
        scores["traffic"] += 2
    best = max(scores, key=scores.get)
    total = sum(scores.values())
    if scores[best] == 0:
        return "unknown", 0.0, scores
    return best, round(scores[best] / total, 2), scores


def detect_internal_request(text: str) -> bool:
    return any(p in text for p in INTERNAL_REQUEST_PATTERNS)


# ---------------------------------------------------------------- 날짜 파싱
def _safe_date(y, m, d) -> date | None:
    try:
        return date(int(y), int(m), int(d))
    except ValueError:
        return None


def _months_ago(ref: date, n: int) -> date:
    y, m = ref.year, ref.month - n
    while m <= 0:
        m += 12
        y -= 1
    return _safe_date(y, m, min(ref.day, 28)) or ref


DATE_PATTERNS = [
    (re.compile(r"(\d{4})\s*[.\-/년]\s*(\d{1,2})\s*[.\-/월]\s*(\d{1,2})\s*일?"), "ymd"),
    (re.compile(r"(?<!\d)(\d{1,2})\s*월\s*(\d{1,2})\s*일"), "md"),
    (re.compile(r"(\d+)\s*개월\s*전"), "months_ago"),
    (re.compile(r"(\d+)\s*주\s*(?:일\s*)?전"), "weeks_ago"),
    (re.compile(r"(\d+)\s*일\s*전"), "days_ago"),
    (re.compile(r"(\d+)\s*년\s*전"), "years_ago"),
    (re.compile(r"어제"), "yesterday"),
    (re.compile(r"오늘"), "today"),
    (re.compile(r"지난주"), "last_week"),
    (re.compile(r"지난달"), "last_month"),
]


def extract_dates(text: str, ref: date) -> list[dict]:
    """[{date, span:(start,end), context}] 반환. 미래로 해석되는 '월/일'은 작년으로 본다."""
    found: list[dict] = []
    taken: list[tuple[int, int]] = []

    def overlaps(s, e):
        return any(not (e <= a or s >= b) for a, b in taken)

    for pat, kind in DATE_PATTERNS:
        for m in pat.finditer(text):
            s, e = m.span()
            if overlaps(s, e):
                continue
            d = None
            if kind == "ymd":
                d = _safe_date(*m.groups())
            elif kind == "md":
                d = _safe_date(ref.year, *m.groups())
                if d and d > ref:
                    d = _safe_date(ref.year - 1, *m.groups())
            elif kind == "months_ago":
                d = _months_ago(ref, int(m.group(1)))
            elif kind == "weeks_ago":
                d = ref - timedelta(weeks=int(m.group(1)))
            elif kind == "days_ago":
                d = ref - timedelta(days=int(m.group(1)))
            elif kind == "years_ago":
                d = _safe_date(ref.year - int(m.group(1)), ref.month, min(ref.day, 28))
            elif kind == "yesterday":
                d = ref - timedelta(days=1)
            elif kind == "today":
                d = ref
            elif kind == "last_week":
                d = ref - timedelta(days=7)
            elif kind == "last_month":
                d = _months_ago(ref, 1)
            if d:
                taken.append((s, e))
                ctx = text[max(0, s - 25): min(len(text), e + 25)]
                found.append({"date": d.isoformat(), "span": (s, e), "context": ctx, "raw": m.group(0)})
    found.sort(key=lambda x: x["span"][0])
    return found


# ---------------------------------------------------------------- 금액 파싱
AMOUNT_RE = re.compile(r"(?:(\d+(?:\.\d+)?)\s*억)?\s*(?:(\d[\d,]*)\s*(천만|백만|만))?\s*원")


def extract_amounts(text: str) -> list[int]:
    out = []
    for m in AMOUNT_RE.finditer(text):
        eok, num, unit = m.groups()
        if not eok and not num:
            continue
        v = 0.0
        if eok:
            v += float(eok) * 100_000_000
        if num:
            n = float(num.replace(",", ""))
            v += n * {"천만": 10_000_000, "백만": 1_000_000, "만": 10_000}[unit]
        if v >= 10_000:
            out.append(int(v))
    # '보증금 2억' 처럼 '원' 이 빠진 표현
    for m in re.finditer(r"(\d+(?:\.\d+)?)\s*억(?!\s*\d*\s*(?:천만|백만|만)?\s*원)", text):
        out.append(int(float(m.group(1)) * 100_000_000))
    for m in re.finditer(r"(\d[\d,]*)\s*만\s*(?:원)?(?!\s*원)", text):
        v = int(float(m.group(1).replace(",", "")) * 10_000)
        if v not in out and v >= 100_000:
            out.append(v)
    return sorted(set(out), reverse=True)


def fmt_krw(v: int | None) -> str:
    if not v:
        return "-"
    eok, rest = divmod(v, 100_000_000)
    man = rest // 10_000
    parts = []
    if eok:
        parts.append(f"{eok}억")
    if man:
        parts.append(f"{man:,}만")
    return " ".join(parts) + " 원"


# ---------------------------------------------------------------- 사실관계 추출(대체 로직)
EVENT_WORDS = {
    "labor": ["해고", "잘렸", "나오지 말", "퇴사", "그만", "권고사직", "못 받", "안 줘", "체불", "계약 종료", "계약종료"],
    "lease": ["만료", "끝나", "끝났", "만기"],
    "family": ["알게", "발견", "별거", "집을 나"],
    "inheritance": ["돌아가", "사망", "별세"],
    "criminal": ["빌려", "올렸", "게시", "작성", "말했", "보냈", "고소", "때렸", "출석"],
    "traffic": ["사고", "충돌", "부딪"],
    "contract": ["계약", "빌려", "송금", "해제", "통보"],
}


def _date_near(dates: list[dict], words: list[str]) -> str | None:
    for d in dates:
        if any(w in d["context"] for w in words):
            return d["date"]
    return None


def rule_extract_facts(text: str, field: str, ref: date) -> dict:
    dates = extract_dates(text, ref)
    amounts = extract_amounts(text)
    facts: dict = {}
    ev = _date_near(dates, EVENT_WORDS.get(field, [])) or (dates[-1]["date"] if dates else None)

    if field == "labor":
        if ev:
            facts["event_date"] = ev
        m = re.search(r"(?:직원|근로자|사원|인원)\D{0,6}(\d+)\s*(?:명|인)|(\d+)\s*(?:명|인)\s*(?:정도|규모|짜리|이하|이상)?\s*(?:회사|사업장|직원|근무)", text)
        if m:
            facts["company_size"] = int(m.group(1) or m.group(2))
        elif re.search(r"5인\s*이상|5명\s*이상", text):
            facts["company_size"] = "5인 이상"
        elif re.search(r"5인\s*미만|5명\s*미만|4명", text):
            facts["company_size"] = "5인 미만"
        m = re.search(r"\d+\s*(?:년|개월)(?:\s*\d+\s*개월)?\s*(?:간|동안|째|정도)?\s*(?:근무|일하|일했|다녔|재직)"
                      r"|\d{4}\s*년[^.]{0,12}입사|입사\D{0,10}\d{4}", text)
        if m:
            facts["employment_period"] = m.group(0)
        if amounts:
            facts["amount"] = amounts[0]
        if re.search(r"카톡|카카오톡|문자|말로|구두|전화로", text) and re.search(r"해고|나오지 말|잘렸", text):
            facts["written_notice"] = "서면 아님(구두·메신저)"
        elif re.search(r"해고통지서|서면|문서로|이메일", text):
            facts["written_notice"] = "서면(또는 이메일) 받음"
    elif field == "lease":
        if amounts:
            facts["deposit_amount"] = amounts[0]
        end = _date_near(dates, EVENT_WORDS["lease"]) or (dates[-1]["date"] if dates else None)
        if end:
            facts["contract_end_date"] = end
        if re.search(r"전입|확정일자", text):
            facts["registration"] = re.search(r"[^.]*(?:전입|확정일자)[^.]*", text).group(0).strip()
        if re.search(r"연락\s*(?:두절|안\s*돼|이\s*안|을\s*안)|잠적|경매", text):
            facts["landlord_status"] = "연락 두절 또는 경매"
    elif field == "family":
        m = re.search(r"(?:결혼|혼인)\D{0,6}(\d+)\s*년|(\d+)\s*년\s*(?:차|째)", text)
        if m:
            facts["marriage_period"] = f"{m.group(1) or m.group(2)}년"
        for k, v in {"외도": "배우자 외도", "바람": "배우자 외도", "폭행": "가정폭력", "폭언": "폭언",
                     "시댁": "시댁 갈등", "도박": "도박", "생활비": "경제 문제", "성격": "성격 차이"}.items():
            if k in text:
                facts["main_cause"] = v
                break
        if re.search(r"아이|자녀|아들|딸", text):
            facts["children"] = "있음"
        elif re.search(r"자녀\s*(?:는\s*)?없|아이\s*(?:는\s*)?없", text):
            facts["children"] = "없음"
        known = _date_near(dates, ["알게", "발견"])
        if known:
            facts["known_date"] = known
    elif field == "inheritance":
        dd = _date_near(dates, EVENT_WORDS["inheritance"])
        if dd:
            facts["death_date"] = dd
        for k in ["아버지", "어머니", "부친", "모친", "남편", "아내", "할아버지", "할머니"]:
            if k in text:
                facts["relationship"] = f"고인의 자녀/배우자 (언급: {k})"
                break
        if re.search(r"증여|유언|빚|채무|대출", text):
            facts["dispute_detail"] = re.search(r"[^.]*(?:증여|유언|빚|채무|대출)[^.]*", text).group(0).strip()
        known = _date_near(dates, ["알게", "알았", "확인"])
        if known:
            facts["known_date"] = known
        if amounts:
            facts["estate_value"] = amounts[0]
    elif field == "criminal":
        if re.search(r"고소를?\s*당|피의자|출석\s*요구|출석하라|조사\s*받|입건", text):
            facts["role"] = "피의자(수사 대상)"
        elif re.search(r"피해|당했|속았|고소하고|처벌", text):
            facts["role"] = "피해자"
        if ev:
            facts["event_date"] = ev
        ev_words = [w for w in ["캡처", "녹음", "이체", "송금", "차용증", "문자", "카톡", "게시글", "영상", "증인"] if w in text]
        if ev_words:
            facts["evidence"] = ", ".join(ev_words)
        if re.search(r"출석|소환|연락\s*(?:이\s*)?왔|조사", text):
            facts["investigation_status"] = "수사기관 연락 있음"
        if amounts:
            facts["amount"] = amounts[0]
    elif field == "traffic":
        ad = _date_near(dates, EVENT_WORDS["traffic"]) or (dates[0]["date"] if dates else None)
        if ad:
            facts["accident_date"] = ad
        m = re.search(r"(\d+)\s*주\s*(?:진단|치료)|입원|골절|수술|후유", text)
        if m:
            facts["injury"] = m.group(0)
        if re.search(r"보험", text):
            facts["insurance"] = re.search(r"[^.]*보험[^.]*", text).group(0).strip()
        if re.search(r"안전벨트|안전띠|신호|중앙선|과속", text):
            facts["fault"] = re.search(r"[^.]*(?:안전벨트|안전띠|신호|중앙선|과속)[^.]*", text).group(0).strip()
        if amounts:
            facts["amount"] = amounts[0]
    elif field == "contract":
        for k, v in {"매매": "매매", "계약금": "매매", "빌려": "대여", "대여": "대여", "차용": "대여",
                     "용역": "용역", "납품": "납품", "공사": "도급(공사)"}.items():
            if k in text:
                facts["contract_type"] = v
                break
        if amounts:
            facts["amount"] = amounts[0]
        if ev:
            facts["event_date"] = ev
        docs = [w for w in ["계약서", "차용증", "송금", "이체", "문자", "카톡", "내용증명"] if w in text]
        if docs:
            facts["documents"] = ", ".join(docs)
    return facts


def extract_parties(text: str) -> list[str]:
    pats = [r"주식회사\s*([가-힣A-Za-z0-9]+)", r"([가-힣A-Za-z0-9]+)\s*주식회사", r"\(주\)\s*([가-힣A-Za-z0-9]+)",
            r"㈜\s*([가-힣A-Za-z0-9]+)"]
    out = []
    for p in pats:
        for m in re.finditer(p, text):
            out.append(m.group(1))
    return list(dict.fromkeys(out))


# ---------------------------------------------------------------- 이해충돌
def conflict_check(text: str, parties: list[str]) -> dict:
    """새 고객이 언급한 상대방이 우리 로펌의 기존 의뢰인인지 대조.
    current_client → 충돌(수임 불가), former_client → 충돌 가능(변호사 확인), adverse_party → 충돌 아님."""
    haystack = text + " " + " ".join(parties)
    matches = []
    for r in load_registry():
        for n in r["names"]:
            if len(n) >= 3 and n in haystack:
                matches.append({"name": r["party_name"], "relation": r["relation"], "matter_id": r["matter_id"],
                                "matched_text": n})
                break
    if any(m["relation"] == "current_client" for m in matches):
        status = "conflict"
    elif any(m["relation"] == "former_client" for m in matches):
        status = "possible"
    else:
        status = "none"
    return {"status": status, "matches": matches}


# ---------------------------------------------------------------- 법정 기한 계산
def _add_months(d: date, n: int) -> date:
    y, m = d.year, d.month + n
    while m > 12:
        m -= 12
        y += 1
    for day in (d.day, 30, 29, 28):
        r = _safe_date(y, m, day)
        if r:
            return r
    return d


DEADLINE_RULES = [
    # field, 조건 키워드, 기준일 fact, 개월수, 이름, 근거
    ("labor", ["해고", "잘렸", "나오지 말", "계약 종료", "계약종료"], "event_date", 3, "부당해고 구제신청 기한", "근로기준법 제28조"),
    ("labor", ["임금", "월급", "급여", "체불", "수당"], "event_date", 36, "임금채권 소멸시효", "근로기준법 제49조"),
    ("labor", ["퇴직금"], "event_date", 36, "퇴직금 소멸시효", "근로자퇴직급여 보장법 제10조"),
    ("family", ["외도", "바람", "부정"], "known_date", 6, "부정행위 이혼청구 기한(안 날부터)", "민법 제841조"),
    ("inheritance", ["빚", "채무", "대출", "상속포기", "한정승인"], "known_date|death_date", 3, "상속포기·한정승인 기한", "민법 제1019조"),
    ("inheritance", ["유류분", "증여", "유언", "다 줬", "몰아"], "known_date|death_date", 12, "유류분반환청구 소멸시효(안 때부터)", "민법 제1117조"),
    ("criminal", ["모욕", "욕설", "욕을"], "event_date", 6, "모욕죄 고소기간(범인을 안 날부터)", "형사소송법 제230조"),
    ("traffic", ["사고"], "accident_date", 36, "손해배상청구 소멸시효(안 날부터)", "민법 제766조"),
]


def compute_deadlines(field: str, text: str, facts: dict, ref: date) -> list[dict]:
    out = []
    for f, words, base_keys, months, name, basis in DEADLINE_RULES:
        if f != field or not any(w in text for w in words):
            continue
        base = None
        for key in base_keys.split("|"):
            if facts.get(key):
                base = facts[key]
                break
        if not base:
            out.append({"name": name, "basis": basis, "deadline": None, "days_left": None,
                        "note": "기준일 정보가 없어 계산 불가"})
            continue
        try:
            b = date.fromisoformat(str(base))
        except ValueError:
            continue
        dl = _add_months(b, months)
        out.append({"name": name, "basis": basis, "base_date": b.isoformat(), "deadline": dl.isoformat(),
                    "days_left": (dl - ref).days})
    return out


# ---------------------------------------------------------------- 쟁점 정리(대체 로직)
ISSUE_SPOTTERS = {
    "labor": [
        (r"카톡|카카오톡|문자|말로|구두|전화로", "해고사유·시기 서면통지(근로기준법 제27조) 흠결 여부", "fav",
         "해고를 서면이 아닌 방식으로만 통보받았다면 절차 위반으로 해고 효력이 부정될 수 있음"),
        (r"성과|실적|평가|저성과|PIP", "저성과 해고의 정당성(개선 기회 부여 여부)", "unfav",
         "회사가 교육·전환배치 등 개선 기회를 충분히 줬다면 해고가 정당하다고 판단될 여지"),
        (r"프리랜서|3\.3|위촉|사업소득", "근로기준법상 근로자성 인정 여부", "neutral",
         "계약 형식보다 지휘·감독, 근무시간·장소 지정 등 실질로 판단"),
        (r"퇴직금.*(?:포함|매달|매월)|(?:포함|매달|매월).*퇴직금", "퇴직금 분할지급 약정의 효력", "fav",
         "월급에 퇴직금을 포함한 약정은 원칙적으로 무효"),
        (r"위약금|교육비|중도\s*퇴사", "위약금 약정의 효력(근로기준법 제20조)", "fav", "근로자에게 위약금을 미리 정하는 약정은 금지"),
        (r"임금|월급|급여|체불|수당", "미지급 임금·금품청산(14일) 위반 여부", "fav", "퇴직 후 14일 내 미지급 시 형사처벌 대상"),
    ],
    "lease": [
        (r"이사|전출|나가야", "이사 전 임차권등기 완료 여부(대항력 유지)", "unfav",
         "등기 완료 전 이사하면 대항력이 사라질 수 있음"),
        (r"확정일자", "확정일자 및 우선변제권 순위", "neutral", "확정일자와 근저당 설정일의 선후로 배당 순위가 갈림"),
        (r"경매", "경매 배당요구 및 잔여 보증금 대항", "neutral", "전액 배당이 안 되면 잔액은 매수인에게 대항 가능"),
        (r"연락\s*두절|잠적|안\s*돌려|못\s*받", "보증금 반환 지연과 법적 조치(임차권등기명령·소송)", "fav",
         "계약 종료 후 미반환 시 임차권등기명령 신청 가능"),
        (r"갱신|실거주", "계약갱신요구권 행사 및 거절의 정당성", "neutral", "임대인 실거주 사유 진위가 쟁점"),
    ],
    "family": [
        (r"외도|바람|부정", "배우자 부정행위(민법 제840조 제1호) 및 위자료", "fav", "부정행위 입증 시 재판상 이혼 및 위자료 청구 가능"),
        (r"제가\s*바람|내가\s*바람|제\s*잘못|저의\s*외도", "유책배우자의 이혼청구 제한", "unfav", "유책배우자 청구는 원칙적으로 불허"),
        (r"재산|아파트|집|예금", "재산분할 대상과 기여도", "neutral", "이혼 후 2년 내 청구"),
        (r"아이|자녀|양육", "친권·양육권 및 양육비", "neutral", "자녀 복리가 최우선 기준"),
    ],
    "inheritance": [
        (r"증여|몰아|다\s*줬|유언", "유류분 침해 여부와 반환청구", "fav", "자녀·배우자는 법정상속분의 1/2 보장"),
        (r"빚|채무|대출", "상속채무와 상속포기·한정승인 기한", "neutral", "안 날부터 3개월"),
        (r"형제|누나|오빠|동생|언니", "공동상속인 간 상속재산분할", "neutral", "특별수익·기여분 고려"),
    ],
    "criminal": [
        (r"빌려|차용|돈을?\s*안\s*갚|갚지", "차용금 사기의 편취 범의(차용 당시 변제능력)", "neutral",
         "차용 당시 갚을 의사·능력이 있었다면 민사 문제에 그칠 수 있음"),
        (r"단톡|카톡방|채팅방|커뮤니티|SNS|게시|댓글|블로그", "명예훼손 공연성(전파가능성)", "neutral",
         "특정 소수 상대 발언도 전파 가능성이 있으면 공연성 인정 가능"),
        (r"허위|거짓", "허위사실 적시 여부(가중처벌)", "neutral", "허위 여부에 따라 법정형이 크게 달라짐"),
        (r"피의자|출석|소환|조사\s*받|고소를?\s*당", "피의자 조사 대응 및 진술 전략", "unfav", "출석 전 변호인 조력 필요"),
        (r"공익|사실\s*확인|문제\s*제기", "위법성 조각(형법 제310조)·발언 경위", "fav", "공익 목적·사실 확인 과정 발언은 신중 판단"),
    ],
    "traffic": [
        (r"안전벨트|안전띠", "안전띠 미착용 과실상계", "unfav", "미착용이 손해를 키웠다면 배상액 감액 가능"),
        (r"동승|태워", "호의동승 감액 여부", "neutral", "호의동승만으로 당연 감액되지 않음"),
        (r"신호|교차로|중앙선", "신호·교차로 과실비율", "neutral", "12대 중과실 해당 시 형사처벌 특례 배제"),
        (r"후유|장해|일실|휴업", "후유장해·일실수입 산정", "fav", "노동능력상실률 감정으로 배상액 증액 가능"),
        (r"보험사|합의금|제시", "보험사 제시액의 적정성", "neutral", "판결 기준 산정액과 비교 필요"),
    ],
    "contract": [
        (r"계약금|배액|해제", "계약금 해제(민법 제565조)와 이행착수 여부", "neutral", "상대방이 이행에 착수했으면 해약금 해제 불가"),
        (r"중도금|잔금", "이행착수 시점", "fav", "중도금 일부 입금도 이행착수"),
        (r"빌려|대여|차용|갚지", "대여금 반환청구와 절차(지급명령·소액사건)", "fav", "차용증·송금내역이 핵심 증거"),
    ],
}


def rule_issues(field: str, text: str) -> list[dict]:
    out = []
    for pat, issue, polarity, note in ISSUE_SPOTTERS.get(field, []):
        if re.search(pat, text):
            out.append({"issue": issue, "polarity": polarity, "note": note})
    return out


# ---------------------------------------------------------------- 변호사 배정
def pick_lawyer(field: str, urgent: bool) -> dict | None:
    lawyers = [l for l in load_json("internal/lawyers.json") if field in l["fields"]]
    if not lawyers:
        return None
    load_rank = {"low": 0, "medium": 1, "high": 2}
    if urgent:  # 긴급 사건은 경력 우선, 그다음 업무량
        lawyers.sort(key=lambda l: (-l["years"], load_rank[l["current_load"]]))
    else:       # 일반 사건은 주전공(첫 분야) + 업무량 적은 순
        lawyers.sort(key=lambda l: (l["fields"][0] != field, load_rank[l["current_load"]], -l["years"]))
    return lawyers[0]


def fee_items(field: str) -> list[dict]:
    return [i for i in load_json("internal/fee_schedule.json")["items"] if i["field"] == field]
