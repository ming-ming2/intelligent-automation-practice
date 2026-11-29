"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import {
  ShieldCheck,
  LayoutDashboard,
  FileSearch,
  Workflow,
  BookOpen,
  ChevronDown,
  Plus,
  Search,
  Check,
  ExternalLink,
  Play,
  LoaderCircle,
  CirclePause,
  FileText,
  Network,
  Clock3,
  X,
  RotateCcw,
  AlertCircle,
  CircleCheck,
  Database,
  GitBranch,
  PanelRight,
  ClipboardCheck,
  LockKeyhole,
} from "lucide-react";
import type {
  Case,
  CaseSummary,
  DemoCase,
  Evidence,
  Health,
  Event,
  CaseRequest,
} from "../components/types";
import { ReportView } from "../components/report";
import {
  EvidenceReading,
  DOCUMENT_TITLES,
} from "../components/evidence-reading";

const LABELS: Record<string, string> = {
  intake_case: "조사 요청 접수",
  fetch_transactions: "실제 거래 수집",
  analyze_transactions: "거래 특징 · 제재 대조",
  plan_retrieval: "검색 계획 수립",
  retrieve_guidance: "공식 지침 검색",
  evaluate_gaps: "근거 · 미확인 항목 평가",
  rewrite_query: "검색 질의 재작성",
  expand_investigation: "상대방 추가 조회",
  draft_report: "보고서 초안 생성",
  human_review: "담당자 검토",
  finalize_report: "최종 보고서 확정",
  workflow: "Workflow",
};
const STATUS: Record<string, string> = {
  QUEUED: "접수됨",
  RUNNING: "조사 진행 중",
  AWAITING_REVIEW: "담당자 검토 대기",
  COMPLETED: "검토 완료",
  DEFERRED: "판단 보류",
  FAILED: "실행 실패",
};
const short = (s: string) => `${s.slice(0, 8)}…${s.slice(-5)}`;
async function api<T>(path: string, options?: RequestInit): Promise<T> {
  const response = await fetch(path, options);
  if (!response.ok) {
    let message = "요청을 처리하지 못했습니다.";
    try {
      const data = await response.json();
      message =
        typeof data.detail === "string"
          ? data.detail
          : JSON.stringify(data.detail);
    } catch {}
    throw new Error(message);
  }
  return response.json();
}

function EventList({ events }: { events: Event[] }) {
  const visible = events.filter((e) => e.kind !== "started");
  return (
    <div className="event-list">
      {visible.length ? (
        visible.map((e) => (
          <div className={`event ${e.kind}`} key={e.seq}>
            <div className="event-symbol">
              {e.kind === "routing" ? (
                <GitBranch size={14} />
              ) : e.kind === "waiting" ? (
                <CirclePause size={14} />
              ) : e.kind === "failed" ? (
                <X size={14} />
              ) : (
                <Check size={14} />
              )}
            </div>
            <div>
              <div className="row between">
                <strong>{LABELS[e.node] || e.node}</strong>
                <time>
                  {new Date(e.at).toLocaleTimeString("ko-KR", {
                    hour12: false,
                  })}
                </time>
              </div>
              <p>{e.message}</p>
              {e.evidence_ids?.length ? (
                <span className="trace-link">
                  근거 {e.evidence_ids.join(" · ")}
                </span>
              ) : null}
              {e.action && (
                <span className="badge blue">선택 경로 · {e.action}</span>
              )}
            </div>
          </div>
        ))
      ) : (
        <p className="muted pad">
          조사를 시작하면 실제 실행 이벤트가 표시됩니다.
        </p>
      )}
    </div>
  );
}

export default function Home() {
  const [health, setHealth] = useState<Health | null>(null);
  const [demos, setDemos] = useState<DemoCase[]>([]);
  const [history, setHistory] = useState<CaseSummary[]>([]);
  const [selected, setSelected] = useState<Case | null>(null);
  const [activeId, setActiveId] = useState<string | null>(null);
  const [tab, setTab] = useState("overview");
  const [page, setPage] = useState("workspace");
  const [modal, setModal] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [form, setForm] = useState<CaseRequest>({
    title: "",
    address: "",
    reason: "",
    start_block: 0,
    end_block: 99999999,
    mode: "snapshot",
    initial_query: "",
  });
  const [activeDemo, setActiveDemo] = useState("");
  const [reviewComment, setReviewComment] = useState("");
  const [reviewer, setReviewer] = useState("데모 검토자");
  const [evidenceStatus, setEvidenceStatus] = useState("unverified");
  const [mermaid, setMermaid] = useState("");
  const [filter, setFilter] = useState("");
  const generation = useRef(0);
  const refreshHistory = useCallback(
    () => api<CaseSummary[]>("/api/cases").then(setHistory),
    [],
  );
  useEffect(() => {
    Promise.all([
      api<Health>("/api/health"),
      api<DemoCase[]>("/api/demo-cases"),
      refreshHistory(),
    ])
      .then(([h, d]) => {
        setHealth(h);
        setDemos(d);
      })
      .catch((e) => setError(`백엔드 연결 확인: ${e.message}`));
  }, [refreshHistory]);
  useEffect(() => {
    if (!activeId) return;
    const version = ++generation.current;
    let timeout: ReturnType<typeof setTimeout>;
    const poll = async () => {
      try {
        const item = await api<Case>(`/api/cases/${activeId}`);
        if (version !== generation.current) return;
        setSelected(item);
        if (item.status === "RUNNING" || item.status === "QUEUED")
          timeout = setTimeout(poll, 650);
        else void refreshHistory();
      } catch (e) {
        if (version === generation.current) setError((e as Error).message);
      }
    };
    void poll();
    return () => {
      generation.current++;
      clearTimeout(timeout);
    };
  }, [activeId, busy, refreshHistory]);

  function chooseDemo(d: DemoCase) {
    setForm({
      title: d.title,
      address: d.address,
      reason: d.reason,
      start_block: d.start_block,
      end_block: d.end_block,
      mode: d.mode,
      initial_query: d.initial_query,
    });
    setActiveDemo(d.key);
  }
  function openNew() {
    setError("");
    setModal(true);
    if (demos[0]) chooseDemo(demos[0]);
  }
  async function create(event: React.FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const result = await api<{ id: string }>("/api/cases", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(form),
      });
      setSelected(null);
      setActiveId(result.id);
      setModal(false);
      setPage("workspace");
      setTab("overview");
      void refreshHistory();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  async function review(decision: string) {
    if (!selected) return;
    setBusy(true);
    setError("");
    try {
      await api(`/api/cases/${selected.id}/review`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          decision,
          comment: reviewComment,
          reviewer,
          evidence_status: evidenceStatus,
        }),
      });
      setSelected({ ...selected, status: "RUNNING" });
      setReviewComment("");
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  const running =
    selected?.status === "RUNNING" || selected?.status === "QUEUED";
  const waiting = selected?.status === "AWAITING_REVIEW";
  const stats = selected?.analysis;
  const evidence = selected?.report?.evidence || selected?.evidence || [];
  const lastStarted = selected?.events
    .filter((e) => e.kind === "started")
    .at(-1);
  const completedNodes = new Set(
    selected?.events.filter((e) => e.kind === "completed").map((e) => e.node),
  );
  const nodes = [
    "intake_case",
    "fetch_transactions",
    "analyze_transactions",
    "plan_retrieval",
    "retrieve_guidance",
    "evaluate_gaps",
    "draft_report",
    "human_review",
    "finalize_report",
  ];
  const successfulDocs =
    health?.documents.filter((d) => d.status === "ok") || [];

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <a className="brand" href="/">
          <div className="brand-mark">
            <ShieldCheck size={24} />
          </div>
          <div>
            ChainGuard<span>AI INVESTIGATION PLATFORM</span>
          </div>
        </a>
        <div className="workspace-switch">
          <div className="workspace-avatar">C</div>
          <div>
            <strong>AML Investigation</strong>
            <span>Academic demo workspace</span>
          </div>
          <ChevronDown size={15} />
        </div>
        <div className="nav-label">WORKSPACE</div>
        <nav>
          <button
            className={page === "workspace" ? "nav-item active" : "nav-item"}
            onClick={() => setPage("workspace")}
          >
            <LayoutDashboard size={18} />
            조사 워크스페이스
            <span className="nav-indicator" />
          </button>
          <button
            className={page === "history" ? "nav-item active" : "nav-item"}
            onClick={() => setPage("history")}
          >
            <FileSearch size={18} />
            조사 이력<span className="nav-count">{history.length}</span>
          </button>
          <button
            className={page === "knowledge" ? "nav-item active" : "nav-item"}
            onClick={() => setPage("knowledge")}
          >
            <BookOpen size={18} />
            공식 지식 문서
          </button>
          <button
            className={page === "workflow" ? "nav-item active" : "nav-item"}
            onClick={() => {
              setPage("workflow");
              fetch("/api/workflow")
                .then((r) => r.text())
                .then(setMermaid)
                .catch((e) => setError(e.message));
            }}
          >
            <Workflow size={18} />
            LangGraph 구조
          </button>
        </nav>
        <div className="sidebar-recent">
          <div className="nav-label">RECENT INVESTIGATIONS</div>
          {history.slice(0, 4).map((c) => (
            <button
              key={c.id}
              onClick={() => {
                setActiveId(c.id);
                setPage("workspace");
                setTab("overview");
              }}
              className={`recent-item ${activeId === c.id ? "selected" : ""}`}
            >
              <FileText size={15} />
              <span>
                {c.title}
                <small>{c.id.toUpperCase()}</small>
              </span>
            </button>
          ))}
        </div>
        <div className="sidebar-bottom">
          <div className="demo-callout">
            <LockKeyhole size={16} />
            <strong>발표용 데모 환경</strong>
            <p>
              공개 거래와 공식 문서 기반
              <br />
              최종 판단은 담당자가 수행합니다.
            </p>
          </div>
          <div className="profile">
            <div className="profile-avatar">CG</div>
            <div>
              <strong>조사 담당자</strong>
              <span>Human reviewer</span>
            </div>
            <span className="profile-dot" />
          </div>
        </div>
      </aside>
      <div className="main-shell">
        <header className="topbar">
          <div className="breadcrumbs">
            Workspace<span>/</span>
            <strong>
              {page === "knowledge"
                ? "Knowledge base"
                : page === "history"
                  ? "Case history"
                  : page === "workflow"
                    ? "Workflow architecture"
                    : "Investigation"}
            </strong>
          </div>
          <div className="row">
            <span className={`connection ${health ? "connected" : ""}`}>
              <span />
              {health ? "Backend connected" : "연결 확인 중"}
            </span>
            <span className="top-divider" />
            <span className="tiny muted">ETHEREUM MAINNET</span>
            <div className="chain-icon">Ξ</div>
          </div>
        </header>
        <main>
          <div className="page-heading">
            <div>
              <div className="eyebrow">EVIDENCE INTO ACTION</div>
              <h1>
                {page === "history"
                  ? "조사 이력"
                  : page === "knowledge"
                    ? "공식 지식 문서"
                    : page === "workflow"
                      ? "LangGraph 워크플로우"
                      : "조사 워크스페이스"}
              </h1>
              <p>
                {page === "workspace"
                  ? "거래의 사실부터 검토의 근거까지, 하나의 조사 흐름으로."
                  : page === "knowledge"
                    ? "실제로 수집하고 인덱싱한 공식 문서와 출처를 확인합니다."
                    : page === "workflow"
                      ? "실제 컴파일된 StateGraph와 조건부 경로를 확인합니다."
                      : "접수된 조사와 담당자의 검토 결과를 확인합니다."}
              </p>
            </div>
            <button
              className="button primary"
              onClick={openNew}
              disabled={!health}
            >
              <Plus size={17} />새 조사 접수
            </button>
          </div>
          {error && (
            <div role="alert" className="error-banner">
              <AlertCircle size={18} />
              <span>{error}</span>
              <button aria-label="오류 닫기" onClick={() => setError("")}>
                <X size={16} />
              </button>
            </div>
          )}
          <div className="environment-strip">
            <div className="row">
              <Database size={15} />
              <span>실제 거래 스냅샷</span>
              <span className="strip-dot" />
              <span>
                공식 문서 {successfulDocs.length}개 · {health?.chunk_count || 0}{" "}
                chunks
              </span>
            </div>
            <span className="engine-label">
              {health?.reasoning_mode || "엔진 연결 대기"}
            </span>
          </div>

          {page === "workspace" && (
            <>
              {!selected && !activeId ? (
                <div className="welcome-grid">
                  <section className="welcome-card">
                    <div className="welcome-icon">
                      <FileSearch size={30} />
                    </div>
                    <span className="eyebrow">START AN INVESTIGATION</span>
                    <h2>
                      기록을 확인하고,
                      <br />
                      판단의 근거를 연결하세요.
                    </h2>
                    <p>
                      실제 거래와 공식 지침을 대조해 조사 항목을 구성합니다.
                      <br />
                      부족한 정보는 추가 조회하거나 담당자에게 확인합니다.
                    </p>
                    <button
                      className="button primary"
                      onClick={openNew}
                      disabled={!health}
                    >
                      <Plus size={17} />
                      조사 요청 작성
                    </button>
                    <div className="welcome-foot">
                      <ShieldCheck size={15} />
                      주소 소유자·거래 목적·범죄 여부를 추정하지 않습니다.
                    </div>
                  </section>
                  <section className="panel demo-scenarios">
                    <div className="panel-title">
                      <h2>준비된 시연 사례</h2>
                      <span className="badge neutral">
                        {demos.length} CASES
                      </span>
                    </div>
                    {demos.map((d, i) => (
                      <button
                        className="scenario-row"
                        key={d.key}
                        onClick={() => {
                          chooseDemo(d);
                          setModal(true);
                        }}
                      >
                        <span className="scenario-num">
                          {String(i + 1).padStart(2, "0")}
                        </span>
                        <div>
                          <strong>{d.title}</strong>
                          <p>{d.description}</p>
                        </div>
                        <Plus size={16} />
                      </button>
                    ))}
                  </section>
                  <section className="panel workflow-intro">
                    <div className="panel-title">
                      <h2>하나의 조사가 완성되는 과정</h2>
                      <span className="tiny muted">실제 LangGraph 실행</span>
                    </div>
                    <div className="intro-flow">
                      {[
                        [Database, "거래 수집", "공개 원장의 관측 사실"],
                        [BookOpen, "공식 지침 검색", "근거와 조사 항목 연결"],
                        [
                          GitBranch,
                          "조건부 추가 조사",
                          "재검색 · 거래 추가 조회",
                        ],
                        [
                          ClipboardCheck,
                          "보고서 · 담당자 검토",
                          "중단 · 확인 · 재개",
                        ],
                      ].map(([Icon, title, desc], i) => {
                        const I = Icon as typeof Database;
                        return (
                          <div className="intro-step" key={i}>
                            <div>
                              <I size={22} />
                            </div>
                            <strong>{title as string}</strong>
                            <p>{desc as string}</p>
                          </div>
                        );
                      })}
                    </div>
                  </section>
                </div>
              ) : !selected ? (
                <div className="empty">
                  <LoaderCircle className="spin" size={28} />
                  <p>실제 조사 상태를 불러오는 중입니다.</p>
                </div>
              ) : (
                <>
                  <section className="case-banner">
                    <div className="case-banner-main">
                      <span className="case-tag">
                        CASE {selected.id.toUpperCase()}
                      </span>
                      <div className="row wrap">
                        <h2>{selected.request.title}</h2>
                        <span
                          className={`badge ${waiting ? "amber" : running ? "blue" : selected.status === "FAILED" ? "red" : "green"}`}
                        >
                          {running ? (
                            <LoaderCircle size={12} className="spin" />
                          ) : waiting ? (
                            <CirclePause size={12} />
                          ) : (
                            <CircleCheck size={12} />
                          )}{" "}
                          {STATUS[selected.status]}
                        </span>
                      </div>
                      <div className="case-address">
                        <span className="ethereum-glyph">Ξ</span>
                        <a
                          href={`https://etherscan.io/address/${selected.request.address}`}
                          target="_blank"
                          rel="noreferrer"
                          className="mono"
                        >
                          {selected.request.address}
                          <ExternalLink size={12} />
                        </a>
                        <span className="badge neutral">
                          {selected.request.mode === "snapshot"
                            ? "저장된 실제 응답"
                            : "실시간 API"}
                        </span>
                      </div>
                    </div>
                    <div className="case-banner-right">
                      <span>조사 범위 · 블록</span>
                      <strong className="mono">
                        {selected.request.start_block.toLocaleString()} —{" "}
                        {selected.request.end_block.toLocaleString()}
                      </strong>
                      <span>
                        {new Date(selected.created_at).toLocaleString("ko-KR")}
                      </span>
                    </div>
                  </section>
                  {selected.error && (
                    <div className="error-banner">
                      <AlertCircle size={17} />
                      {selected.error}
                    </div>
                  )}
                  <div className="stats-grid">
                    {[
                      [FileText, "조회 거래", stats?.transaction_count, "건"],
                      [Network, "관측 상대방", stats?.counterparty_count, "개"],
                      [BookOpen, "검색 근거", evidence.length, "구간"],
                      [
                        GitBranch,
                        "추가 조회",
                        selected.expansions?.length,
                        "회",
                      ],
                    ].map(([Icon, label, value, unit], i) => {
                      const I = Icon as typeof FileText;
                      return (
                        <div className="stat-card" key={i}>
                          <div className="row between">
                            <span>{label as string}</span>
                            <I size={17} />
                          </div>
                          <strong>
                            {value === undefined ? "—" : (value as number)}
                            <small>{unit as string}</small>
                          </strong>
                          <span className="stat-caption">
                            {i === 0
                              ? "실제 API 응답 기준"
                              : i === 1
                                ? "성공한 ETH 전송 기준"
                                : i === 2
                                  ? `${selected.searches || 0}회 검색 실행`
                                  : "문서 근거 · 담당자 요청 기반"}
                          </span>
                        </div>
                      );
                    })}
                  </div>
                  <div className="investigation-layout">
                    <section className="panel main-panel">
                      <div
                        className="tabs"
                        role="tablist"
                        aria-label="조사 보기"
                      >
                        <button
                          role="tab"
                          aria-selected={tab === "overview"}
                          className={tab === "overview" ? "active" : ""}
                          onClick={() => setTab("overview")}
                        >
                          <FileSearch size={16} />
                          조사 개요
                        </button>
                        <button
                          role="tab"
                          aria-selected={tab === "workflow"}
                          className={tab === "workflow" ? "active" : ""}
                          onClick={() => setTab("workflow")}
                        >
                          <Workflow size={16} />
                          실행 워크플로우
                          <span>
                            {
                              selected.events.filter(
                                (e) => e.kind === "routing",
                              ).length
                            }
                          </span>
                        </button>
                        <button
                          role="tab"
                          aria-selected={tab === "report"}
                          className={tab === "report" ? "active" : ""}
                          onClick={() => setTab("report")}
                        >
                          <FileText size={16} />
                          조사 보고서
                          {selected.report && <span className="tab-dot" />}
                        </button>
                      </div>
                      {tab === "overview" && (
                        <div className="overview-content">
                          <div className="section-heading">
                            <h3>조사 요청</h3>
                            <span className="badge neutral">
                              합성 업무 시나리오
                            </span>
                          </div>
                          <p className="request-reason">
                            {selected.request.reason}
                          </p>
                          <div className="section-heading">
                            <h3>근거 기반 조사 체크리스트</h3>
                            <span className="tiny muted">
                              확인된 사실과 미확인 항목 구분
                            </span>
                          </div>
                          <div className="checklist">
                            {selected.checklist?.length ? (
                              selected.checklist.map((c) => (
                                <div className="check-row" key={c.id}>
                                  <div className={`check-icon ${c.status}`}>
                                    {c.status === "confirmed" ? (
                                      <Check size={15} />
                                    ) : (
                                      <CirclePause size={15} />
                                    )}
                                  </div>
                                  <div>
                                    <strong>{c.question}</strong>
                                    <p>{c.basis}</p>
                                  </div>
                                  <span
                                    className={`badge ${c.status === "confirmed" ? "green" : c.status === "human_required" ? "amber" : "neutral"}`}
                                  >
                                    {c.status === "confirmed"
                                      ? "확인"
                                      : c.status === "human_required"
                                        ? "담당자 확인"
                                        : "미확인"}
                                  </span>
                                </div>
                              ))
                            ) : (
                              <p className="muted pad">
                                거래와 문서를 확인한 뒤 조사 항목이 구성됩니다.
                              </p>
                            )}
                          </div>
                          <div className="section-heading">
                            <h3>관측된 거래</h3>
                            <span className="tiny muted">
                              최근 표시 최대 8건
                            </span>
                          </div>
                          <div className="table-scroll">
                            <table>
                              <thead>
                                <tr>
                                  <th>거래 해시</th>
                                  <th>상대방</th>
                                  <th>ETH</th>
                                  <th>상태</th>
                                </tr>
                              </thead>
                              <tbody>
                                {selected.data?.transactions
                                  .slice(0, 8)
                                  .map((tx) => (
                                    <tr key={tx.hash}>
                                      <td>
                                        <a
                                          className="mono"
                                          href={`https://etherscan.io/tx/${tx.hash}`}
                                          target="_blank"
                                          rel="noreferrer"
                                        >
                                          {short(tx.hash)}
                                          <ExternalLink size={11} />
                                        </a>
                                      </td>
                                      <td className="mono">
                                        {short(
                                          tx.from === selected.request.address
                                            ? tx.to
                                            : tx.from,
                                        )}
                                      </td>
                                      <td className="mono">
                                        {(
                                          Number(tx.value_wei) / 1e18
                                        ).toLocaleString("en-US", {
                                          maximumFractionDigits: 7,
                                        })}
                                      </td>
                                      <td>
                                        <span
                                          className={`table-status ${tx.success ? "" : "failed"}`}
                                        >
                                          {tx.success ? "성공" : "실패"}
                                        </span>
                                      </td>
                                    </tr>
                                  ))}
                              </tbody>
                            </table>
                          </div>
                          {selected.data && (
                            <p className="data-footnote">
                              {selected.data.scope} · 수집{" "}
                              {selected.data.collected_at
                                ? new Date(
                                    selected.data.collected_at,
                                  ).toLocaleDateString("ko-KR")
                                : "실시간"}
                            </p>
                          )}
                          {!!selected.expansions?.length && (
                            <>
                              <div className="section-heading">
                                <h3>추가 조사 내역</h3>
                              </div>
                              {selected.expansions.map((x) => (
                                <div className="expansion" key={x.address}>
                                  <div className="row between">
                                    <strong className="mono">
                                      {short(x.address)}
                                    </strong>
                                    <span
                                      className={`badge ${x.status === "collected" ? "green" : "amber"}`}
                                    >
                                      {x.status === "collected"
                                        ? `${x.transactions.length}건 조회`
                                        : "자료 미확보"}
                                    </span>
                                  </div>
                                  <p>{x.reason}</p>
                                  <span className="trace-link">
                                    행동 근거: {x.evidence_ids.join(" · ")}
                                  </span>
                                  {x.error && <p>{x.error}</p>}
                                </div>
                              ))}
                            </>
                          )}
                        </div>
                      )}
                      {tab === "workflow" && (
                        <div className="workflow-content">
                          <div className="section-heading">
                            <h3>실제 실행 경로</h3>
                            <span className="badge blue">
                              {running
                                ? "RUNNING"
                                : waiting
                                  ? "INTERRUPTED"
                                  : "STOPPED"}
                            </span>
                          </div>
                          <div className="node-grid">
                            {nodes.map((n, i) => (
                              <div
                                className={`node-card ${completedNodes.has(n) ? "done" : ""} ${waiting && n === "human_review" ? "waiting" : ""} ${running && lastStarted?.node === n ? "executing" : ""}`}
                                key={n}
                              >
                                <span className="node-step">
                                  {String(i + 1).padStart(2, "0")}
                                </span>
                                <span>{LABELS[n]}</span>
                                {completedNodes.has(n) ? (
                                  <Check size={14} />
                                ) : waiting && n === "human_review" ? (
                                  <CirclePause size={14} />
                                ) : null}
                              </div>
                            ))}
                          </div>
                          <div className="branch-legend">
                            <GitBranch size={15} />
                            <span>근거 부족 → 재검색</span>
                            <span>거래 정보 부족 → 추가 조회</span>
                            <span>공개 데이터 한계 → 담당자 확인</span>
                          </div>
                          <EventList events={selected.events} />
                        </div>
                      )}
                      {tab === "report" && <ReportView item={selected} />}
                    </section>
                    <aside className="evidence-panel">
                      <section className="panel">
                        <div className="panel-title">
                          <h2>
                            <BookOpen size={17} />
                            검색 근거
                          </h2>
                          <span className="badge neutral">
                            {evidence.length}
                          </span>
                        </div>
                        <div className="evidence-intro">
                          핵심 내용을 한국어로 읽고,
                          <br />
                          이번 조사에 어떻게 쓰였는지 확인합니다.
                        </div>
                        {evidence.length ? (
                          evidence.map((e: Evidence, i) => (
                            <div className="evidence-card" key={e.id}>
                              <div className="evidence-heading">
                                <span className="evidence-number">
                                  {String(i + 1).padStart(2, "0")}
                                </span>
                                <div>
                                  <span className="org">
                                    {e.organization}{" "}
                                    <span>· PDF {e.page}페이지</span>
                                  </span>
                                  <strong>{e.title_ko || e.title}</strong>
                                </div>
                              </div>
                              <EvidenceReading
                                evidence={e}
                                events={selected.events}
                              />
                              <div className="evidence-footer">
                                <span>미국 기관 참고 자료</span>
                                <a
                                  href={`${e.source_url}#page=${e.page}`}
                                  target="_blank"
                                  rel="noreferrer"
                                >
                                  공식 원문
                                  <ExternalLink size={11} />
                                </a>
                              </div>
                              {selected.events.some(
                                (ev) =>
                                  ev.kind === "routing" &&
                                  ev.evidence_ids?.includes(e.id),
                              ) && (
                                <div className="used-evidence">
                                  <GitBranch size={12} />
                                  후속 행동 판단에 연결됨
                                </div>
                              )}
                            </div>
                          ))
                        ) : (
                          <div className="evidence-empty">
                            <BookOpen size={25} />
                            <p>
                              공식 지침 검색 후<br />
                              실제 검색 구간이 표시됩니다.
                            </p>
                          </div>
                        )}
                        <div className="evidence-source">
                          <ShieldCheck size={14} />
                          <span>실제 인덱싱된 문서 구간만 표시합니다.</span>
                        </div>
                      </section>
                      <section className="panel activity-summary">
                        <div className="panel-title">
                          <h2>
                            <Clock3 size={16} />
                            최근 실행
                          </h2>
                          <button
                            className="text-button"
                            onClick={() => setTab("workflow")}
                          >
                            전체 보기
                          </button>
                        </div>
                        <EventList events={selected.events.slice(-4)} />
                      </section>
                    </aside>
                  </div>
                  <section className={`review-panel ${waiting ? "ready" : ""}`}>
                    <div className="review-panel-heading">
                      <div className="review-panel-icon">
                        <ClipboardCheck size={23} />
                      </div>
                      <div>
                        <div className="row">
                          <h2>담당자 검토</h2>
                          <span
                            className={`badge ${waiting ? "amber" : "neutral"}`}
                          >
                            {waiting
                              ? "Human-in-the-Loop"
                              : selected.report?.stage === "FINAL"
                                ? "검토 완료"
                                : "검토 단계 대기"}
                          </span>
                        </div>
                        <p>
                          {waiting
                            ? "보고서 초안을 확인하고, 추가 조사 요청 또는 최종 검토 결과를 입력하세요."
                            : "검토 단계에서 LangGraph가 중단되고, 담당자의 결정으로 재개됩니다."}
                        </p>
                      </div>
                      {selected.report && (
                        <button
                          className="button ghost small"
                          onClick={() => setTab("report")}
                        >
                          <FileText size={15} />
                          보고서 확인
                        </button>
                      )}
                    </div>
                    {waiting && (
                      <div className="review-form">
                        <div className="review-fields">
                          <label>
                            담당자
                            <input
                              value={reviewer}
                              onChange={(e) => setReviewer(e.target.value)}
                              maxLength={100}
                            />
                          </label>
                          <label>
                            제공 정보의 증빙 상태
                            <select
                              value={evidenceStatus}
                              onChange={(e) =>
                                setEvidenceStatus(e.target.value)
                              }
                            >
                              <option value="unverified">
                                설명만 제공 · 증빙 미검증
                              </option>
                              <option value="document_checked">
                                담당자가 증빙을 확인함
                              </option>
                            </select>
                          </label>
                        </div>
                        <label>
                          검토 의견 / 추가 조사 요청
                          <textarea
                            value={reviewComment}
                            onChange={(e) => setReviewComment(e.target.value)}
                            maxLength={2000}
                            placeholder="예: 거래 목적에 대한 설명은 아직 확인되지 않았습니다. 관련 상대방 거래를 추가로 확인해 주세요."
                            rows={3}
                          />
                        </label>
                        <div className="review-actions">
                          <span>
                            <LockKeyhole size={13} />
                            담당자 설명과 온체인 사실은 구분해 기록합니다.
                          </span>
                          <div className="row wrap">
                            <button
                              className="button ghost"
                              disabled={
                                busy ||
                                reviewComment.trim().length < 3 ||
                                !reviewer.trim()
                              }
                              onClick={() => review("defer")}
                            >
                              판단 보류
                            </button>
                            <button
                              className="button outline"
                              disabled={
                                busy ||
                                reviewComment.trim().length < 3 ||
                                !reviewer.trim()
                              }
                              onClick={() => review("investigate")}
                            >
                              <RotateCcw size={15} />
                              추가 조사
                            </button>
                            <button
                              className="button primary"
                              disabled={
                                busy ||
                                reviewComment.trim().length < 3 ||
                                !reviewer.trim()
                              }
                              onClick={() => review("approve")}
                            >
                              <Check size={16} />
                              검토 완료
                            </button>
                          </div>
                        </div>
                      </div>
                    )}
                  </section>
                </>
              )}
            </>
          )}

          {page === "history" && (
            <section className="panel history-panel">
              <div className="panel-title">
                <h2>
                  전체 조사 <span className="muted">{history.length}</span>
                </h2>
                <label className="search-field">
                  <Search size={15} />
                  <input
                    aria-label="조사 검색"
                    value={filter}
                    onChange={(e) => setFilter(e.target.value)}
                    placeholder="조사명 또는 주소 검색"
                  />
                </label>
              </div>
              {history.length ? (
                <div className="table-scroll">
                  <table>
                    <thead>
                      <tr>
                        <th>조사명 / ID</th>
                        <th>대상 주소</th>
                        <th>상태</th>
                        <th>접수 시각</th>
                        <th />
                      </tr>
                    </thead>
                    <tbody>
                      {history
                        .filter((c) =>
                          `${c.title} ${c.address}`
                            .toLowerCase()
                            .includes(filter.toLowerCase()),
                        )
                        .map((c) => (
                          <tr key={c.id}>
                            <td>
                              <strong>{c.title}</strong>
                              <small className="mono muted">
                                {c.id.toUpperCase()}
                              </small>
                            </td>
                            <td className="mono">{short(c.address)}</td>
                            <td>
                              <span
                                className={`badge ${c.status === "AWAITING_REVIEW" ? "amber" : c.status === "FAILED" ? "red" : "neutral"}`}
                              >
                                {STATUS[c.status]}
                              </span>
                            </td>
                            <td>
                              {new Date(c.created_at).toLocaleString("ko-KR")}
                            </td>
                            <td>
                              <button
                                className="text-button"
                                onClick={() => {
                                  setActiveId(c.id);
                                  setPage("workspace");
                                  setTab("overview");
                                }}
                              >
                                열기
                              </button>
                            </td>
                          </tr>
                        ))}
                    </tbody>
                  </table>
                </div>
              ) : (
                <div className="empty">
                  <FileSearch size={30} />
                  <p>아직 접수된 조사가 없습니다.</p>
                </div>
              )}
            </section>
          )}
          {page === "knowledge" && (
            <div className="knowledge-grid">
              {health?.documents.map((d) => (
                <section className="panel knowledge-card" key={d.id}>
                  <div className="row between">
                    <div className="doc-icon">
                      <BookOpen size={24} />
                    </div>
                    <span
                      className={`badge ${d.status === "ok" ? "green" : "amber"}`}
                    >
                      {d.status === "ok" ? "인덱싱 완료" : "수집 실패"}
                    </span>
                  </div>
                  <span className="eyebrow">{d.organization || d.id}</span>
                  <h2>{DOCUMENT_TITLES[d.id] || d.title || d.id}</h2>
                  <p>
                    {d.status === "ok"
                      ? `원본 PDF ${d.pages}페이지 · 페이지별 텍스트 추출 · 중첩 청킹`
                      : d.error}
                  </p>
                  <a
                    className="button ghost small"
                    href={d.source_url}
                    target="_blank"
                    rel="noreferrer"
                  >
                    <ExternalLink size={14} />
                    공식 원문
                  </a>
                </section>
              ))}
              <div className="notice knowledge-note">
                <Database size={18} />
                <div>
                  <strong>검색 방식: {health?.retrieval_mode}</strong>
                  <p>
                    OpenAI 키가 없으면 명시적으로 표시한 로컬 어휘 검색을
                    사용합니다. 키를 설정하고 백엔드를 재시작하면 의미 임베딩과
                    LLM 판단을 사용합니다.
                  </p>
                </div>
              </div>
            </div>
          )}
          {page === "workflow" && (
            <section className="panel architecture-panel">
              <div className="panel-title">
                <h2>Compiled StateGraph</h2>
                <span className="badge green">실제 그래프에서 생성</span>
              </div>
              <div className="architecture-explainer">
                <h3>검색한 근거가 다음 행동을 바꿉니다.</h3>
                <p>
                  공식 문서 검색 → 근거 평가 → 재검색 / 추가 거래 조회 / 보고서
                  작성으로 분기합니다.
                  <br />
                  보고서 초안 이후 interrupt()로 중단하고, Command(resume=…)으로
                  담당자 결정을 반영합니다.
                </p>
              </div>
              <pre>{mermaid || "그래프 구조를 불러오는 중입니다."}</pre>
            </section>
          )}
          <footer className="page-footer">
            <span>ChainGuard AI · Academic demonstration</span>
            <span>Evidence-based investigation. Human-led decisions.</span>
          </footer>
        </main>
      </div>
      {modal && (
        <div
          className="modal-backdrop"
          onClick={(e) => {
            if (e.target === e.currentTarget && !busy) setModal(false);
          }}
        >
          <section
            role="dialog"
            aria-modal="true"
            aria-labelledby="new-title"
            className="modal"
          >
            <div className="modal-header">
              <div>
                <span className="eyebrow">NEW INVESTIGATION</span>
                <h2 id="new-title">새 조사 접수</h2>
                <p>시연 사례를 선택하거나 조사 요청을 직접 입력하세요.</p>
              </div>
              <button
                className="icon-button"
                aria-label="접수 창 닫기"
                disabled={busy}
                onClick={() => setModal(false)}
              >
                <X size={21} />
              </button>
            </div>
            <form onSubmit={create}>
              <div className="scenario-options">
                {demos.map((d) => (
                  <button
                    type="button"
                    className={activeDemo === d.key ? "selected" : ""}
                    key={d.key}
                    onClick={() => chooseDemo(d)}
                  >
                    <span>{d.key}</span>
                    {d.title}
                    {activeDemo === d.key && <Check size={13} />}
                  </button>
                ))}
              </div>
              {activeDemo && (
                <p className="scenario-description">
                  {demos.find((d) => d.key === activeDemo)?.description}
                </p>
              )}
              <label>
                조사명
                <input
                  required
                  minLength={2}
                  maxLength={160}
                  value={form.title}
                  onChange={(e) => setForm({ ...form, title: e.target.value })}
                />
              </label>
              <label>
                Ethereum 주소
                <input
                  required
                  className="mono"
                  pattern="0x[0-9a-fA-F]{40}"
                  value={form.address}
                  onChange={(e) => {
                    setForm({ ...form, address: e.target.value });
                    setActiveDemo("");
                  }}
                  placeholder="0x…"
                />
              </label>
              <div className="form-columns">
                <label>
                  시작 블록
                  <input
                    type="number"
                    min={0}
                    required
                    value={form.start_block}
                    onChange={(e) =>
                      setForm({ ...form, start_block: Number(e.target.value) })
                    }
                  />
                </label>
                <label>
                  종료 블록
                  <input
                    type="number"
                    min={form.start_block}
                    required
                    value={form.end_block}
                    onChange={(e) =>
                      setForm({ ...form, end_block: Number(e.target.value) })
                    }
                  />
                </label>
              </div>
              <label>
                조사 사유 및 요청
                <textarea
                  required
                  minLength={3}
                  maxLength={2000}
                  rows={3}
                  value={form.reason}
                  onChange={(e) => setForm({ ...form, reason: e.target.value })}
                />
              </label>
              <label>
                데이터 조회 방식
                <select
                  value={form.mode}
                  onChange={(e) => setForm({ ...form, mode: e.target.value })}
                >
                  <option value="snapshot">
                    저장된 실제 API 응답 · 재현 가능한 시연
                  </option>
                  <option value="live" disabled={!health?.live_available}>
                    Etherscan 실시간 조회
                    {!health?.live_available ? " · API 키 필요" : ""}
                  </option>
                </select>
              </label>
              <div className="notice compact">
                <ShieldCheck size={16} />
                <span>
                  실제 공개 거래를 사용합니다. 조사 요청은 시연용이며 주소의
                  불법성을 전제하지 않습니다.
                </span>
              </div>
              {error && (
                <p className="form-error" role="alert">
                  {error}
                </p>
              )}
              <div className="modal-actions">
                <button
                  type="button"
                  className="button ghost"
                  disabled={busy}
                  onClick={() => setModal(false)}
                >
                  취소
                </button>
                <button
                  className="button primary"
                  disabled={busy || !form.address}
                >
                  {busy ? (
                    <LoaderCircle size={16} className="spin" />
                  ) : (
                    <Play size={15} />
                  )}
                  조사 시작
                </button>
              </div>
            </form>
          </section>
        </div>
      )}
    </div>
  );
}
