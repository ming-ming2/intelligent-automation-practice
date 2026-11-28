import {illustratedWork, works} from "./catalog.js";

const view = document.querySelector("#catalog-content");
const formatNumber = new Intl.NumberFormat("ko-KR");
let activeRequest;
let currentEntry;
let currentCases = [];

export function getCatalogEntry() {
  return currentEntry;
}

export function cancelCatalog() {
  activeRequest?.abort();
}

function url(params, changes = {}) {
  const next = new URLSearchParams(params);
  next.set("view", "catalog");
  for (const [key, value] of Object.entries(changes)) {
    if (value) next.set(key, value);
    else next.delete(key);
  }
  return "/?" + next;
}

function title(item) {
  return illustratedWork(item)?.title || item.published?.title || item.title || "장부에 제목 미기재";
}

function artist(item) {
  return illustratedWork(item)?.artist || item.published?.artist || item.artist || "작가 미기재";
}

function casesFor(item) {
  const illustration = illustratedWork(item);
  return currentCases.filter(({intake}) => intake.catalog_ref === item.id ||
    illustration && intake.catalog_id === illustration.id);
}

function placeholder() {
  return '<span class="catalog-thumb catalog-placeholder" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.4"><rect x="4" y="3" width="16" height="18" rx="1"/><path d="M8 8h8m-8 4h8m-8 4h5"/></svg></span>';
}

function thumbnail(item, safe, {framed = false, detail = false} = {}) {
  const source = (detail ? item.published?.full_image : item.published?.image) || illustratedWork(item)?.image;
  if (!source) return placeholder();
  if (!framed) return `<img class="catalog-thumb" src="${safe(source)}" alt="" loading="lazy" decoding="async">`;
  return `<span class="catalog-thumb artwork-frame" data-accession="${safe(item.accession)}">
    <img class="catalog-painting" src="${safe(source)}" alt="" ${detail ? "" : 'loading="lazy"'} decoding="async">
  </span>`;
}

function renderList(data, params, safe) {
  const query = params.get("q") || "";
  const institution = params.get("institution") || "";
  const images = params.get("images") === "1";
  const sourceLinks = params.get("source_links") === "1";
  const grid = params.get("mode") === "grid" || images && params.get("mode") !== "list";
  const mode = grid ? "grid" : "list";
  const pages = Math.max(1, Math.ceil(data.total / data.page_size));
  const first = (data.page - 1) * data.page_size + 1;
  const link = (label, active, changes) => `<a href="${safe(url(params, changes))}"${active ? ' aria-current="true"' : ""}>${label}</a>`;
  view.innerHTML = `<form id="catalog-filter" class="catalog-filter panel">
      <label>작품 검색<input name="q" type="search" maxlength="300" value="${safe(query)}" placeholder="작품명, 작가, 소장번호 또는 장부 번호"></label>
      <div class="catalog-select"><label for="catalog-institution">소장기관</label>
        <select id="catalog-institution" name="institution"><option value="">전체 기관</option>
        ${data.institutions.map(name => `<option value="${safe(name)}" ${name === institution ? "selected" : ""}>${safe(name)}</option>`).join("")}</select></div>
      <button class="action-button primary search-action"><span class="control-mark control-search" aria-hidden="true"></span>검색</button>${query || institution ? `<a class="reset-search" href="${safe(url(params, {q: null, institution: null, page: null}))}">초기화</a>` : ""}
    </form>
    <details class="catalog-examples"><summary>예시로 조사해 보기</summary>
      <ul>${works.map(work => `<li><a href="/?work=${safe(work.id)}">${safe(work.title)}</a></li>`).join("")}</ul>
      <button type="button" data-action="sample-intake">The Coming Storm 장부 조사</button>
    </details>
    <section class="panel catalog-results" aria-labelledby="catalog-result-heading">
      <div class="catalog-results-head">
        <div class="catalog-result-total"><h2 id="catalog-result-heading">작품 항목 ${formatNumber.format(data.total)}건</h2>
          ${data.items.length ? `<span>${formatNumber.format(first)}–${formatNumber.format(first + data.items.length - 1)}</span>` : ""}</div>
        <div class="catalog-view-tools">
          <nav aria-label="이미지 필터" class="catalog-segments">
            ${link("전체 작품", !images && !sourceLinks, {images: null, source_links: null, mode, page: images || sourceLinks ? null : params.get("page")})}
            ${link("이미지 있는 작품", images, {images: 1, source_links: null, mode, page: images ? params.get("page") : null})}
            ${link("원본 링크", sourceLinks, {images: null, source_links: 1, mode, page: sourceLinks ? params.get("page") : null})}
          </nav>
          <nav aria-label="작품 표시 방식" class="catalog-segments catalog-modes">
            ${link("목록", !grid, {mode: "list"})}
            ${link("전시", grid, {mode: "grid"})}
          </nav>
        </div>
      </div>
      ${data.items.length ? `<ul class="catalog-list${grid ? " catalog-gallery" : ""}">${data.items.map(item => {
        const count = casesFor(item).length;
        return `<li><a class="catalog-row" href="${safe(url(params, {item: item.id}))}">
          ${thumbnail(item, safe, {framed: grid})}<span class="catalog-work"><strong>${safe(title(item))}</strong><span>${safe(artist(item))}</span></span>
          <span class="catalog-location">${safe(item.institution)}<small class="accession-id">${safe(item.accession)}</small></span>
          <span class="catalog-count">장부 ${formatNumber.format(item.record_count)}건${count ? `<small>조사 ${count}건</small>` : ""}</span>
        </a></li>`;
      }).join("")}</ul>` : `<p class="catalog-empty">일치하는 작품 항목이 없습니다.
        ${images || sourceLinks ? link("이미지 조건 해제", false, {images: null, source_links: null, mode, page: null}) :
        '<a href="/?view=sources">전체 장부에서 검색</a>'}</p>`}
      ${pages > 1 ? `<nav class="catalog-pages" aria-label="작품 검색 결과 페이지">
        ${data.page > 1 ? `<a href="${safe(url(params, {page: data.page - 1}))}">이전</a>` : "<span></span>"}
        <span>${data.page} / ${pages} 페이지</span>
        ${data.page < pages ? `<a href="${safe(url(params, {page: data.page + 1}))}">다음</a>` : "<span></span>"}
      </nav>` : ""}
    </section>`;
}

function renderDetail(item, params, {safe, caseUrl, pill, stamp}) {
  const work = illustratedWork(item);
  const published = item.published;
  const saved = casesFor(item);
  const navigation = item.navigation;
  const frame = thumbnail(item, safe, {framed: true, detail: true});
  const adjacent = (neighbor, label) => neighbor
    ? `<a href="${safe(url(params, {item: neighbor.id, page: neighbor.page}))}" aria-label="${label} 작품 · ${safe(neighbor.title || "장부에 제목 미기재")}">${label}</a>`
    : `<span aria-disabled="true">${label}</span>`;
  view.innerHTML = `<div class="catalog-detail-nav">
    <a class="case-back" href="${safe(url(params, {item: null, page: navigation?.page || params.get("page")}))}">검색 결과로 돌아가기</a>
    ${navigation?.total > 1 ? `<nav class="catalog-neighbors" aria-label="검색 결과의 작품 이동">
      ${adjacent(navigation.previous, "이전")}
      <span aria-label="검색 결과 ${navigation.total}건 중 ${navigation.position}번째">${formatNumber.format(navigation.position)} / ${formatNumber.format(navigation.total)}</span>
      ${adjacent(navigation.next, "다음")}
    </nav>` : ""}
    </div>
    <article class="panel catalog-item ${work || item.published?.image ? "catalog-item-illustrated" : ""}">
      ${published?.full_image ? `<button class="catalog-image-button" type="button" data-action="catalog-zoom" aria-label="${safe(title(item))} 확대">${frame}</button>` : frame}
      <div class="catalog-object-label"><h2 tabindex="-1">${safe(title(item))}</h2>
      <p class="catalog-object-artist">${safe(artist(item))}</p>
      <dl class="catalog-object-facts">
        <div><dt>소장기관</dt><dd>${safe(item.institution)}</dd></div>
        <div><dt>소장번호</dt><dd class="accession-id">${safe(item.accession)}</dd></div>
      </dl>
      ${published?.full_image || work ? `<div class="catalog-links">
          ${published?.full_image ? '<button type="button" class="action-button" data-action="catalog-zoom"><span class="control-mark control-search" aria-hidden="true"></span>이미지 확대</button>' : ""}
          ${work ? `<a href="/?work=${safe(work.id)}">전시 보기</a>` : ""}
          </div>` : ""}
      ${published || work ? `<div class="catalog-links catalog-provenance-links">
          <a href="${safe(published?.source || work.source)}" target="_blank" rel="noopener noreferrer">${safe(published?.source_name || "소장기관 원문")}</a>
          ${published?.image_source ? `<a href="${safe(published.image_source)}" target="_blank" rel="noopener noreferrer">이미지 출처</a>` : ""}
          ${published?.image_rights ? `<span class="muted">${safe(published.image_rights)}</span>` : ""}
          ${published?.image_source && !published.full_image ? '<span class="muted">원본 링크만 제공</span>' : ""}
          </div>` :
          "<p class='muted'>이미지 출처 미연결</p>"}</div>
    </article>
    <div class="catalog-detail-grid">
      <section class="panel catalog-evidence"><h2>연결된 Getty 장부</h2>
        <ul>${item.records.map(row => `<li><div><strong>${safe(row.title || "제목 미기재")}</strong>
          <p>${safe(row.artist || "작가 미기재")} · ${safe(row.record_id)} · ${safe(row.book)}권 ${safe(row.page)}쪽 ${safe(row.row)}행${row.stock ? " · 재고 " + safe(row.stock) : ""}</p></div>
          <div class="catalog-links">${row.archive_url ? `<a href="${safe(row.archive_url)}" target="_blank" rel="noopener noreferrer">Getty 원본</a>` : ""}
          <button type="button" class="action-button primary" data-action="catalog-intake" data-key="${safe(row.key)}">이 기록으로 조사</button></div></li>`).join("")}</ul>
      </section>
      <section class="panel catalog-cases"><h2>저장된 조사</h2>
        ${saved.length ? `<ul>${saved.map(row => `<li><a href="${safe(caseUrl(row.case_id))}">${safe(stamp(row.updated_at))}</a>${pill(row.status)}</li>`).join("")}</ul>`
        : "<p class='muted'>이 항목에 연결된 조사가 없습니다.</p>"}</section>
    </div>`;
}

export async function renderCatalog(params, format) {
  cancelCatalog();
  const controller = new AbortController();
  activeRequest = controller;
  const {signal} = controller;
  const item = params.get("item");
  currentEntry = null;
  view.innerHTML = '<p role="status" class="catalog-empty">작품을 불러오는 중입니다.</p>';
  const query = new URLSearchParams();
  for (const key of ["q", "institution", "page", "images", "source_links"]) {
    if (params.get(key)) query.set(key, params.get(key));
  }
  async function get(path) {
    const response = await fetch(path, {signal});
    if (!response.ok) throw new Error(response.status);
    return response.json();
  }
  try {
    const [data, cases] = await Promise.all([
      get(`/api/catalog${item ? "/" + encodeURIComponent(item) : ""}?${query}`),
      get("/api/cases").catch(() => []),
    ]);
    if (signal.aborted) return;
    currentCases = cases;
    if (item) {
      currentEntry = data;
      renderDetail(data, params, format);
      view.querySelector(".catalog-item h2").focus({preventScroll: true});
      window.scrollTo({top: 0, behavior: "instant"});
    } else renderList(data, params, format.safe);
  } catch (error) {
    if (signal.aborted) return;
    view.innerHTML = `<p class="catalog-empty" role="alert">${error.message === "404" ?
      "작품 항목을 찾을 수 없습니다." : "카탈로그를 불러오지 못했습니다."}
      <a href="/?view=catalog">카탈로그 열기</a></p>`;
  }
}

view.addEventListener("submit", event => {
  if (event.target.id !== "catalog-filter") return;
  event.preventDefault();
  const form = new FormData(event.target);
  const target = url(new URL(location.href).searchParams, {
    q: form.get("q").trim(), institution: form.get("institution"), page: null,
  });
  window.history.pushState({}, "", target);
  window.dispatchEvent(new PopStateEvent("popstate"));
});

view.addEventListener("error", event => {
  if (!event.target.matches("img.catalog-thumb, img.catalog-painting")) return;
  const template = document.createElement("template");
  template.innerHTML = placeholder();
  (event.target.closest(".artwork-frame") || event.target).replaceWith(template.content);
}, true);

const canLightArtwork = matchMedia("(hover: hover) and (prefers-reduced-motion: no-preference)");
view.addEventListener("pointermove", event => {
  if (!canLightArtwork.matches || document.body.classList.contains("reduced-ui")) return;
  const frame = event.target.closest(".artwork-frame");
  if (!frame) return;
  const {left, top, width, height} = frame.getBoundingClientRect();
  frame.style.setProperty("--light-x", `${100 * (event.clientX - left) / width}%`);
  frame.style.setProperty("--light-y", `${100 * (event.clientY - top) / height}%`);
});
