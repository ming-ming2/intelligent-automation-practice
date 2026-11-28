const searchTitles = {
  INITIAL: "최초 검색", EVENT_AMBIGUITY: "거래 기록 대조", IDENTITY_CONFLICT: "작품 식별 확인",
};
const reviewTitles = {focus: "조사 대상 선택", reject: "후보 연결 기각", approve: "검토 완료", hold: "판단 보류"};
const candidateLabels = {LINKED: "조사 대상으로 선택", PENDING: "검토 필요", SEPARATE: "다른 작가"};
export const planLabels = {SELECTED: "조회 선택", STOPPED: "추가 조회 없음", FALLBACK: "모델 오류 · 기본 규칙 사용"};

function title(entry) {
  if (entry.kind === "planning") return "모델의 후속 조사 계획";
  if (entry.kind === "search") return searchTitles[entry.issue] || "후속 조회";
  if (entry.kind === "assessment") return "후보·사건 판정";
  if (entry.kind === "review") return reviewTitles[entry.action] || "검토자 결정";
  return "출처·주장 검증";
}

function summary(frame) {
  const entry = frame.entry;
  if (entry.kind === "planning") return planLabels[entry.outcome] || "";
  if (entry.kind === "search") {
    if (entry.outcome === "FAILED") return "자료 읽기 실패";
    if (!entry.returned?.length) return "일치하는 기록 없음";
    return `반환 ${entry.returned.length}건 · 새 기록 ${entry.new?.length || 0}건`;
  }
  if (entry.kind === "assessment") return `재검증 ${entry.recalculated?.length || 0}건 · 재사용 ${entry.reused?.length || 0}건`;
  if (entry.kind === "review") return `결과 버전 ${frame.version}`;
  return entry.outcome === "NO_PERIOD_EVIDENCE" ? "기간 근거 부족" : entry.issue ? "검증 실패" : `결과 버전 ${frame.version}`;
}

export function searchTerm(query) {
  if (!query) return "";
  if (query.record) return `선택한 장부 행 ${query.record.split(":")[0]}`;
  if (query.stock) return `재고 번호 ${query.stock}`;
  if (query.book) return `${query.book}권 ${query.page}쪽${query.row ? " " + query.row + "행" : ""}`;
  return [query.title, query.artist].filter(Boolean).join(" · ");
}

function linkStage(frame, index, active, peak, safe) {
  const entry = frame.entry;
  const elapsed = entry.elapsed_ms;
  return `<li><button type="button" class="replay-step" data-action="replay-step" data-key="${index}"
    ${index === active ? 'aria-current="step"' : ""}>
    <span class="replay-step-index" aria-hidden="true">${index + 1}</span>
    <span class="replay-step-title">${safe(title(entry))}
      ${Number.isFinite(elapsed) ? `<small class="trace-meter"><i aria-hidden="true" style="--width:${peak ? Math.round(100 * elapsed / peak) : 0}%"></i><span>${safe(elapsed)} ms</span></small>` : ""}
    </span>
    ${entry.kind === "search" && entry.issue !== "INITIAL" && entry.new?.length
      ? `<span class="replay-step-count" aria-label="새 기록 ${entry.new.length}건">+${entry.new.length}</span>` : ""}
  </button></li>`;
}

function evidenceLine(keys, records, recordButton, safe) {
  return keys.filter((key) => records[key]).map((key) => {
    const row = records[key];
    return `<li>${recordButton(key)}<span>${safe(row.transaction || "거래 상태 미상")}</span></li>`;
  }).join("");
}

function assessmentBody(frame, preceding, format) {
  const {safe, records, recordButton, labels} = format;
  const {added, updated, removed} = frame.changes;
  const rows = [
    ...added.map((key) => [key, "추가", frame.events[key]]),
    ...updated.map((key) => [key, "갱신", frame.events[key]]),
    ...removed.map((key) => [key, "제외", preceding?.events[key]]),
  ];
  const priorGroups = new Map((preceding?.groups || []).map((group) => [group.id, group]));
  const candidateChanges = frame.groups.filter((group) => {
    const prior = priorGroups.get(group.id);
    return prior && (prior.status !== group.status || prior.members.length !== group.members.length);
  });
  return `<p class="replay-note">결과 버전 ${frame.version} · ${safe(summary(frame))}</p>
    ${candidateChanges.length ? `<ul class="replay-event-list candidate-changes">${candidateChanges.map((group) => {
      const prior = priorGroups.get(group.id);
      const change = prior.members.length !== group.members.length
        ? `연결 근거 ${prior.members.length}건 → ${group.members.length}건`
        : candidateLabels[group.status];
      return `<li><span class="change-label">작품 후보</span><span>${safe(change)}</span>${recordButton(group.id)}</li>`;
    }).join("")}</ul>` : ""}
    ${rows.length ? `<ul class="replay-event-list">${rows.map(([key, label, claim]) =>
      `<li data-change="${label}"><span class="change-label">${label}</span>
        <span>${safe(labels[claim?.kind] || "기록")}${claim?.date ? " · " + safe(claim.date) : ""}</span>${recordButton(key)}</li>`).join("")}</ul>` : ""}
    ${preceding?.entry.new?.length ? relation(frame, preceding.entry, format) : ""}
    ${frame.entry.reused?.length ? `<details class="replay-more"><summary>그대로 사용한 사건 ${frame.entry.reused.length}건</summary>
      <ul class="replay-records">${evidenceLine(frame.entry.reused, records, recordButton, safe)}</ul></details>` : ""}`;
}

function relation(frame, search, {safe, records, recordButton, labels}) {
  const keys = search.new || [];
  const evidenceKeys = search.hypothesis ? [search.hypothesis, ...keys] : keys;
  const related = Array.from(new Set(evidenceKeys)).filter((key) => records[key]);
  if (!related.length || search.issue === "INITIAL") return "";
  const displayed = related.slice(0, 3);
  const eventKeys = displayed.filter((key) => frame.events[key]);
  const pending = keys.some((key) => !frame.events[key]);
  const groups = displayed
    .map((key) => frame.groups.find((group) => group.members.includes(key)))
    .filter(Boolean);
  const status = groups.length && groups.every((group) => group.id === groups[0].id)
    ? candidateLabels[groups[0].status] : null;
  return `<section class="replay-relation" aria-label="근거 관계">
    <h3>근거 관계</h3>
    <div class="relation-grid">
      <div><span class="relation-label">조회 조건</span><strong>${safe(searchTerm(search.query))}</strong></div>
      <div><span class="relation-label">장부 행</span><ul class="replay-records">${evidenceLine(displayed, records, recordButton, safe)}</ul>
        ${related.length > displayed.length ? `<span class="relation-hint">외 ${related.length - displayed.length}건</span>` : ""}</div>
      <div><span class="relation-label">사건과 판단</span>
        ${eventKeys.length ? `<ul class="replay-records">${eventKeys.map((key) =>
          `<li>${recordButton(key, labels[frame.events[key].kind] || "기록")}</li>`).join("")}</ul>` : ""}
        ${status ? `<span class="relation-hint">${safe(status)}</span>` : ""}
        ${pending || !eventKeys.length ? '<span class="relation-hint">다음 판정 단계에서 확인</span>' : ""}
      </div>
    </div>
  </section>`;
}

function stepBody(frames, index, format) {
  const frame = frames[index];
  const entry = frame.entry;
  const {safe, records, recordButton} = format;
  if (entry.kind === "assessment") return assessmentBody(frame, frames[index - 1], format);
  if (entry.kind === "planning") {
    return `<p class="replay-note">${safe(summary(frame))} · ${safe(entry.model)}</p>
      ${entry.query ? `<p class="replay-query">${safe(searchTerm(entry.query))}</p>` : ""}
      ${entry.reason ? `<p class="replay-reason">${safe(entry.reason)}</p>` : ""}
      ${entry.record ? `<p class="replay-note">장부 근거 · ${recordButton(entry.record)} · ${safe(entry.field)}</p>` : ""}`;
  }
  if (entry.kind !== "search") {
    const issue = entry.issue === "MISSING_SOURCE" ? "출처를 찾지 못했습니다."
      : entry.issue === "UNSUPPORTED_CLAIM" ? "원본 필드가 사건 주장을 뒷받침하지 않습니다." : "";
    return `<p class="replay-note">${safe(entry.reason || issue || summary(frame))}</p>
      ${entry.target || entry.record ? recordButton(entry.target || entry.record) : ""}`;
  }
  const returned = entry.returned || [];
  const additions = entry.new || [];
  return `<p class="replay-query">${safe(searchTerm(entry.query))}</p>
    <p class="replay-note">${safe(summary(frame))}</p>
    ${entry.decision_reason ? `<p class="replay-reason">${safe(entry.decision_reason)}</p>` : ""}
    ${relation(frame, entry, format)}
    ${returned.length ? `<details class="replay-more"><summary>반환된 기록 ${returned.length}건</summary>
      <ul class="replay-records">${evidenceLine(returned, records, recordButton, safe)}</ul></details>` : ""}
    ${additions.length && entry.issue === "INITIAL" ? `<ul class="replay-records replay-initial">${evidenceLine(additions.slice(0, 3), records, recordButton, safe)}</ul>` : ""}`;
}

function nodeName(entry) {
  if (entry.kind === "search") return entry.issue === "INITIAL" ? "first_search" : "followup";
  return {assessment: "assess", planning: "plan", verification: "verify", review: "review"}[entry.kind] || entry.kind;
}

function stateComparison(before, after, {safe, recordButton, labels}) {
  const oldKeys = new Set(before.record_keys);
  const newKeys = after.record_keys.filter((key) => !oldKeys.has(key));
  const rows = [];
  const claimText = (claim) => [labels[claim.kind] || claim.kind, claim.date].filter(Boolean).join(" · ");
  for (const key of new Set([...Object.keys(before.events), ...Object.keys(after.events)])) {
    const old = before.events[key];
    const next = after.events[key];
    if (!old || !next || ["kind", "date", "group", "transaction"].some((field) => old[field] !== next[field])) {
      rows.push([key, !old ? "사건 추가" : !next ? "사건 제외" : "사건 변경",
        [old && claimText(old), next && claimText(next)].filter(Boolean).join(" → ")]);
    }
  }
  const prior = new Map(before.groups.map((group) => [group.id, group]));
  const nextGroups = new Map(after.groups.map((group) => [group.id, group]));
  for (const key of new Set([...prior.keys(), ...nextGroups.keys()])) {
    const old = prior.get(key), next = nextGroups.get(key);
    const groupText = (group) => `${candidateLabels[group.status] || group.status} · 근거 ${group.members.length}건`;
    if (!old || !next || old.status !== next.status || old.members.length !== next.members.length ||
        old.members.some((member) => !next.members.includes(member))) {
      rows.push([key, !old ? "후보 추가" : !next ? "후보 제외" : "후보 변경",
        [old && groupText(old), next && groupText(next)].filter(Boolean).join(" → ")]);
    }
  }
  return `<p class="trace-compare-summary">새 장부 행 <b>${newKeys.length}</b>건 · 사건 및 후보 변경 <b>${rows.length}</b>건</p>
    ${newKeys.length ? `<div class="trace-new-records">${newKeys.map((key) => recordButton(key)).join("")}</div>` : ""}
    ${rows.length ? `<ul class="trace-diff-list">${rows.map(([key, label, value]) =>
      `<li><strong>${label}</strong><span>${safe(value)}</span>${recordButton(key)}</li>`).join("")}</ul>` : ""}`;
}

let comparisonContext;

document.addEventListener("change", (event) => {
  if (!event.target.matches?.("[data-compare-step]") || !comparisonContext) return;
  const {frames, active, format} = comparisonContext;
  const from = Number(event.target.value);
  if (!Number.isInteger(from) || from < 0 || from >= active) return;
  event.target.closest(".trace-comparison").querySelector("[data-state-diff]").innerHTML =
    stateComparison(frames[from], frames[active], format);
});

function comparisonPanel(frames, active, format) {
  if (!active) return "";
  return `<details class="trace-comparison"><summary>이전 단계와 상태 비교</summary>
    <label>비교 기준 <select data-compare-step>${frames.slice(0, active).map((frame, index) =>
      `<option value="${index}" ${index === active - 1 ? "selected" : ""}>${index + 1}. ${format.safe(title(frame.entry))}</option>`).join("")}</select></label>
    <div data-state-diff aria-live="polite">${stateComparison(frames[active - 1], frames[active], format)}</div>
  </details>`;
}

function nextDecision(frames, active) {
  const next = frames.findIndex(({entry}, index) => index > active && (
    entry.kind === "review" || entry.kind === "verification" && entry.issue ||
    entry.kind === "search" && (entry.issue !== "INITIAL" || entry.outcome === "FAILED")
  ));
  return next < 0 ? "" : `<button type="button" class="action-button quiet trace-next-decision" data-action="replay-step" data-key="${next}">다음 분기·검토</button>`;
}

export function replayMarkup(frames, active, playing, format) {
  comparisonContext = frames?.length ? {frames, active, format} : null;
  if (!frames) return '<p class="empty" role="status">조사 기록을 불러오는 중입니다.</p>';
  if (!frames.length) return '<p class="empty">아직 재생할 조사 기록이 없습니다.</p>';
  const {safe} = format;
  const entry = frames[active].entry;
  const elapsed = Number.isFinite(entry.elapsed_ms) ? `${entry.elapsed_ms.toLocaleString("ko-KR")}ms` : "";
  const peak = frames.reduce((max, frame) => Math.max(max, frame.entry.elapsed_ms || 0), 0);
  return `<div class="replay">
    <div class="replay-header">
      <div><h2>조사 단계</h2><p class="replay-position" aria-live="polite">단계 ${active + 1} / ${frames.length} · 결과 버전 ${safe(frames[active].version)}</p></div>
      <div class="replay-controls">
        ${nextDecision(frames, active)}
        <div class="replay-transport" role="group" aria-label="조사 단계 재생">
          <button type="button" class="action-button" data-action="replay-prev" ${active === 0 ? "disabled" : ""}>이전</button>
          <button type="button" class="action-button replay-play" data-action="replay-play">${playing ? "일시정지" : "재생"}</button>
          <button type="button" class="action-button" data-action="replay-next" ${active === frames.length - 1 ? "disabled" : ""}>다음</button>
        </div>
      </div>
    </div>
    <div class="replay-layout">
      <nav aria-label="조사 단계"><ol>${frames.map((frame, index) => linkStage(frame, index, active, peak, safe)).join("")}</ol></nav>
      <section class="replay-stage" aria-label="선택한 단계">
        <div class="trace-node"><span aria-hidden="true"></span>LangGraph <code>${safe(nodeName(entry))}</code></div>
        <div class="replay-stage-heading"><h3>${safe(title(entry))}</h3>${elapsed ? `<span class="replay-duration">실행 ${safe(elapsed)}</span>` : ""}</div>
        ${stepBody(frames, active, format)}
        ${comparisonPanel(frames, active, format)}
      </section>
    </div>
  </div>`;
}
