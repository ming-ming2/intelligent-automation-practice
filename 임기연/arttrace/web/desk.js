import {lookupWork} from "./catalog.js";

const metrics = [
  ["", "전체 조사"],
  ["REVIEW_PENDING", "검토 대기"],
  ["NEEDS_INFO", "정보 보완"],
  ["REVIEWED", "검토 완료"],
];
const statuses = {RUNNING:"조사 중", REVIEW_PENDING:"검토 대기", NEEDS_INFO:"정보 보완", REVIEWED:"검토 완료", HOLD:"보류", ERROR:"실행 오류"};
const icon = (path) => `<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${path}"/></svg>`;
const fmt = new Intl.NumberFormat("ko-KR");
const caseIcon = icon("M5 3h11l3 3v15H5z M9 10h6 M9 14h6");
let previewRequest;
let previewId;
let previewUpdated;
let previewFormat;

export function initializeDesk(host) {
  host.innerHTML = `<header class="desk-head edition-heading"><div><h1 lang="en">Investigations</h1><p id="desk-head-note" aria-live="polite"></p></div>
      <button type="button" data-action="desk-refresh" class="action-button desk-refresh">${icon("M20 6v5h-5 M19.5 10A8 8 0 1 0 19 17")}새로고침</button></header>
    <div class="desk-grid"><div class="desk-lane"><section class="desk-queue desk-panel" aria-labelledby="queue-title">
      <div class="desk-panel-head"><h2 id="queue-title">조사 목록</h2><span id="desk-row-count" aria-live="polite"></span></div>
      <div class="desk-metrics" aria-label="상태별 조사 수">${metrics.map(([id,label]) =>
        `<button data-action="filter" data-key="${id}" aria-pressed="${!id}"><span class="metric-label">${label}</span><strong data-count="${id}">—</strong></button>`).join("")}</div>
      <div class="desk-tools"><label class="search-control"><span class="sr-only">작품명, 작가, 재고 번호 또는 조사 ID로 검색</span><span class="search-symbol" aria-hidden="true"></span><input id="filter-text" type="search" placeholder="조사 검색"><kbd aria-hidden="true">/</kbd></label>
        <label class="sr-only" for="desk-status">조사 상태</label><select id="desk-status"><option value="">모든 상태</option>${Object.entries(statuses).map(([key,label]) => `<option value="${key}">${label}</option>`).join("")}</select>
      </div>
      <div class="desk-table"><table><thead><tr><th scope="col">조사 대상</th><th scope="col">상태</th><th scope="col">최근 갱신</th><th scope="col"><span class="sr-only">빠른 보기</span></th></tr></thead><tbody id="case-rows"><tr><td colspan="4">조사 목록을 불러오는 중입니다.</td></tr></tbody></table></div>
    </section>
      <section class="desk-panel desk-activity"><div class="desk-panel-head"><h2>최근 조사 활동</h2><span>최근 7일</span></div><div id="desk-chart" class="desk-chart"></div></section></div>
    <aside class="desk-side" aria-label="선택한 조사와 자료"><section class="desk-panel desk-preview"><div class="desk-panel-head"><h2>조사 빠른 보기</h2></div><div id="desk-preview" aria-live="polite"></div></section>
      <section class="desk-reference" aria-labelledby="desk-reference-title">
        <a class="desk-reference-image" href="/?view=catalog&q=1937.1039" aria-label="The Herring Net 작품 정보"><img src="/artworks/chicago-1937.1039-thumb.jpg" alt="" loading="lazy"><span>The Herring Net</span></a>
        <div><h2 id="desk-reference-title">자료 찾아보기</h2><a href="/?view=catalog">작품 카탈로그</a><a href="/?view=sources">Getty 장부 검색 <small id="desk-ledger-size"></small></a></div>
      </section></aside></div>`;

  host.addEventListener("click", (event) => {
    const button = event.target.closest("[data-preview-case]");
    if (!button) return;
    showPreview(button.dataset.previewCase, button.dataset.updated, true);
    if (window.matchMedia("(max-width: 760px)").matches) {
      document.querySelector(".desk-preview").scrollIntoView({block: "nearest"});
    }
  });
}

async function showPreview(id, updated, refresh = false) {
  for (const button of document.querySelectorAll("[data-preview-case]")) {
    button.setAttribute("aria-pressed", String(button.dataset.previewCase === id));
    button.closest("tr").classList.toggle("preview-selected", button.dataset.previewCase === id);
  }
  if (!refresh && previewId === id && previewUpdated === updated) return;
  previewRequest?.abort();
  previewId = id;
  previewUpdated = updated;
  const target = document.querySelector("#desk-preview");
  if (!id) {
    target.removeAttribute("aria-busy");
    target.innerHTML = '<p class="muted">조사를 시작하면 이곳에서 근거와 다음 작업을 확인할 수 있습니다.</p>';
    return;
  }
  const signal = (previewRequest = new AbortController()).signal;
  target.setAttribute("aria-busy", "true");
  if (!target.querySelector(".preview-identity")) {
    target.innerHTML = '<p class="muted">조사 기록을 불러오는 중입니다.</p>';
  }
  try {
    const response = await fetch("/api/cases/" + encodeURIComponent(id), {signal});
    if (!response.ok) throw new Error();
    const state = await response.json();
    const example = lookupWork(state.intake.catalog_id);
    const catalogRef = state.intake.catalog_ref;
    const entry = catalogRef ? await fetch("/api/catalog/" + encodeURIComponent(catalogRef), {signal})
      .then(result => result.ok ? result.json() : null).catch(() => null) : null;
    if (signal.aborted) return;
    const {safe, caseTitle, caseUrl, pill} = previewFormat;
    const records = Object.keys(state.records || {}).length;
    const events = Object.keys(state.events || {}).length;
    const artist = entry?.published?.artist || example?.artist || state.intake.artist;
    const image = entry?.published?.image || example?.image;
    const artworkUrl = catalogRef ? "/?view=catalog&item=" + encodeURIComponent(catalogRef)
      : example ? "/?work=" + encodeURIComponent(example.id) : "";
    const selected = state.selected && state.records?.[state.selected];
    const source = selected && [
      selected.stock && ("재고 " + selected.stock),
      selected.book && selected.page && (selected.book + "권 " + selected.page + "쪽"),
    ].filter(Boolean).join(" · ");
    const reason = {REVIEW_PENDING: "원문을 대조하고 판단을 저장하세요.", NEEDS_INFO:"조사 입력에 필요한 정보를 보완하세요."}[state.status];
    target.innerHTML = `<div class="preview-identity${image ? " preview-illustrated" : ""}">
      <div><h3>${safe(caseTitle(state.intake))}</h3>${artist ? `<p>${safe(artist)}</p>` : ""}<p class="preview-status">${pill(state.status)}</p></div>
      ${image ? `<a class="preview-artwork" href="${safe(artworkUrl)}" aria-label="작품 정보 열기"><img src="${safe(image)}" alt="" decoding="async"></a>` : ""}
      </div>
      <dl class="preview-facts"><div><dt>장부 기록</dt><dd>${fmt.format(records)}</dd></div><div><dt>사건</dt><dd>${fmt.format(events)}</dd></div><div><dt>후속 조회</dt><dd>${fmt.format(state.followups || 0)}</dd></div></dl>
      ${source ? `<p class="preview-source"><span>선택한 장부</span><strong>${safe(source)}</strong></p>` : ""}
      ${reason || state.reason ? `<p class="preview-note">${safe(reason || state.reason)}</p>` : ""}
      <div class="preview-links"><a class="action-button primary preview-primary" href="${safe(caseUrl(id))}">${state.status === "REVIEW_PENDING" ? "검토 이어가기" : "조사 열기"}</a>
      <div class="preview-utilities"><a href="${safe(caseUrl(id, "replay"))}">실행 비교</a><a href="${safe(caseUrl(id, "atlas"))}">근거 지도</a></div></div>`;
    const previewImage = target.querySelector(".preview-artwork img");
    previewImage?.addEventListener("error", () => {
      previewImage.closest(".preview-identity")?.classList.remove("preview-illustrated");
      previewImage.parentElement.remove();
    }, {once: true});
    target.removeAttribute("aria-busy");
  } catch {
    if (!signal.aborted) {
      target.removeAttribute("aria-busy");
      target.textContent = "조사 기록을 불러오지 못했습니다. 목록에서 다시 열어 주세요.";
    }
  }
}

function renderActivity(rows) {
  const now = new Date();
  const days = Array.from({length:7}, (_, index) => new Date(now.getFullYear(), now.getMonth(), now.getDate() - 6 + index));
  const counts = days.map(() => 0);
  const keys = days.map((date) => date.toDateString());
  for (const row of rows) {
    if (!row.updated_at) continue;
    const index = keys.indexOf(new Date(row.updated_at).toDateString());
    if (index >= 0) counts[index]++;
  }
  const peak = Math.max(1, ...counts);
  const scale = counts.map((n, i) => `<div class="desk-bar"><span>${n}</span><i style="--height:${100*n/peak}%"></i><small>${days[i].getMonth()+1}/${days[i].getDate()}</small></div>`).join("");
  return `<div class="activity-total"><strong>${fmt.format(counts.reduce((a,b)=>a+b,0))}</strong><span>갱신된 조사</span></div><div class="desk-bars" aria-label="날짜별 마지막 갱신 조사 수">${scale}</div>`;
}

export function updateDesk(rows, filter, format) {
  previewFormat = format;
  const {safe, caseUrl, caseTitle, stamp, pill} = format;
  const term = document.querySelector("#filter-text").value.trim().toLocaleLowerCase();
  document.querySelector("#desk-status").value = filter;
  document.querySelectorAll(".desk-metrics button").forEach((button) => {
    const key = button.dataset.key;
    button.setAttribute("aria-pressed", String(key === filter));
    button.querySelector("strong").textContent = fmt.format(key ? rows.filter((row) => row.status === key).length : rows.length);
  });
  const matches = rows.filter(({case_id,intake,status}) =>
    (!filter || status === filter) && [case_id, intake.stock, intake.title, intake.artist, caseTitle(intake), lookupWork(intake.catalog_id)?.artist]
      .some((value) => value && value.toLocaleLowerCase().includes(term)));
  document.querySelector("#desk-row-count").textContent = `${fmt.format(matches.length)}건`;
  const reviewCount = rows.filter(row => row.status === "REVIEW_PENDING").length;
  document.querySelector("#desk-head-note").textContent = reviewCount
    ? `검토를 기다리는 조사가 ${fmt.format(reviewCount)}건 있습니다.`
    : rows.length ? "검토 대기 중인 조사가 없습니다." : "작품이나 재고 번호로 새 조사를 시작할 수 있습니다.";
  document.querySelector("#case-rows").innerHTML = matches.map(({case_id,intake,status,updated_at}) => {
    const work = lookupWork(intake.catalog_id);
    const art = work ? `<img src="${work.image}" alt="" loading="lazy">` : `<span class="desk-case-icon">${caseIcon}</span>`;
    return `<tr><td><a class="desk-case" href="${safe(caseUrl(case_id))}">${art}<span><b>${safe(caseTitle(intake))}</b><small>${safe(work?.artist || intake.artist || (intake.stock && "재고 " + intake.stock) || case_id.slice(0,8))}</small></span></a>
      </td><td>${pill(status)}</td><td><time datetime="${safe(updated_at)}">${safe(stamp(updated_at))}</time></td>
      <td><button type="button" class="desk-preview-button" data-preview-case="${safe(case_id)}" data-updated="${safe(updated_at)}" aria-label="${safe(caseTitle(intake))} 빠른 보기" aria-pressed="false">${icon("M4 5h16v14H4z M14 5v14 M16.7 9h1 M16.7 12h1")}</button></td></tr>`;
  }).join("") || `<tr><td colspan="4" class="desk-empty"><strong>${term || filter ? "조건에 맞는 조사가 없습니다." : "아직 저장된 조사가 없습니다."}</strong><button data-action="${term || filter ? "clear-filter" : "new"}">${term || filter ? "검색 조건 지우기" : "첫 조사 시작"}</button></td></tr>`;
  document.querySelector("#desk-chart").innerHTML = renderActivity(rows);
  const item = matches.find(row => row.case_id === previewId) || matches[0];
  showPreview(item?.case_id ?? null, item?.updated_at || "");
}
