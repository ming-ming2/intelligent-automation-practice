import {lookupWork} from "./catalog.js";

const $ = selector => document.querySelector(selector);
const make = (tag, value, className) => {
  const node = document.createElement(tag);
  if (value != null) node.textContent = value;
  if (className) node.className = className;
  return node;
};

function locationTitle() {
  const selected = $(".rail-nav [aria-current]");
  const locationLabel = $("#location-title");
  const inCase = !$("#workspace").hidden;
  locationLabel.textContent = inCase
    ? $(".work-title")?.textContent || "조사 상세" : selected?.textContent.trim() || "Investigations";
  locationLabel.lang = inCase ? $(".work-title")?.lang || "ko" : "en";
}
const locationWatch = new MutationObserver(locationTitle);
locationWatch.observe($(".rail-nav"), {subtree:true, attributes:true, attributeFilter:["aria-current"]});
locationWatch.observe($("#workspace"), {childList:true, attributes:true, attributeFilter:["hidden"]});

const jump = $("#jump-dialog");
const query = $("#jump-query");
const menuAliases = {investigations:"조사 현황", catalog:"작품 카탈로그 작품 열람", sources:"자료 검색 장부 검색"};
const menus = Array.from($(".rail-nav").children, a => ({
  title:a.textContent.trim(), url:a.href, type:"메뉴", lang:a.lang, alias:menuAliases[a.dataset.viewLink],
}));
let targets = menus;
let loadMessage = "";
let searchGeneration = 0;
function showMatches() {
  const term = query.value.toLocaleLowerCase().trim();
  const matches = targets.filter(t => [t.title,t.id,t.artist,t.alias].some(v => v?.toLocaleLowerCase().includes(term))).slice(0,18);
  const list = $("#jump-results");
  list.replaceChildren(...matches.map(t => {
    const a = make("a");
    a.href = t.url;
    const title = make("span", t.title);
    if (t.lang) title.lang = t.lang;
    a.append(title, make("small", t.type));
    return a;
  }));
  if (!matches.length) list.append(make("p","검색 결과가 없습니다."));
  if (loadMessage) list.append(make("p",loadMessage));
}
async function openJump() {
  if (document.querySelector("dialog[open]")) return;
  const generation = ++searchGeneration;
  query.value = "";
  targets = menus;
  loadMessage = "";
  showMatches();
  jump.showModal();
  query.focus();
  try {
    const res = await fetch("/api/cases");
    if (!res.ok) throw Error();
    const rows = await res.json();
    if (generation !== searchGeneration) return;
    targets = menus.concat(rows.map(({intake,case_id}) => ({
      title:lookupWork(intake.catalog_id)?.title || intake.title || intake.stock || "작품 정보 확인 중",
      id:case_id,artist:intake.artist,type:"조사",url:"/?case="+encodeURIComponent(case_id),
    })));
  } catch {
    if (generation === searchGeneration) loadMessage = "저장된 조사를 불러올 수 없습니다.";
  }
  showMatches();
}
$("#jump-open").addEventListener("click",openJump);
$("#jump-close").addEventListener("click",() => jump.close());
query.addEventListener("input",showMatches);
jump.addEventListener("keydown", e => {
  const links = [...$("#jump-results").querySelectorAll("a")];
  if (!links.length) return;
  const at = links.indexOf(document.activeElement);
  if (e.key === "ArrowDown" || e.key === "ArrowUp") {
    e.preventDefault();
    links[e.key === "ArrowDown" ? (at+1)%links.length : (at<=0 ? links.length-1 : at-1)].focus();
  } else if (e.key === "Enter" && e.target === query) {e.preventDefault();links[0].click();}
});
document.addEventListener("keydown",e => {
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
    e.preventDefault();
    if (jump.open) jump.close(); else openJump();
  }
});

const ledgerForm = $("#ledger-search");
const results = $("#ledger-results");
let requestNo = 0;
function ledgerHit(row) {
  const details = make("details",null,"ledger-hit");
  const summary = make("summary",row.title || "제목 미기재");
  summary.append(make("small","　"+row.record_id+" · "+(row.artist || "작가 미기재")));
  const dl = make("dl");
  for (const [label,value] of [["장부 위치",row.book+"권 "+row.page+"쪽 "+row.row+"행"],["재고 번호",row.stock],["거래 표기",row.transaction],["재료",row.material],["치수",row.dimensions]]) {
    if (!value) continue;
    const item = make("div");item.append(make("dt",label),make("dd",value));dl.append(item);
  }
  details.append(summary,dl);
  const actions = make("div", null, "ledger-actions");
  if (row.archive_url) {
    const a = make("a","Getty 원본 열기 ↗"); a.href=row.archive_url;a.target="_blank";a.rel="noopener noreferrer";actions.append(a);
  }
  const start = make("button","이 기록으로 조사","action-button primary");
  start.type="button";
  start.dataset.action = "ledger-intake";
  for (const name of ["title","artist","stock"]) start.dataset[name] = row[name] || "";
  actions.append(start);
  details.append(actions);
  return details;
}
ledgerForm.addEventListener("submit",async e => {
  e.preventDefault();
  const generation = ++requestNo;
  const data = new URLSearchParams(new FormData(ledgerForm));
  if (!data.get("q").trim()) {results.replaceChildren(make("p","검색어를 입력하세요."));return;}
  results.replaceChildren(make("p","장부 검색 중…"));
  try {
    const res = await fetch("/api/ledger?"+data);
    if (!res.ok) throw Error();
    const {rows,more} = await res.json();
    if (generation !== requestNo) return;
    results.replaceChildren(make("p",more ? "상위 25건 · 검색어를 더 입력해 범위를 좁힐 수 있습니다." :
      rows.length ? "검색 결과 "+rows.length+"건" : "일치하는 장부 기록이 없습니다."),...rows.map(ledgerHit));
  } catch {
    if (generation === requestNo) results.replaceChildren(make("p","장부를 불러올 수 없습니다. 다시 검색하세요."));
  }
});
$(".registry-example").addEventListener("click",() => {
  ledgerForm.elements.field.value="title"; ledgerForm.elements.q.value="The Coming Storm";ledgerForm.requestSubmit();
});
