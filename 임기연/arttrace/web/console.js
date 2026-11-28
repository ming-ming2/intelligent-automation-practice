import {planLabels, replayMarkup, searchTerm} from "./replay.js";
import { mountAtlas, placesFor } from "./atlas.js";
import { illustratedWork, lookupWork, works } from "./catalog.js";
import {cancelCatalog, getCatalogEntry, renderCatalog} from "./collection.js";
import { createGallery } from "./gallery.js";
import { initializeDesk, updateDesk } from "./desk.js";

const $ = (selector) => document.querySelector(selector);
const safe = (value) => String(value ?? "").replace(/[&<>"']/g, (char) => ({
  "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
})[char]);

const labels = {
  RUNNING: "조사 중", NEEDS_INFO: "추가 정보 필요", REVIEW_PENDING: "검토 대기",
  REVIEWED: "검토 완료", HOLD: "보류", ERROR: "실행 오류",
  LINKED: "조사 대상으로 선택", PENDING: "검토 필요", SEPARATE: "다른 작가",
  SOLD_RECORDED: "판매 기록", UNSOLD_RECORDED: "미판매 기록",
  RETURN_RECORDED: "반환 기록", UNKNOWN: "추가 확인 필요",
  RETURN_NOTE: "반환 주석",
};
const issueLabels = {INITIAL: "최초 검색", EVENT_AMBIGUITY: "거래 기록 대조", IDENTITY_CONFLICT: "작품 식별 확인"};
const tabs = {compare: "기록 대조", atlas: "근거 지도", timeline: "사건 타임라인", replay: "조사 리플레이", history: "실행 이력"};
const reviewLabels = {focus: "조사 대상 선택", reject: "후보 연결 기각", approve: "검토 완료", hold: "판단 보류"};
const workspace = $("#workspace");
const galleryView = $("#gallery-view");
const gallery = createGallery(galleryView, (work) => {
  const url = new URL(location.href);
  url.searchParams.set("work", work);
  window.history.replaceState({}, "", url);
});
let summaries = [];
let view = "investigations";
let current = null;
let currentArtwork = null;
let activeTab = "compare";
let selectedRecords = [];
let rawRecord = null;
let revisionAction = null;
let recordRequest = 0;
let navigation = 0;
let openingButton = null;
let intakeChoice = null;
let statusFilter = "";
let replayFrames = null;
let replayCheckpoint = null;
let replayIndex = 0;
let replayTimer = null;
let replayTransition = null;

async function api(path, body) {
  const response = await fetch(path, body ? {
    method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body),
  } : {});
  if (!response.ok) {
    const problem = await response.json().catch(() => ({}));
    throw new Error(typeof problem.detail === "string" ? problem.detail : "요청을 처리하지 못했습니다.");
  }
  return response.json();
}

function message(text = "", selector = "#notice", kind = "error") {
  const target = $(selector);
  target.textContent = text;
  target.hidden = !text;
  if (selector === "#notice") target.dataset.kind = kind;
}

function pill(status) {
  const type = ["REVIEWED", "LINKED", "SOLD_RECORDED"].includes(status) ? "good"
    : ["ERROR", "SEPARATE"].includes(status) ? "danger"
    : ["HOLD", "NEEDS_INFO", "REVIEW_PENDING", "PENDING"].includes(status) ? "warn" : "";
  return `<span class="pill ${type}">${safe(labels[status] || status)}</span>`;
}

function stamp(value) {
  return value ? new Intl.DateTimeFormat("ko", {
    dateStyle: "medium", timeStyle: "short",
  }).format(new Date(value)) : "—";
}

function caseUrl(id, tab = "compare", step = 0, record = "") {
  const params = new URLSearchParams({case: id});
  if (tab !== "compare") params.set("tab", tab);
  if (tab === "replay") {
    if (step) params.set("step", step + 1);
    if (record) params.set("record", record);
  }
  return "/?" + params;
}

function renderList() {
  updateDesk(summaries, statusFilter, {safe, caseUrl, caseTitle, stamp, pill});
}

function caseTitle(intake) {
  return lookupWork(intake.catalog_id)?.title || intake.title || intake.stock || "작품 정보 확인 중";
}

function renderLocation() {
  document.body.classList.toggle("gallery-mode", view === "gallery");
  $("#motion-toggle").hidden = view !== "gallery";
  for (const link of document.querySelectorAll("[data-view-link]")) {
    if (link.dataset.viewLink === (view === "gallery" ? "catalog" : view)) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  }
}

function renderSources() {
  $("#source-artworks").innerHTML = works.map((work) => `<article class="source-art panel">
    <img src="${safe(work.image)}" alt="" loading="lazy">
    <div><h2 lang="en">${safe(work.title)}</h2><p>${safe(work.institution)} · ${safe(work.accession)}</p>
      <p>${safe(work.note)}</p><ul>${work.ledger.map((entry) => `<li>${safe(entry)}</li>`).join("")}</ul>
      <a href="${safe(work.source)}" target="_blank" rel="noopener noreferrer">소장기관 기록 및 이미지 출처</a></div>
  </article>`).join("");
}

function recordButton(key, label) {
  return `<button data-action="record" data-key="${safe(key)}" class="record-link ${label ? "record-title" : "record-id"}">${safe(label || current.records[key]?.record_id || key)}</button>`;
}

function comparison() {
  const recordRows = current.groups?.flatMap((group) => group.members.map((key) => {
    const record = current.records[key];
    return `<tr role="row" class="candidate-row${selectedRecords.includes(key) ? " selected" : ""}">
      <td role="cell">${recordButton(key, record.title)}<br><span class="record-id record-meta">${safe(record.record_id)}</span></td>
      <td role="cell"><span class="candidate-mobile-label" aria-hidden="true">장부 작가</span>${safe(record.artist || record.authority || "—")}</td>
      <td role="cell"><span class="candidate-mobile-label" aria-hidden="true">재고 번호</span>${safe(record.stock || "—")}</td><td role="cell">${pill(group.status)}</td>
      <td role="cell"><button data-action="compare" data-key="${safe(key)}" class="compare-toggle" aria-pressed="${selectedRecords.includes(key)}" aria-label="${safe(record.record_id)} 대조">대조</button></td>
    </tr>`;
  })).join("");
  const fields = [["title", "제목"], ["artist", "작가"], ["material", "재료"], ["dimensions", "치수"], ["stock", "재고 번호"]];
  const contrasted = selectedRecords.length === 2 ? `<div class="scroll compare-table"><table><caption>선택한 기록 대조</caption><thead><tr>
    <th scope="col">대조 항목</th>${selectedRecords.map((key) => `<th scope="col">${recordButton(key)}</th>`).join("")}
    </tr></thead><tbody>${fields.map(([field, label]) => {
      const values = selectedRecords.map((key) => current.records[key][field] || "");
      const difference = values.every(Boolean) && values[0] !== values[1];
      return `<tr class="${difference ? "selected" : ""}"><th scope="row">${label}${difference ? " · 차이" : ""}</th>${values.map((value) => `<td>${safe(value || "원본에 값 없음")}</td>`).join("")}</tr>`;
    }).join("")}</tbody></table></div>` : "";
  return contrasted + `<div class="panel-helper">작품 기록을 열거나, 대조할 기록 두 건을 선택하세요.</div><div class="scroll"><table class="candidate-table" role="table" aria-label="후보 기록"><thead role="rowgroup"><tr role="row"><th scope="col">작품 기록</th><th scope="col">장부 작가 표기</th><th scope="col">재고 번호</th><th scope="col">연결 상태</th><th scope="col">대조</th></tr></thead>
    <tbody role="rowgroup">${recordRows || '<tr><td class="empty" colspan="5">표시할 후보가 없습니다.</td></tr>'}</tbody></table></div>`;
}

function timeline() {
  const visible = Object.values(current.events || {}).filter((claim) =>
    current.selected ? claim.group === current.selected : current.groups.some((group) => group.id === claim.group && group.status !== "SEPARATE")
  ).flatMap((claim) => claim.return_evidence
    ? [claim, {id: claim.id, kind: "RETURN_NOTE", date: claim.return_evidence.date}]
    : [claim]);
  visible.sort((a, b) => (a.date || "9999").localeCompare(b.date || "9999") || a.id.localeCompare(b.id));
  const label = current.selected ? "" : '<p class="empty">후보별 기록입니다. 조사 대상을 선택하면 연결된 사건을 모아 볼 수 있습니다.</p>';
  return label + `<div class="scroll"><table><thead><tr><th scope="col">장부 날짜</th><th scope="col">사건</th><th scope="col">근거</th></tr></thead><tbody>
    ${visible.map((claim) => `<tr><td>${safe(claim.date || "날짜 미상")}</td><td>${pill(claim.kind)}</td><td>${recordButton(claim.id)}</td></tr>`).join("") || '<tr><td colspan="3" class="empty">표시할 사건이 없습니다.</td></tr>'}
    </tbody></table></div>`;
}

function history() {
  return `<div class="trace-list">${(current.trace || []).map((entry) => {
    const clock = entry.at ? `<time datetime="${safe(entry.at)}">${safe(new Intl.DateTimeFormat("ko", {hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: false}).format(new Date(entry.at)))}</time>` : "";
    if (entry.kind === "search") {
      const returned = entry.returned || [];
      const extra = entry.new || [];
      const query = searchTerm(entry.query);
      return `<details ${extra.length && entry.issue !== "INITIAL" ? "open" : ""}>
        <summary>${clock}${safe(issueLabels[entry.issue] || entry.issue)} · ${safe(query)}
        · ${entry.outcome === "FAILED" ? "읽기 실패" : `${returned.length}건 중 신규 ${extra.length}건`}</summary><div class="entry-body">
        ${entry.expected_evidence ? `<p>확인 대상 · ${safe(entry.expected_evidence)}</p>` : ""}
        <p>${extra.length ? extra.map((key) => recordButton(key)).join(" ") : "새로 찾은 기록 없음"}</p></div></details>`;
    }
    if (entry.kind === "planning") {
      return `<details><summary>${clock}모델의 후속 조사 계획 · ${safe(planLabels[entry.outcome])}</summary>
        <div class="entry-body"><p>${safe(entry.model)} · ${safe(searchTerm(entry.query) || entry.reason)}</p>
        ${entry.record ? `<p>${recordButton(entry.record)} · ${safe(entry.field)}</p><p>${safe(entry.reason)}</p>` : ""}</div></details>`;
    }
    if (entry.kind === "assessment") {
      const detail = (label, keys) => keys.length
        ? `<p>${label} · ${keys.map((key) => recordButton(key)).join(" ")}</p>` : "";
      return `<details><summary>${clock}후보 및 사건 판정 · 재검증 ${entry.recalculated.length}건 · 재사용 ${entry.reused.length}건</summary>
        <div class="entry-body">${detail("재검증", entry.recalculated)}${detail("재사용", entry.reused)}${detail("이전 결과", entry.retired)}</div></details>`;
    }
    if (entry.kind === "review") return `<details><summary>${clock}${safe(reviewLabels[entry.action])}</summary><div class="entry-body"><p>${safe(entry.reason)}</p></div></details>`;
    const issue = {MISSING_SOURCE: "출처를 찾지 못했습니다.", UNSUPPORTED_CLAIM: "원본 필드가 사건 주장을 뒷받침하지 않습니다."}[entry.issue];
    return `<details><summary>${clock}출처·주장 검증${issue ? " · 실패" : ""}</summary>
      <div class="entry-body"><p>${safe(entry.reason || (entry.result_version != null ? "결과 버전 " + entry.result_version : ""))}</p>${issue ? `<p>${safe(issue)}</p>` : ""}</div></details>`;
  }).join("") || '<p class="empty">실행 이력이 없습니다.</p>'}</div>`;
}

function rememberReplay() {
  window.history.replaceState({}, "", caseUrl(current.case_id, "replay", replayIndex, rawRecord?.key));
}

function keepActiveStepVisible(scrollLeft) {
  const track = $("#replay-content .replay-layout nav");
  const active = track?.querySelector('[aria-current="step"]');
  if (!active || track.scrollWidth <= track.clientWidth) return;
  if (scrollLeft !== undefined) track.scrollLeft = scrollLeft;
  const bounds = track.getBoundingClientRect();
  const selected = active.getBoundingClientRect();
  if (selected.right > bounds.right - 6) track.scrollLeft += selected.right - bounds.right + 6;
  else if (selected.left < bounds.left + 6) track.scrollLeft -= bounds.left - selected.left + 6;
}

function drawReplay({animate = false, action = "", key = ""} = {}) {
  const host = $("#replay-content");
  if (!host) return;
  const update = () => {
    if (!host.isConnected) return;
    const scrollLeft = host.querySelector(".replay-layout nav")?.scrollLeft || 0;
    host.innerHTML = replayMarkup(replayFrames, replayIndex, replayTimer !== null, {
      safe, records: current.records || {}, recordButton, labels,
    });
    keepActiveStepVisible(scrollLeft);
    if (action) {
      const focus = [...host.querySelectorAll(`[data-action="${action}"]`)]
        .find((button) => !key || button.dataset.key === key);
      (focus?.disabled ? host.querySelector('[aria-current="step"]') : focus)?.focus({preventScroll: true});
    }
  };
  const allowMotion = animate && !gallery.motionReduced();
  replayTransition?.skipTransition();
  if (allowMotion && typeof host.startViewTransition === "function") {
    replayTransition = host.startViewTransition(update);
    replayTransition.finished.catch(() => {});
  } else {
    update();
    if (allowMotion) {
      host.querySelector(".replay-stage")?.animate(
        [{opacity: .65, transform: "translateY(3px)"}, {opacity: 1, transform: "translateY(0)"}],
        {duration: 155, easing: "ease-out"},
      );
    }
  }
}

function stopReplay() {
  if (replayTimer !== null) window.clearInterval(replayTimer);
  replayTimer = null;
  replayTransition?.skipTransition();
  replayTransition = null;
}

function moveReplay(index, action = "", key = "") {
  if (!replayFrames?.length) return;
  const next = Math.max(0, Math.min(replayFrames.length - 1, index));
  const changed = next !== replayIndex;
  replayIndex = next;
  if (next === replayFrames.length - 1) stopReplay();
  const frame = replayFrames[next];
  if (!frame.record_keys.includes(rawRecord?.key)) {
    rawRecord = null;
    recordRequest++;
    drawRecord();
  }
  rememberReplay();
  drawReplay({animate: changed, action, key});
}

async function loadReplay({record = ""} = {}) {
  const caseId = current.case_id;
  const checkpoint = current.checkpoint_id;
  if (replayCheckpoint !== checkpoint) {
    replayFrames = null;
    let result;
    try {
      result = await api(`/api/cases/${encodeURIComponent(caseId)}/replay`);
    } catch (error) {
      if (current?.case_id === caseId && current.checkpoint_id === checkpoint && activeTab === "replay") {
        const host = $("#replay-content");
        if (host) host.innerHTML = `<p class="empty" role="status">${safe(error.message)}</p>`;
      }
      return;
    }
    if (current?.case_id !== caseId || current.checkpoint_id !== checkpoint || activeTab !== "replay") return;
    if (result.checkpoint_id !== checkpoint) {
      await navigate({keepRecord: true});
      return;
    }
    replayFrames = result.frames;
    replayCheckpoint = checkpoint;
  }
  if (!replayFrames.length) {
    drawReplay();
    return;
  }
  replayIndex = Math.min(replayIndex, replayFrames.length - 1);
  drawReplay();
  if (record && replayFrames[replayIndex].record_keys.includes(record)) {
    try {
      await readRecord(record, {moveFocus: false});
    } catch (error) {
      message(error.message);
    }
  } else if (!replayFrames[replayIndex].record_keys.includes(rawRecord?.key)) {
    rawRecord = null;
    recordRequest++;
    drawRecord();
  }
  if (current?.case_id === caseId && current.checkpoint_id === checkpoint && activeTab === "replay") {
    rememberReplay();
    drawReplay();
  }
}

function drawRecord() {
  const target = $("#record-pane");
  if (!target) return;
  if (!rawRecord) {
    target.innerHTML = '<div class="record-header"><h2>기록 상세</h2></div><p class="empty">장부 기록을 선택하면 원본 필드와 출처 위치가 표시됩니다.</p>';
    return;
  }
  const record = rawRecord;
  const fields = ["Title", "Artist Name 1", "Knoedler Number", "Transaction", "Verbatim Notes"];
  if (record.raw["Verbatim Notes"]?.trim().toLowerCase() === "return") {
    fields.push("Entry Date-Year", "Entry Date-Month", "Entry Date-Day", "Sale Date-Year", "Sale Date-Month", "Sale Date-Day");
  }
  if (activeTab === "atlas") fields.push(...placesFor(record.raw, {}).map((place) => place.field));
  target.innerHTML = `<div class="record-header"><h2>기록 상세<span class="sr-only"> ${safe(record.record_id)}</span></h2>
    <p class="record-shelfmark"><strong class="record-id">${safe(record.record_id)}</strong><span>${safe(record.book)}권 ${safe(record.page)}쪽 ${safe(record.row)}행</span></p>
    ${activeTab === "replay" ? '<button type="button" class="record-back quiet" data-action="return-replay">조사 단계로 돌아가기</button>' : ""}</div>
    <div class="record-source"><span>Getty 장부 전사본</span>${record.archive_url
      ? `<a href="${safe(record.archive_url)}" target="_blank" rel="noopener noreferrer">Getty 원본 열기<span class="sr-only"> (새 탭)</span></a>` : ""}</div>
    <dl class="record-fields">${fields.map((field) => `<div><dt>${field}</dt><dd>${safe(record.raw[field] || "원본에 값 없음")}</dd></div>`).join("")}</dl>`
    + (activeTab !== "replay" && current?.status === "REVIEW_PENDING" && current.groups.some((group) => group.members.includes(record.key))
      ? `<div class="actions record-actions"><button class="action-button" data-action="focus" data-key="${safe(record.key)}">조사 대상 선택</button>
         <button class="action-button quiet" data-action="reject" data-key="${safe(record.key)}">후보 연결 기각</button></div>` : "");
}

function drawWorkspace() {
  if (!current) return;
  const allowed = current.status === "REVIEW_PENDING" && activeTab !== "replay";
  const work = lookupWork(current.intake.catalog_id);
  const artist = currentArtwork?.published?.artist || work?.artist || current.intake.artist;
  const artworkImage = currentArtwork?.published?.image || work?.image;
  const artworkLink = current.intake.catalog_ref ? "/?view=catalog&item=" + encodeURIComponent(current.intake.catalog_ref)
    : work ? "/?work=" + encodeURIComponent(work.id) : "";
  const canApprove = current.selected && current.verified_version === current.result_version;
  workspace.innerHTML = `<a class="case-back" href="/?view=investigations">조사 목록</a>
    <div class="workspace-head"><div class="workspace-identity">
    ${artworkImage ? `<a class="workspace-artwork" href="${safe(artworkLink)}" aria-label="작품 정보 열기"><img src="${safe(artworkImage)}" alt="" decoding="async"></a>` : ""}
    <div><h1 class="work-title">${safe(caseTitle(current.intake))}</h1>
    <div class="workspace-meta">${artist ? `<span>${safe(artist)}</span><span class="meta-divider" aria-hidden="true">/</span>` : ""}${pill(current.status)}<span>결과 버전 ${safe(current.result_version)}</span></div></div></div>
    ${allowed || current.status === "NEEDS_INFO" ? `<div class="workspace-controls"><div class="actions workspace-actions">
    ${current.status === "NEEDS_INFO" ? '<button class="action-button primary" data-action="clarify">정보 보완</button>' : ""}
    ${allowed ? `<button class="action-button" data-action="hold">보류</button><button class="action-button primary" data-action="approve"
      ${canApprove ? "" : 'disabled aria-describedby="workspace-review-hint"'}>검토 완료</button>` : ""}
    </div>${allowed && !canApprove ? `<p id="workspace-review-hint">${current.selected ? "선택한 근거의 검증이 필요합니다." : "장부 기록에서 조사 대상을 선택하세요."}</p>` : ""}</div>` : ""}
    </div>
    <dl class="workspace-facts">
      <div><dt>자료</dt><dd>Knoedler 장부</dd></div>
      ${current.intake.catalog_ref ? `<div><dt>작품</dt><dd><a href="/?view=catalog&item=${safe(current.intake.catalog_ref)}">카탈로그 항목</a></dd></div>` : ""}
      ${currentArtwork ? `<div><dt>소장기관</dt><dd>${safe(currentArtwork.institution)} · <span class="accession-id">${safe(currentArtwork.accession)}</span></dd></div>` :
        work ? `<div><dt>소장기관</dt><dd><a href="${safe(work.source)}" target="_blank" rel="noopener noreferrer">${safe(work.institution)} · ${safe(work.accession)}</a></dd></div>` : ""}
      <div><dt>스냅샷</dt><dd class="record-id" title="${safe(current.snapshot_id)}">${safe(current.snapshot_id.slice(0, 12))}</dd></div>
      <div><dt>후속 조회</dt><dd>${safe(current.followups || 0)}회</dd></div>
      ${current.intake.year ? `<div><dt>확인할 연도</dt><dd>${safe(current.intake.year)}년</dd></div>` : ""}
      ${current.reason ? `<div><dt>현재 상태</dt><dd>${safe(current.reason)}</dd></div>` : ""}</dl>
    <div class="work-grid">
      <section class="panel" aria-label="조사 결과">
        <div class="tabs" role="group" aria-label="조사 결과 화면">${Object.entries(tabs).map(([key, title]) => `<button type="button" data-action="tab" data-key="${key}" aria-pressed="${key === activeTab}">${title}</button>`).join("")}</div>
        ${activeTab === "atlas" ? '<evidence-atlas></evidence-atlas>' : activeTab === "replay" ? '<div id="replay-content"></div>' : activeTab === "timeline" ? timeline() : activeTab === "history" ? history() : comparison()}
      </section>
      <aside id="record-pane" class="panel record" aria-label="기록 상세" tabindex="-1"></aside>
    </div>`;
  drawRecord();
  if (activeTab === "replay") drawReplay();
  if (activeTab === "atlas") mountAtlas(workspace.querySelector("evidence-atlas"), current, {
    safe, recordButton, reduceMotion: gallery.motionReduced,
    onRecordChange(key) {
      recordRequest++;
      if (rawRecord?.key !== key) {
        rawRecord = null;
        drawRecord();
      }
    },
  });
}

async function readRecord(key, {moveFocus = true} = {}) {
  const token = ++recordRequest;
  const record = await api(`/api/cases/${current.case_id}/records/${encodeURIComponent(key)}`);
  if (token !== recordRequest) return;
  rawRecord = record;
  drawRecord();
  if (activeTab === "replay") rememberReplay();
  if (moveFocus && window.matchMedia("(max-width: 1000px)").matches) {
    $("#record-pane").focus({preventScroll: true});
    $("#record-pane").scrollIntoView({block: "start"});
  }
}

async function navigate({keepRecord = false} = {}) {
  const token = ++navigation;
  message();
  const params = new URL(location.href).searchParams;
  const id = params.get("case");
  const fromGallery = view === "gallery" && !!id;
  stopReplay();
  const destination = params.get("view");
  view = id ? "investigations" : destination === "sources" ? "sources"
    : params.has("work") ? "gallery" : ["catalog", "gallery"].includes(destination) ? "catalog" : "investigations";
  renderLocation();
  galleryView.hidden = view !== "gallery";
  $("#listing").hidden = view !== "investigations" || !!id;
  $("#sources").hidden = view !== "sources";
  $("#catalog-view").hidden = view !== "catalog";
  if (view !== "catalog") cancelCatalog();
  if (view !== "gallery") gallery.hide();
  if (!id) {
    current = null;
    currentArtwork = null;
    recordRequest++;
    workspace.hidden = true;
    if (view === "gallery") {
      gallery.show(params.get("work"));
      return;
    }
    if (view === "sources") {
      renderSources();
      return;
    }
    if (view === "catalog") {
      await renderCatalog(params, {safe, caseUrl, pill, stamp});
      return;
    }
    const rows = await api("/api/cases");
    if (token === navigation) {
      summaries = rows;
      renderList();
      renderLocation();
    }
    return;
  }
  const result = await api(`/api/cases/${encodeURIComponent(id)}`);
  if (token !== navigation) return;
  const catalogRef = result.intake.catalog_ref;
  const artwork = catalogRef
    ? currentArtwork?.id === catalogRef ? currentArtwork : await api("/api/catalog/" + encodeURIComponent(catalogRef)).catch(() => null)
    : null;
  if (token !== navigation) return;
  if (!keepRecord || current?.case_id !== id) {
    rawRecord = null;
    recordRequest++;
    selectedRecords = [];
  }
  current = result;
  currentArtwork = artwork;
  if (replayCheckpoint !== result.checkpoint_id) {
    replayFrames = null;
    replayCheckpoint = null;
  }
  summaries = [
    {case_id: id, intake: result.intake, status: result.status, updated_at: null},
    ...summaries.filter((entry) => entry.case_id !== id),
  ];
  activeTab = Object.hasOwn(tabs, params.get("tab")) ? params.get("tab") : "compare";
  const step = params.get("step");
  replayIndex = step && /^[1-9]\d{0,5}$/.test(step) ? Number(step) - 1 : 0;
  $("#listing").hidden = true;
  workspace.hidden = false;
  renderLocation();
  drawWorkspace();
  if (fromGallery && !gallery.motionReduced()) {
    workspace.querySelector(".workspace-identity")?.animate(
      [{opacity: .45, transform: "translateY(7px)"}, {opacity: 1, transform: "translateY(0)"}],
      {duration: 220, easing: "ease-out"},
    );
  }
  if (activeTab === "replay") await loadReplay({record: params.get("record")});
}

function loadSample() {
  const form = $("#intake-form");
  form.elements.title.value = "The Coming Storm";
  form.elements.artist.value = "Charles Jacque";
  form.elements.catalog_id.value = "";
}

function openIntake(clarifying, work = null) {
  const form = $("#intake-form");
  form.reset();
  for (const field of ["title", "artist", "stock"]) form.elements[field].readOnly = false;
  form.dataset.case = clarifying ? current.case_id : "";
  $("#intake-title").textContent = clarifying ? "작품 정보 보완" : "새 조사";
  const note = $("#intake-work");
  note.textContent = work ? `${work.title} · ${work.institution}` : "";
  note.hidden = !work;
  $("#intake-sample").hidden = !!work;
  if (work) {
    form.elements.title.value = work.query.title;
    form.elements.artist.value = work.query.artist;
    form.elements.catalog_id.value = work.id;
  }
  message("", "#intake-error");
  $("#intake-dialog").showModal();
  form.elements.title.focus();
}

async function openGalleryWork(work = gallery.active()) {
  const token = navigation;
  const cases = await api("/api/cases");
  if (token !== navigation || (view === "gallery" && work.id !== gallery.active().id)) return;
  const open = cases.filter((entry) => entry.intake.catalog_id === work.id
    && ["NEEDS_INFO", "RUNNING", "REVIEW_PENDING"].includes(entry.status));
  if (open.length === 1) {
    window.history.pushState({}, "", caseUrl(open[0].case_id));
    await navigate();
  } else if (open.length > 1) {
    intakeChoice = work;
    $("#gallery-case-links").innerHTML = open.map((entry) => `
      <li><a href="${safe(caseUrl(entry.case_id))}">${safe(stamp(entry.updated_at))} · ${safe(labels[entry.status])}</a></li>`
    ).join("");
    $("#gallery-cases").showModal();
  } else openIntake(false, work);
}

const zoomStage = $("#zoom-stage");
const zoomImage = $("#zoom-image");
const zoomLens = $("#zoom-lens");
const zoomStudy = $("#zoom-study");
let zoomPoint = [0.5, 0.5];

function drawLens() {
  if (zoomLens.hidden || !zoomImage.naturalWidth) return;
  const image = zoomImage.getBoundingClientRect();
  const stage = zoomStage.getBoundingClientRect();
  if (!image.width || !image.height) return;
  const diameter = zoomLens.offsetWidth;
  const radius = diameter / 2;
  const [x, y] = zoomPoint;
  const scale = 2.6;
  const width = image.width * scale;
  const height = image.height * scale;
  const clampLens = (position, limit) => Math.min(Math.max(position, radius), Math.max(radius, limit - radius));
  zoomLens.style.left = `${clampLens(image.left - stage.left + image.width * x, stage.width)}px`;
  zoomLens.style.top = `${clampLens(image.top - stage.top + image.height * y, stage.height)}px`;
  zoomLens.style.backgroundSize = `${width}px ${height}px`;
  zoomLens.style.backgroundPosition = `${Math.min(0, Math.max(diameter - width, radius - width * x))}px ${Math.min(0, Math.max(diameter - height, radius - height * y))}px`;
}

zoomStudy.addEventListener("click", () => {
  const active = zoomLens.hidden;
  zoomLens.hidden = !active;
  zoomStudy.setAttribute("aria-pressed", String(active));
  if (active) {
    zoomStage.tabIndex = 0;
    zoomStage.focus({preventScroll:true});
    drawLens();
  } else zoomStage.removeAttribute("tabindex");
});
zoomImage.addEventListener("load", drawLens);
new ResizeObserver(drawLens).observe(zoomStage);
zoomStage.addEventListener("pointermove", event => {
  if (zoomLens.hidden || (event.pointerType === "touch" && !event.buttons)) return;
  const image = zoomImage.getBoundingClientRect();
  if (!image.width || !image.height) return;
  zoomPoint = [(event.clientX - image.left) / image.width, (event.clientY - image.top) / image.height]
    .map(value => Math.max(0, Math.min(1, value)));
  drawLens();
});
zoomStage.addEventListener("keydown", event => {
  if (zoomLens.hidden) return;
  const delta = {ArrowLeft:[-.05,0], ArrowRight:[.05,0], ArrowUp:[0,-.05], ArrowDown:[0,.05]}[event.key];
  if (!delta) return;
  event.preventDefault();
  zoomPoint = zoomPoint.map((value,index) => Math.max(0, Math.min(1, value + delta[index])));
  drawLens();
});

function zoomArtwork(work = gallery.active()) {
  $("#zoom-title").textContent = work.title;
  zoomLens.hidden = true;
  zoomStudy.setAttribute("aria-pressed", "false");
  zoomStage.removeAttribute("tabindex");
  zoomPoint = [.5,.5];
  zoomImage.src = work.image;
  zoomImage.alt = work.title;
  zoomLens.style.backgroundImage = `url("${zoomImage.src}")`;
  $("#zoom-credit").textContent = work.credit;
  $("#gallery-zoom").showModal();
}

function openReview(action, target) {
  $("#review-form").reset();
  revisionAction = {action, target, caseId: current.case_id, result_version: current.result_version, checkpoint_id: current.checkpoint_id, review_id: crypto.randomUUID()};
  $("#review-title").textContent = reviewLabels[action];
  $("#review-context").textContent = `결과 버전 ${current.result_version}${target ? " · " + current.records[target].record_id : ""}`;
  message("", "#review-error");
  $("#review-dialog").showModal();
  $("#review-form").elements.reason.focus();
}

document.addEventListener("click", async (event) => {
  const actionButton = event.target.closest("button[data-action]");
  const localLink = event.target.closest('a[href^="/"]');
  if (!actionButton && localLink && event.button === 0 && !event.ctrlKey && !event.metaKey && !event.shiftKey && !event.altKey) {
    event.preventDefault();
    localLink.closest("dialog")?.close();
    window.history.pushState({}, "", localLink.href);
    navigate().catch((error) => message(error.message));
    return;
  }
  if (!actionButton) return;
  const {action, key} = actionButton.dataset;
  try {
    if (["gallery-prev", "gallery-next", "gallery-select"].includes(action)) {
      if (action === "gallery-select") gallery.choose(key);
      else gallery.move(action === "gallery-next" ? 1 : -1);
    } else if (action === "gallery-open" || action === "gallery-zoom") {
      openingButton = actionButton;
      if (action === "gallery-open") {
        actionButton.disabled = true;
        try { await openGalleryWork(); } finally { actionButton.disabled = false; }
      } else zoomArtwork();
    } else if (action === "gallery-new") {
      $("#gallery-cases").close();
      openIntake(false, intakeChoice || gallery.active());
    } else if (action === "desk-refresh") {
      actionButton.disabled = true;
      try {
        await navigate();
        if (view === "investigations" && !current) message("조사 목록을 갱신했습니다.", "#notice", "success");
      } finally { actionButton.disabled = false; }
    } else if (action === "catalog-zoom") {
      const entry = getCatalogEntry();
      if (!entry?.published?.full_image) return;
      openingButton = actionButton;
      zoomArtwork({...entry.published, image: entry.published.full_image, credit: entry.institution});
    } else if (action === "catalog-intake") {
      const entry = getCatalogEntry();
      const row = entry?.records.find(record => record.key === key);
      if (!row) return;
      openingButton = actionButton;
      openIntake(false, illustratedWork(entry));
      const form = $("#intake-form");
      for (const field of ["title", "artist", "stock"]) {
        form.elements[field].value = row[field];
        form.elements[field].readOnly = true;
      }
      form.elements.catalog_ref.value = entry.id;
      form.elements.source_key.value = row.key;
      $("#intake-work").textContent = `${entry.institution} · ${entry.accession} · ${row.record_id}`;
      $("#intake-work").hidden = false;
      $("#intake-sample").hidden = true;
      form.elements.year.focus();
    } else if (action === "new" || action === "clarify" || action === "sample-intake" || action === "ledger-intake") {
      openingButton = actionButton;
      openIntake(action === "clarify");
      if (action === "sample-intake") loadSample();
      if (action === "ledger-intake") {
        const fields = $("#intake-form").elements;
        for (const name of ["title", "artist", "stock"]) fields[name].value = actionButton.dataset[name];
      }
    } else if (action.startsWith("close-")) {
      actionButton.closest("dialog").close();
    } else if (action === "sample") {
      loadSample();
    } else if (action === "filter" || action === "clear-filter") {
      statusFilter = action === "filter" ? key : "";
      if (action === "clear-filter") {
        $("#filter-text").value = "";
        $("#filter-text").focus();
      }
      renderList();
    } else if (action === "tab") {
      stopReplay();
      activeTab = key;
      window.history.replaceState({}, "", caseUrl(current.case_id, key, replayIndex));
      drawWorkspace();
      workspace.querySelector(`[data-action="tab"][data-key="${key}"]`)?.focus();
      if (key === "replay") await loadReplay();
    } else if (action === "replay-step" || action === "replay-prev" || action === "replay-next") {
      stopReplay();
      const next = action === "replay-step" ? Number(key) : replayIndex + (action === "replay-next" ? 1 : -1);
      moveReplay(next, action, key);
    } else if (action === "replay-play") {
      if (!replayFrames?.length) return;
      if (replayTimer !== null) {
        stopReplay();
        drawReplay({action});
      } else {
        const restart = replayIndex === replayFrames.length - 1;
        replayTimer = window.setInterval(() => moveReplay(replayIndex + 1), 2000);
        if (restart) moveReplay(0, action);
        else drawReplay({action});
      }
    } else if (action === "return-replay") {
      const step = $("#replay-content [aria-current='step']");
      step?.focus({preventScroll: true});
      step?.scrollIntoView({block: "center", inline: "nearest"});
    } else if (action === "record") {
      await readRecord(key);
    } else if (action === "compare") {
      selectedRecords = selectedRecords.includes(key) ? selectedRecords.filter((value) => value !== key) : [...selectedRecords, key].slice(-2);
      drawWorkspace();
      [...workspace.querySelectorAll('[data-action="compare"]')].find((item) => item.dataset.key === key)?.focus();
    } else if (Object.hasOwn(reviewLabels, action)) {
      openingButton = actionButton;
      openReview(action, key);
    }
  } catch (error) { message(error.message); }
});

async function submit(event, errorSelector, run) {
  event.preventDefault();
  const button = event.currentTarget.querySelector('[type="submit"]');
  button.disabled = true;
  message("", errorSelector);
  try { await run(event.currentTarget); }
  catch (error) { message(error.message, errorSelector); }
  finally { button.disabled = false; }
}

$("#intake-form").addEventListener("submit", (event) => submit(event, "#intake-error", async (form) => {
  const id = form.dataset.case;
  const details = Object.fromEntries(new FormData(form));
  if (!details.catalog_id) delete details.catalog_id;
  if (!details.catalog_ref) delete details.catalog_ref;
  if (!details.source_key) delete details.source_key;
  if (!details.year) delete details.year;
  const result = await api(id ? `/api/cases/${id}/clarify` : "/api/cases", details);
  $("#intake-dialog").close();
  window.history.pushState({}, "", caseUrl(result.case_id));
  await navigate();
}));

$("#review-form").addEventListener("submit", (event) => submit(event, "#review-error", async (form) => {
  const {caseId, ...decision} = revisionAction;
  await api(`/api/cases/${caseId}/review`, {...decision, reason: form.elements.reason.value});
  $("#review-dialog").close();
  await navigate({keepRecord: true});
}));

for (const dialog of document.querySelectorAll("dialog")) {
  dialog.addEventListener("close", () => openingButton?.focus());
}

initializeDesk($("#listing"));
$("#desk-status").addEventListener("change", (event) => {
  statusFilter = event.target.value;
  renderList();
});
$("#filter-text").addEventListener("input", renderList);
document.addEventListener("keydown", (event) => {
  if (event.key !== "/" || event.ctrlKey || event.metaKey || event.altKey || current || view !== "investigations"
      || document.querySelector("dialog[open]") || event.target.closest("input, textarea, [contenteditable]")) return;
  event.preventDefault();
  $("#filter-text").focus();
});
window.addEventListener("popstate", () => navigate().catch((error) => message(error.message)));
window.addEventListener("resize", () => {
  if (activeTab === "replay") keepActiveStepVisible();
});
api("/api/snapshot").then(({records}) => {
  const count = `${records.toLocaleString("ko-KR")}건`;
  $("#collection").textContent = `Getty Provenance Index · ${count}`;
  $("#desk-ledger-size").textContent = count;
}).catch((error) => message(error.message));
navigate().catch((error) => message(error.message));
