"""김앤장 법률사무소 AI 사전상담 — 도입 제안 데모 웹 UI

    streamlit run streamlit_app.py

화면 구성
- 홈: 고객 상담 / 변호사 로그인 진입
- 고객: 비회원 상담 가능, 로그인 시 내 상담 기록 저장·열람 (내부 자료는 절대 표시 안 함)
- 변호사(로그인 필수): 검토 대기 큐, 사건 브리프(내부), RAG 근거, Workflow 경로, 검토 결정(HITL)
"""
from __future__ import annotations

import html
import json
from datetime import date
from pathlib import Path

import streamlit as st

from app import rules, store
from app.graph import get_graph
from app.llm import is_online
from app.runner import path_of, resume, start

POLICY = rules.firm_policy()
FIRM = POLICY["firm_name"]
DEMO_LABEL = POLICY.get("demo_label", "데모 · 가상 데이터")
CASES = json.loads((Path(__file__).parent / "tests" / "test_cases.json").read_text(encoding="utf-8"))

st.set_page_config(page_title=f"{FIRM} · AI 사전상담", page_icon="⚖️", layout="wide",
                   initial_sidebar_state="collapsed")

# ================================================================ 스타일
st.markdown("""
<style>
@import url('https://cdn.jsdelivr.net/gh/orioncactus/pretendard@v1.3.9/dist/web/variable/pretendardvariable.min.css');
:root { --navy:#0B1F3A; --navy2:#1C3559; --gold:#B08D57; --paper:#F7F5F0; --line:#E4DED3; --ink:#1F2937; --muted:#6B7280; }
html, body, [class*="css"], .stMarkdown, .stTextInput, .stTextArea, button { font-family: 'Pretendard Variable', Pretendard, -apple-system, sans-serif !important; }
.stApp { background: var(--paper); }
#MainMenu, footer, [data-testid="stToolbar"] { visibility: hidden; }
header[data-testid="stHeader"] { background: transparent; height: 0; }
.block-container { padding-top: 1.2rem; max-width: 1280px; }
h1, h2, h3 { color: var(--navy); letter-spacing: -0.02em; }

.topbar { display:flex; align-items:center; justify-content:space-between; background: var(--navy);
  color:#fff; padding: 14px 26px; border-radius: 16px; margin-bottom: 22px; box-shadow: 0 6px 24px rgba(11,31,58,.18); }
.brand { display:flex; align-items:center; gap:14px; }
.brand-mark { width:38px; height:38px; border-radius:10px; background: linear-gradient(135deg, var(--gold), #D9BC8C);
  display:flex; align-items:center; justify-content:center; font-weight:800; color: var(--navy); font-size:18px; }
.brand-name { font-size:19px; font-weight:700; letter-spacing:-0.02em; }
.brand-sub { font-size:12.5px; color:#C9D2E0; margin-top:1px; }
.chip { display:inline-block; padding: 4px 11px; border-radius: 999px; font-size: 12px; font-weight:600; }
.chip-demo { background: rgba(176,141,87,.18); color: #E8D3AE; border: 1px solid rgba(176,141,87,.5); }
.chip-user { background: rgba(255,255,255,.1); color:#fff; margin-left:8px; }

.hero { background: linear-gradient(120deg, #0B1F3A 0%, #1C3559 60%, #2B4A73 100%); color:#fff; border-radius: 22px;
  padding: 46px 48px; margin-bottom: 26px; position: relative; overflow:hidden; }
.hero:after { content:""; position:absolute; right:-80px; top:-80px; width:320px; height:320px; border-radius:50%;
  background: radial-gradient(circle, rgba(176,141,87,.35), transparent 70%); }
.hero h1 { color:#fff; font-size: 34px; margin: 0 0 10px 0; line-height:1.3; }
.hero p { color:#D5DCE7; font-size: 16px; margin:0; max-width: 640px; line-height:1.65; }
.hero .gold { color: #E3C48F; }

.card { background:#fff; border:1px solid var(--line); border-radius: 18px; padding: 24px 26px; height:100%;
  box-shadow: 0 2px 10px rgba(15,23,42,.04); }
/* 홈 카드 3개 높이를 맞춰서 아래 버튼이 같은 줄에 오게 함 */
.home-card { min-height: 300px; margin-bottom: 12px; display:flex; flex-direction:column; }
.card h3 { margin: 6px 0 8px 0; font-size: 20px; }
.card p, .card li { color: var(--muted); font-size: 14.5px; line-height:1.65; }
.card .icon { font-size: 26px; }
.kicker { font-size:12px; font-weight:700; color: var(--gold); letter-spacing:.08em; text-transform: uppercase; }

[data-testid="stVerticalBlockBorderWrapper"] { background:#fff; border-radius:16px !important; border-color: var(--line) !important; }
.stButton > button { border-radius: 10px; font-weight: 600; padding: 0.5rem 1.1rem; border: 1px solid var(--line); }
.stButton > button[kind="primary"] { background: var(--navy); border-color: var(--navy); }
.stButton > button[kind="primary"]:hover { background: var(--navy2); border-color: var(--navy2); }
.stTextArea textarea, .stTextInput input { border-radius: 12px !important; }
.stTabs [data-baseweb="tab-list"] { gap: 4px; }
.stTabs [data-baseweb="tab"] { background: #EFEBE3; border-radius: 10px 10px 0 0; padding: 8px 16px; }
.stTabs [aria-selected="true"] { background: #fff !important; color: var(--navy) !important; font-weight:700; }
[data-testid="stChatMessage"] { background: #fff; border: 1px solid var(--line); border-radius: 16px; }
[data-testid="stChatMessage"] h3 { font-size: 17px; margin-top: 14px; }
[data-testid="stChatMessage"] li, [data-testid="stChatMessage"] p { font-size: 15px; line-height: 1.7; }

.badge { display:inline-block; padding: 3px 10px; border-radius: 999px; font-size: 12px; font-weight: 700; }
.b-high { background:#FDE8E8; color:#B42318; } .b-medium { background:#FEF3C7; color:#92400E; }
.b-low { background:#DCFCE7; color:#166534; } .b-none { background:#EEF2F7; color:#475569; }
.b-wait { background:#FFF1DB; color:#9A5B00; } .b-done { background:#E7EEF9; color:#1C3559; }

.steps { display:flex; gap:6px; margin: 4px 0 18px 0; }
.step { flex:1; text-align:center; font-size:12.5px; padding: 9px 4px; border-radius: 10px; background:#EFEBE3; color:#8A8174; font-weight:600; }
.step.on { background: var(--navy); color:#fff; } .step.cur { background: var(--gold); color:#fff; }

.metric { background:#fff; border:1px solid var(--line); border-radius:16px; padding:16px 20px; }
.metric .v { font-size: 28px; font-weight: 800; color: var(--navy); } .metric .k { font-size: 13px; color: var(--muted); }
.qrow-title { font-weight:700; color: var(--ink); font-size: 14.5px; }
.qrow-meta { color: var(--muted); font-size: 12.5px; margin-top:3px; }
.disclaimer { font-size: 12px; color: var(--muted); text-align:center; margin-top: 30px; }
</style>
""", unsafe_allow_html=True)

# ================================================================ 세션
ss = st.session_state
for k, v in {"page": "home", "user": None, "tid": None, "ref": date(2026, 11, 28), "sel": None,
             "draft": ""}.items():
    ss.setdefault(k, v)


def go(page: str, **kw):
    ss.page = page
    for k, v in kw.items():
        ss[k] = v
    st.rerun()


def esc(s) -> str:
    return html.escape(str(s or ""))


def badge(text: str, cls: str) -> str:
    return f'<span class="badge {cls}">{esc(text)}</span>'


RISK_KO = {"high": "고위험", "medium": "주의", "low": "일반"}


def risk_badge(level):
    return badge(RISK_KO.get(level, "미판정"), f"b-{level or 'none'}")


def status_badge(status):
    return badge(status, "b-wait" if status in ("변호사 검토 대기", "추가 정보 요청") else "b-done")


# ================================================================ 실행 헬퍼 (상태는 항상 DB 기준)
def do_start(text: str):
    state, pending, tid = start(text, reference_date=ss.ref.isoformat())
    owner = ss.user["username"] if ss.user and ss.user["role"] == "client" else None
    store.save(tid, owner, state, pending)
    ss.tid = tid


def do_resume(tid: str, value):
    state, pending = resume(tid, value)
    store.save(tid, None, state, pending)


# ================================================================ 상단 바
def topbar():
    u = ss.user
    who = f'<span class="chip chip-user">{"🧑‍⚖️" if u and u["role"] == "lawyer" else "👤"} {esc(u["display_name"])}</span>' if u else ""
    mode = "LLM" if is_online() else "규칙 기반"
    st.markdown(f"""
    <div class="topbar">
      <div class="brand"><div class="brand-mark">K</div>
        <div><div class="brand-name">{esc(FIRM)} · AI 사전상담</div>
             <div class="brand-sub">신규 고객 1차 상담 자동화 · RAG + LangGraph · 실행 모드 {mode}</div></div></div>
      <div><span class="chip chip-demo">{esc(DEMO_LABEL)}</span>{who}</div>
    </div>""", unsafe_allow_html=True)
    cols = st.columns([0.8, 1, 1.4, 4.6, 1.1])
    if cols[0].button("홈", width="stretch"):
        go("home")
    if cols[1].button("상담하기", width="stretch"):
        go("client", tid=None)
    if ss.user and ss.user["role"] == "lawyer":
        if cols[2].button("변호사 대시보드", width="stretch"):
            go("lawyer")
    if ss.user:
        if cols[4].button("로그아웃", width="stretch"):
            go("home", user=None, tid=None, sel=None)
    else:
        if cols[4].button("로그인", width="stretch"):
            go("login")


# ================================================================ 홈
def page_home():
    st.markdown("""
    <div class="hero">
      <div class="kicker" style="color:#E3C48F">AI Intake Assistant</div>
      <h1>변호사를 만나기 전,<br><span class="gold">사건 정리는 AI가 먼저</span> 해 드립니다.</h1>
      <p>상황을 편하게 말씀해 주시면 필요한 정보를 여쭙고, 관련 법령·판례를 찾아 일반 정보를 안내합니다.
         정리된 내용은 해당 분야 변호사에게 바로 전달되어 상담 시간을 아껴 드립니다.</p>
    </div>""", unsafe_allow_html=True)
    c1, c2, c3 = st.columns(3, gap="medium")
    with c1:
        st.markdown("""<div class="card home-card"><div class="icon">💬</div><div class="kicker">For Clients</div>
        <h3>AI 사전상담 시작</h3><p>회원가입 없이 바로 상담할 수 있습니다. 로그인하면 상담 기록이 저장되어 언제든 다시 볼 수 있습니다.</p></div>""",
                    unsafe_allow_html=True)
        if st.button("상담 시작하기 →", type="primary", width="stretch"):
            go("client", tid=None)
    with c2:
        st.markdown("""<div class="card home-card"><div class="icon">🧑‍⚖️</div><div class="kicker">For Attorneys</div>
        <h3>변호사 대시보드</h3><p>고위험 사건 검토 대기열, 사건 브리프(내부 유사 사건·수임료 기준 포함), 근거 판례와 실행 경로를 확인합니다.</p></div>""",
                    unsafe_allow_html=True)
        if st.button("변호사 로그인 →", width="stretch"):
            go("login", login_role="lawyer")
    with c3:
        st.markdown("""<div class="card home-card"><div class="icon">🔒</div><div class="kicker">Confidentiality</div>
        <h3>내부 정보는 고객에게 비공개</h3><p>내부 사건 기록·수임료·의뢰인 명단은 변호사 화면에서만 사용되며, 고객 안내문은 기밀 필터를 거쳐 발송됩니다.</p></div>""",
                    unsafe_allow_html=True)
    st.markdown(f'<div class="disclaimer">본 화면은 {esc(FIRM)} 대상 도입 제안 데모입니다. '
                '판례·법령은 실제 공개 자료이며, 변호사·수임료·사건 기록·의뢰인 정보는 모두 가상 데이터입니다.</div>',
                unsafe_allow_html=True)


# ================================================================ 로그인 / 회원가입
def page_login():
    _, mid, _ = st.columns([1, 1.4, 1])
    with mid:
        st.markdown("### 로그인")
        t_client, t_lawyer, t_signup = st.tabs(["고객 로그인", "변호사 로그인", "고객 회원가입"])
        if ss.get("login_role") == "lawyer":
            st.caption("변호사 계정은 '변호사 로그인' 탭을 이용하세요.")
        with t_client:
            with st.form("lc"):
                u = st.text_input("아이디")
                p = st.text_input("비밀번호", type="password")
                if st.form_submit_button("로그인", type="primary", width="stretch"):
                    user = store.authenticate(u, p, "client")
                    if user:
                        go("client", user=user, tid=None)
                    st.error("아이디 또는 비밀번호가 올바르지 않습니다.")
            st.caption("데모 계정: client1 / demo1234")
        with t_lawyer:
            with st.form("ll"):
                u = st.text_input("변호사 아이디")
                p = st.text_input("비밀번호", type="password")
                if st.form_submit_button("변호사 로그인", type="primary", width="stretch"):
                    user = store.authenticate(u, p, "lawyer")
                    if user:
                        go("lawyer", user=user, sel=None)
                    st.error("아이디 또는 비밀번호가 올바르지 않습니다.")
            st.caption("데모 계정: l01 ~ l08 / demo1234 (예: l05 = 상속·가사, l07 = 형사)")
        with t_signup:
            with st.form("su"):
                name = st.text_input("이름(표시용)")
                u = st.text_input("아이디 (영문·숫자 4자 이상)")
                p = st.text_input("비밀번호 (8자 이상)", type="password")
                if st.form_submit_button("가입하기", width="stretch"):
                    ok, msg = store.signup_client(u, p, name)
                    (st.success if ok else st.error)(msg)


# ================================================================ 고객 화면
STEPS = [("접수", {"intake"}), ("정보 확인", {"sufficiency_check", "ask_client"}),
         ("법령·판례 검색", {"retrieve", "grade_retrieval"}), ("분석", {"analyze", "risk_assess"}),
         ("변호사 검토", {"human_review"}), ("안내 완료", {"confidentiality_guard"})]


def stepper(path: list[str], pending: dict, final: bool):
    visited = set(path)
    cur = {"ask_client": 1, "human_review": 4}.get(pending.get("type"))
    cells = []
    for i, (label, nodes) in enumerate(STEPS):
        cls = "cur" if i == cur else ("on" if visited & nodes or (final and i == 5) else "")
        cells.append(f'<div class="step {cls}">{i + 1}. {label}</div>')
    st.markdown(f'<div class="steps">{"".join(cells)}</div>', unsafe_allow_html=True)


def page_client():
    is_client = ss.user and ss.user["role"] == "client"
    side, main = st.columns([1, 2.6], gap="large") if is_client else (None, st.container())

    if is_client:
        with side:
            st.markdown("#### 내 상담 기록")
            if st.button("＋ 새 상담", type="primary", width="stretch"):
                go("client", tid=None)
            for r in store.list_for_client(ss.user["username"]):
                with st.container(border=True):
                    st.markdown(f'<div class="qrow-title">{esc(r["title"])}…</div>'
                                f'<div class="qrow-meta">{esc(r["updated_at"])} · {esc(r["field_label"] or "")}</div>'
                                f'<div style="margin-top:6px">{status_badge(r["status"])}</div>', unsafe_allow_html=True)
                    if st.button("열기", key=f"open_{r['id']}", width="stretch"):
                        go("client", tid=r["id"])

    with main:
        if not ss.tid:
            st.markdown("### 어떤 일로 상담을 원하시나요?")
            st.caption("언제, 누구와, 무슨 일이 있었는지 편하게 적어 주세요. 부족한 부분은 AI가 다시 여쭙겠습니다.")
            if not ss.user:
                st.info("비회원으로 상담 중입니다. 로그인하시면 상담 기록이 저장됩니다.", icon="ℹ️")
            with st.expander("시연용 예시 · 설정"):
                pick = st.selectbox("예시 사례", [f"{c['id']} · {c['category']}" for c in CASES])
                if st.button("예시 불러오기"):
                    ss.draft = next(c for c in CASES if pick.startswith(c["id"]))["input"]
                    st.rerun()
                ss.ref = st.date_input("법정 기한 계산 기준일", value=ss.ref)
            text = st.text_area("상담 내용", value=ss.draft, height=180, label_visibility="collapsed",
                                placeholder="예) 회사에서 3년 일했는데 지난달 사장이 카톡으로 내일부터 나오지 말라고 했어요. 직원은 30명 정도입니다.")
            if st.button("AI 사전상담 시작", type="primary", disabled=not text.strip()):
                with st.spinner("상담 내용을 정리하고 관련 법령·판례를 찾고 있습니다..."):
                    do_start(text)
                ss.draft = ""
                st.rerun()
            return

        rec = store.get(ss.tid)
        if not rec:
            st.warning("상담 기록을 찾을 수 없습니다.")
            return
        s, pending = rec["state"], rec["pending"]
        if is_client and rec["username"] and rec["username"] != ss.user["username"]:
            st.error("본인의 상담 기록만 볼 수 있습니다.")
            return

        top = st.columns([4, 1])
        top[0].markdown(f"### {esc(s.get('field_label') or '상담')}  {status_badge(rec['status'])}", unsafe_allow_html=True)
        if top[1].button("새로고침", width="stretch"):
            st.rerun()
        stepper(path_of(s), pending, bool(s.get("final_status")))

        with st.chat_message("user", avatar="👤"):
            st.write(s.get("client_input", ""))
        for c in s.get("clarifications", []):
            with st.chat_message("assistant", avatar="⚖️"):
                st.markdown("\n".join(f"- {q}" for q in c["questions"]))
            with st.chat_message("user", avatar="👤"):
                st.write(c["answer"])

        if pending.get("type") == "ask_client":
            with st.chat_message("assistant", avatar="⚖️"):
                st.markdown("정확한 안내를 위해 몇 가지만 더 여쭤볼게요.\n\n" + "\n".join(f"- {q}" for q in pending["questions"]))
            ans = st.text_area("답변", key=f"ans_{ss.tid}_{pending['round']}", height=110)
            if st.button("답변 보내기", type="primary", disabled=not ans.strip()):
                with st.spinner("다시 분석하고 있습니다..."):
                    do_resume(ss.tid, ans)
                st.rerun()
        elif pending.get("type") == "human_review":
            with st.container(border=True):
                st.markdown("#### ⏳ 담당 변호사가 내용을 확인하고 있습니다")
                st.write("기한이 임박했거나 신속한 판단이 필요한 사안으로 보여 변호사가 먼저 검토합니다. "
                         "검토가 끝나면 이 화면에서 안내를 확인하실 수 있습니다.")
                st.caption("시연: 다른 브라우저(또는 시크릿 창)에서 변호사 계정으로 로그인해 결정하면 '새로고침' 후 결과가 표시됩니다.")
        elif s.get("client_response"):
            with st.chat_message("assistant", avatar="⚖️"):
                st.markdown(s["client_response"])
            if not ss.user:
                st.info("로그인하시면 이 상담 기록을 저장해 두고 다시 볼 수 있습니다.", icon="💾")


# ================================================================ 변호사 대시보드
def workflow_dot(visited: list[str], current: str | None = None) -> str:
    ko = {"intake": "접수·사실관계", "out_of_scope_reply": "전문그룹 연결", "conflict_check": "이해충돌 확인",
          "conflict_reply": "수임 불가 안내", "sufficiency_check": "정보 충분성", "ask_client": "추가 질문 (HITL)",
          "retrieve": "RAG 검색", "grade_retrieval": "검색 품질 평가", "rewrite_query": "검색어 재작성",
          "analyze": "쟁점 분석", "risk_assess": "위험도 판정", "human_review": "변호사 검토 (HITL)",
          "compose": "답변 생성", "confidentiality_guard": "기밀 필터", "redact": "기밀 삭제"}
    g = get_graph().get_graph()
    L = ['digraph G { rankdir=TB; bgcolor="transparent"; size="7.5,12"; nodesep=0.35; ranksep=0.35;',
         'node [shape=box, style="rounded,filled", fontname="sans-serif", fontsize=11, color="#CFC7B8", fontcolor="#1F2937"];',
         'edge [fontsize=9, color="#B9B2A5"];']
    for nid in g.nodes:
        if nid in ("__start__", "__end__"):
            L.append(f'"{nid}" [label="{"시작" if nid == "__start__" else "종료"}", shape=ellipse, fillcolor="#EFEBE3"];')
            continue
        cnt = visited.count(nid)
        if nid == current:
            attrs = 'fillcolor="#B08D57", fontcolor="white", color="#B08D57"'
        elif cnt:
            attrs = 'fillcolor="#0B1F3A", fontcolor="white", color="#0B1F3A"'
        else:
            attrs = 'fillcolor="white"'
        L.append(f'"{nid}" [label="{ko.get(nid, nid)}{f" ×{cnt}" if cnt > 1 else ""}", {attrs}];')
    seq = set(zip(["__start__"] + visited, visited + ([] if current else ["__end__"])))
    for e in g.edges:
        used = (e.source, e.target) in seq
        style = "dashed" if e.conditional else "solid"
        hi = ', color="#B08D57", penwidth=2.4' if used else ""
        L.append(f'"{e.source}" -> "{e.target}" [style={style}{hi}];')
    L.append("}")
    return "\n".join(L)


def page_lawyer():
    if not ss.user or ss.user["role"] != "lawyer":
        st.warning("변호사 로그인이 필요합니다.")
        if st.button("변호사 로그인", type="primary"):
            go("login", login_role="lawyer")
        return
    me = ss.user["lawyer_id"]
    rows = store.list_for_lawyer()
    waiting = [r for r in rows if r["status"] == "변호사 검토 대기"]
    m = st.columns(4)
    for col, (k, v) in zip(m, [("검토 대기", len(waiting)), ("내 담당", sum(1 for r in rows if r["lawyer_id"] == me)),
                               ("고위험", sum(1 for r in rows if r["risk_level"] == "high")), ("전체 접수", len(rows))]):
        col.markdown(f'<div class="metric"><div class="k">{k}</div><div class="v">{v}</div></div>', unsafe_allow_html=True)
    st.write("")

    left, right = st.columns([1.05, 2.4], gap="large")
    with left:
        st.markdown("#### 사건 목록")
        flt = st.radio("필터", ["전체", "검토 대기", "내 담당"], horizontal=True, label_visibility="collapsed")
        shown = waiting if flt == "검토 대기" else [r for r in rows if r["lawyer_id"] == me] if flt == "내 담당" else rows
        if not shown:
            st.caption("해당하는 사건이 없습니다. 고객 화면에서 상담을 접수해 보세요.")
        for r in shown:
            with st.container(border=True):
                st.markdown(f'<div class="qrow-title">{esc(r["title"])}…</div>'
                            f'<div class="qrow-meta">{esc(r["updated_at"])} · {esc(r["field_label"] or "-")} · '
                            f'담당 {esc(r["lawyer_name"] or "-")}</div>'
                            f'<div style="margin-top:6px">{status_badge(r["status"])} {risk_badge(r["risk_level"])}</div>',
                            unsafe_allow_html=True)
                if st.button("열기", key=f"l_{r['id']}", width="stretch"):
                    ss.sel = r["id"]
                    st.rerun()

    with right:
        if not ss.sel:
            st.markdown('<div class="card"><h3>사건을 선택하세요</h3><p>왼쪽 목록에서 사건을 열면 사건 브리프, 근거 판례, '
                        '실행 경로를 확인하고 검토 대기 사건은 바로 결정할 수 있습니다.</p></div>', unsafe_allow_html=True)
            return
        rec = store.get(ss.sel)
        s, pending = rec["state"], rec["pending"]
        st.markdown(f"### {esc(s.get('field_label') or '-')}  {status_badge(rec['status'])} {risk_badge(rec['risk_level'])}",
                    unsafe_allow_html=True)
        st.caption(f"접수 {rec['created_at']} · 고객 {rec['username'] or '비회원'} · 사건 ID {rec['id'][:8]}")
        tabs = st.tabs(["검토·결정", "사건 브리프 🔒", "RAG 근거", "Workflow", "고객 안내문"])

        with tabs[0]:
            with st.container(border=True):
                st.markdown("**고객 진술**")
                st.write(s.get("full_text") or s.get("client_input"))
            if pending.get("type") == "human_review":
                with st.container(border=True):
                    st.markdown("#### 위험 판정 근거")
                    for r in pending["risk"]["reasons"]:
                        st.markdown(f"- {risk_badge(r['level'])} **[{r['rule']}]** {esc(r['text'])}", unsafe_allow_html=True)
                    st.markdown(f"**AI 1차 의견** — {esc(pending.get('preliminary_view'))}")
                    st.markdown(f"**추천 담당** — {esc(pending.get('suggested_lawyer'))}")
                    dl = [d for d in pending.get("deadlines", []) if d.get("deadline")]
                    if dl:
                        st.dataframe([{"기한": d["name"], "마감일": d["deadline"], "남은 일수": d["days_left"]} for d in dl],
                                     hide_index=True, width="stretch")
                with st.form(f"rv_{rec['id']}"):
                    opts = pending["options"]
                    dec = st.radio("결정", list(opts), format_func=lambda k: opts[k])
                    note = st.text_area("고객에게 전달할 메모 (선택)", height=80)
                    if st.form_submit_button("결정 반영 및 고객 안내 발송", type="primary"):
                        with st.spinner("고객 안내문을 생성하고 기밀 필터를 실행합니다..."):
                            do_resume(rec["id"], {"decision": dec, "note": note,
                                                  "reviewed_by": ss.user["display_name"]})
                        st.success("반영되었습니다.")
                        st.rerun()
            elif pending.get("type") == "ask_client":
                st.info("고객의 추가 답변을 기다리는 중입니다.")
            elif s.get("human_review"):
                hr = s["human_review"]
                st.success(f"검토 완료 — {hr.get('reviewed_by', '')} · 결정: {hr.get('decision')} · 메모: {hr.get('note') or '-'}")
            else:
                st.caption("AI가 자동 처리한 일반 사건입니다(변호사 검토 불필요 판정). 브리프를 확인하고 상담 일정을 잡으면 됩니다.")

        with tabs[1]:
            if s.get("lawyer_brief"):
                st.markdown(s["lawyer_brief"])
            else:
                st.json({"분야": s.get("field_label"), "사실관계": s.get("facts"), "부족 정보": s.get("missing_info"),
                         "위험도": s.get("risk")})

        with tabs[2]:
            if s.get("search_terms"):
                c = st.columns(3)
                c[0].metric("검색 품질", s.get("retrieval_quality"))
                c[1].metric("재검색", f"{s.get('retrieval_round', 0)}회")
                c[2].metric("근거 문서", len(s.get("retrieved", [])))
                for t in s.get("trace", []):
                    if t["node"] == "retrieve":
                        st.caption(f"검색 {t['round'] + 1}회차 · 검색어 {', '.join(t['terms'])} → {', '.join(t['top'])}")
                st.markdown("**공개 문서 (고객 안내에 사용)**")
                for d in s.get("retrieved", []):
                    with st.expander(f"{d['citation']} · 관련도 {d.get('relevance')}"):
                        st.write(d["text"])
                        if d.get("source"):
                            st.caption(d["source"])
                st.markdown("**🔒 내부 사건 메모 (변호사 전용)**")
                for d in s.get("internal_refs", []):
                    with st.expander(f"{d['id']} · {d['title']}"):
                        st.write(d["text"])
            else:
                st.caption("검색 단계 전에 종료된 사건입니다 (범위 밖·이해충돌 등).")

        with tabs[3]:
            visited = path_of(s)
            cur = pending.get("type") if pending.get("type") in ("ask_client", "human_review") else None
            st.graphviz_chart(workflow_dot(visited, cur), width="content")
            st.code(" → ".join(visited))
            g = s.get("guard")
            if g:
                st.markdown(f"기밀 필터: {'✅ 통과' if g.get('passed') else '❌ 위반'} {esc(g.get('violations') or '')}")

        with tabs[4]:
            if s.get("client_response"):
                with st.container(border=True):
                    st.markdown(s["client_response"])
            else:
                st.caption("아직 고객 안내문이 생성되지 않았습니다.")


# ================================================================ 라우팅
topbar()
{"home": page_home, "login": page_login, "client": page_client, "lawyer": page_lawyer}.get(ss.page, page_home)()
