const radians = Math.PI / 180;
const normalize = (value) => value.normalize("NFKD").replace(/\p{M}/gu, "").toLowerCase().trim().replace(/\s+/g, " ");
let geographyRequest;

function loadGeography() {
  if (!geographyRequest) {
    geographyRequest = fetch("/atlas-geography.json").then((response) => {
      if (!response.ok) throw new Error();
      return response.json();
    }).catch((error) => {
      geographyRequest = null;
      throw error;
    });
  }
  return geographyRequest;
}

export function locate(value, cities) {
  if (!value || /[;?/]/.test(value)) return null;
  const parts = normalize(value).split(",").map((part) => part.trim());
  for (const count of [3, 2]) {
    if (parts.length < count) continue;
    const key = parts.slice(-count).join(", ");
    if (Object.hasOwn(cities, key)) return cities[key];
  }
  return null;
}

export function placesFor(raw, cities) {
  const places = [];
  function add(role, kind, personField, fields) {
    const field = fields.find((key) => raw[key]?.trim());
    if (!field) return;
    places.push({role, kind, person: raw[personField] || "", field, address: raw[field], city: locate(raw[field], cities)});
  }
  for (let i = 1; i <= 3; i++) add("판매자", "seller", "Seller Name " + i, ["Sell Auth Loc " + i, "Seller Loc " + i]);
  for (let i = 1; i <= 2; i++) add("구매자", "buyer", "Buyer Name " + i, ["Buy Auth Addr " + i, "Buyer Loc " + i]);
  add("위탁자", "consignor", "Consign. Name", ["Consign. Loc."]);
  add("소장처", "collection", "Present Loc Inst", ["Present Loc Geog"]);
  return places;
}

function vector(lon, lat) {
  const r = Math.cos(lat * radians);
  return [r * Math.cos(lon * radians), r * Math.sin(lon * radians), Math.sin(lat * radians)];
}

function centerFor(places) {
  const sum = [0, 0, 0];
  const cities = new Map(places.filter((p) => p.city).map((p) => [p.city[0] + p.city[1], p.city]));
  if (!cities.size) return [-32, 42];
  for (const [, lon, lat] of cities.values()) {
    vector(lon, lat).forEach((n, i) => { sum[i] += n; });
  }
  return [Math.atan2(sum[1], sum[0]) / radians, Math.atan2(sum[2], Math.hypot(sum[0], sum[1])) / radians];
}

function landVectors(land) {
  const result = [];
  for (const [latitude, count, ...runs] of land) {
    for (let index = 0; index < runs.length; index += 2) {
      for (let n = runs[index]; n <= runs[index + 1]; n++) result.push(vector(n * 360 / count - 180, latitude));
    }
  }
  return result;
}

function globe(canvas, land, select, reduceMotion) {
  const ctx = canvas.getContext("2d");
  if (!ctx) return { update() {}, focus() {}, reset() {}, destroy() {} };
  let places = [], selected = -1, sold = false, origin = [-32, 42], camera = [...origin];
  let positions = [], animation = 0, routeProgress = 1, drag = null;
  function draw() {
    const {width, height} = canvas.getBoundingClientRect();
    if (!width || !height) return;
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    if (canvas.width !== Math.round(width * dpr) || canvas.height !== Math.round(height * dpr)) {
      canvas.width = Math.round(width * dpr);
      canvas.height = Math.round(height * dpr);
    }
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, width, height);
    const cx = width * .5, cy = height * .51, r = Math.min(height * .435, width * .414);
    const [lon, lat] = camera.map((n) => n * radians);
    const c = Math.cos(lon), s = Math.sin(lon), h = Math.cos(lat), v = Math.sin(lat);
    function project([x,y,z], lift = 1) {
      const along = c*x+s*y;
      return [cx+r*lift*(c*y-s*x), cy-r*lift*(h*z-v*along), h*along+v*z];
    }
    function stroke(points, color, weight) {
      ctx.strokeStyle=color; ctx.lineWidth=weight; ctx.beginPath();
      let visible=false;
      for (const [x,y,z] of points) {
        if (z < 0) { visible=false; continue; }
        if (visible) ctx.lineTo(x,y); else ctx.moveTo(x,y);
        visible=true;
      }
      ctx.stroke();
    }
    const fill = ctx.createRadialGradient(cx-r*.35,cy-r*.45,r*.06,cx,cy,r);
    fill.addColorStop(0,"#344844"); fill.addColorStop(.72,"#263b38"); fill.addColorStop(1,"#182e2d");
    ctx.beginPath(); ctx.arc(cx,cy,r,0,2*Math.PI); ctx.fillStyle=fill; ctx.fill();
    ctx.strokeStyle="#638078"; ctx.lineWidth=.8; ctx.stroke();
    for (let meridian=-180; meridian<180; meridian+=30) {
      const path=[]; for(let a=-90;a<=90;a+=3) path.push(project(vector(meridian,a)));
      stroke(path,"#3d5550",.65);
    }
    for (let parallel=-60;parallel<=60;parallel+=30) {
      const path=[]; for(let a=-180;a<=180;a+=3) path.push(project(vector(a,parallel)));
      stroke(path,"#3d5550",.65);
    }
    ctx.fillStyle="#9eaea0";
    for (const point of land) {
      const [x,y,z]=project(point);
      if(z<0) continue;
      const size=Math.max(1.1,r*.0078);
      ctx.fillRect(x,y,size*Math.max(.28,z),size);
    }
    const sellers=places.filter((p)=>p.kind==="seller"), buyers=places.filter((p)=>p.kind==="buyer");
    if(sold && sellers.length===1 && buyers.length===1 && sellers[0].city && buyers[0].city) {
      const a=vector(...sellers[0].city.slice(1)), b=vector(...buyers[0].city.slice(1));
      const angle=Math.acos(Math.min(1,Math.max(-1,a.reduce((total,n,i)=>total+n*b[i],0))));
      if(angle>.001 && angle<Math.PI-.001) {
        const path=[];
        for(let i=0;i<=Math.round(80*routeProgress);i++) {
          const t=i/80, left=Math.sin((1-t)*angle)/Math.sin(angle), right=Math.sin(t*angle)/Math.sin(angle);
          path.push(project(a.map((n,j)=>n*left+b[j]*right),1+.12*Math.sin(Math.PI*t)));
        }
        stroke(path,"#f1af69",2);
      }
    }
    positions = places.map((p)=>p.city ? project(vector(...p.city.slice(1))) : null);
    const unique=new Map();
    for(let i=0;i<places.length;i++) if(places[i].city && positions[i][2]>=0) unique.set(places[i].city.join("|"),i);
    if(places[selected]?.city && positions[selected][2]>=0) unique.set(places[selected].city.join("|"),selected);
    for(const i of unique.values()) {
      const [x,y]=positions[i], active=i===selected;
      ctx.strokeStyle=active?"#fee0ac":"#ceae78"; ctx.lineWidth=1;
      ctx.beginPath(); ctx.arc(x,y,active?8:5,0,Math.PI*2); ctx.stroke();
      ctx.fillStyle="#ffd6a0"; ctx.beginPath(); ctx.arc(x,y,2.6,0,Math.PI*2); ctx.fill();
      if(active || unique.size<=2) {
        const name=places[i].city[0].replace(/\s+/g," ");
        ctx.font="600 12px system-ui";
        const length=ctx.measureText(name).width;
        const tx=Math.max(3,Math.min(width-length-10,x+11));
        const ty=Math.max(18,Math.min(height-4,y-(active?10:3)));
        ctx.fillStyle="#182c29";ctx.fillRect(tx-3,ty-13,length+8,17);ctx.fillStyle="#fff0d7";ctx.fillText(name,tx,ty);
      }
    }
  }
  function move(target, trace=false) {
    cancelAnimationFrame(animation);
    if(reduceMotion()) { camera=target;routeProgress=1;draw();return; }
    const start=[...camera], delta=((target[0]-start[0]+540)%360)-180;
    const begin=performance.now();
    function frame(now) {
      const fraction=Math.min(1,(now-begin)/620), t=1-Math.pow(1-fraction,3);
      camera=[start[0]+delta*t,start[1]+(target[1]-start[1])*t];
      routeProgress=trace ? fraction : 1; draw();
      if(fraction<1)animation=requestAnimationFrame(frame);
    }
    animation=requestAnimationFrame(frame);
  }
  canvas.onpointerdown=(event)=>{
    if(event.button!==0)return;
    cancelAnimationFrame(animation);routeProgress=1;
    drag={x:event.clientX,y:event.clientY,camera:[...camera],moved:false};canvas.setPointerCapture(event.pointerId);
  };
  canvas.onpointermove=(event)=>{
    if(!drag)return;
    const dx=event.clientX-drag.x,dy=event.clientY-drag.y;
    if(Math.hypot(dx,dy)>3)drag.moved=true;
    if(!drag.moved)return;
    camera=[drag.camera[0]-dx*.48,Math.max(-88,Math.min(88,drag.camera[1]+dy*.48))]; draw();
  };
  canvas.onpointerup=(event)=>{
    if(drag && !drag.moved) {
      const box=canvas.getBoundingClientRect();
      const index=positions.findIndex((p)=>p && p[2]>=0 && Math.hypot(p[0]+box.left-event.clientX,p[1]+box.top-event.clientY)<13);
      if(index>=0)select(index);
    }
    drag=null;
  };
  canvas.onpointercancel=()=>{drag=null;};
  canvas.onkeydown=(event)=>{
    if(!["ArrowLeft","ArrowRight","ArrowUp","ArrowDown"].includes(event.key))return;
    event.preventDefault();
    const dx={ArrowLeft:-15,ArrowRight:15}[event.key]||0,dy={ArrowUp:12,ArrowDown:-12}[event.key]||0;
    move([camera[0]+dx,Math.max(-88,Math.min(88,camera[1]+dy))]);
  };
  const resize=new ResizeObserver(draw);resize.observe(canvas);
  return {
    update(entries,isSold){places=entries; selected=places.findIndex((p)=>p.city);sold=isSold;origin=centerFor(places);move(origin,true);},
    focus(i){selected=i;const place=places[i];if(place?.city)move(place.city.slice(1));else draw();},
    reset(){move(origin,true);},
    destroy(){cancelAnimationFrame(animation);resize.disconnect();},
  };
}
let vectors;
class EvidenceAtlas extends HTMLElement {
  disconnectedCallback() {
    this.dispose?.();
  }
}
customElements.define("evidence-atlas", EvidenceAtlas);

export async function mountAtlas(host, current, {safe, recordButton, reduceMotion, onRecordChange}) {
  const groups = current.selected ? current.groups.filter((g)=>g.id===current.selected)
    : (current.groups || []).filter((g)=>g.status!=="SEPARATE");
  const keys = groups.flatMap((g)=>g.members).sort((a,b)=>
    (current.events[a]?.date || "9999").localeCompare(current.events[b]?.date || "9999") || a.localeCompare(b));
  if (!keys.length) {
    host.innerHTML='<p class="empty">지도를 열려면 작품과 연결된 장부 기록이 필요합니다.</p>';
    return;
  }
  host.innerHTML=`<div class="atlas-header"><div><h2>장부의 지명</h2><p>거래 당사자와 소장처의 주소를 기록별로 확인합니다.</p></div>
    <label>장부 기록<select class="atlas-record">${keys.map((k)=>`<option value="${safe(k)}">${safe(current.records[k].record_id)} · ${safe(current.events[k]?.date || "날짜 미상")}${groups.length > 1 ? " · " + safe(current.records[k].title) : ""}</option>`).join("")}</select></label></div>
    <div class="atlas-map"><canvas tabindex="0" role="img" aria-label="회전 가능한 지구본. 방향키로 회전할 수 있습니다. 아래 목록에서 도시를 선택하세요."></canvas>
    <button type="button" class="atlas-home" title="이 기록의 도시를 한눈에 보기">시점 복원</button>
    <span class="atlas-carto"><a href="https://www.naturalearthdata.com/" target="_blank" rel="noopener noreferrer">Natural Earth</a> · 도시 단위</span></div>
    <div class="atlas-details" aria-live="polite"></div>`;
  const detail=host.querySelector(".atlas-details"), selector=host.querySelector("select");
  const byKey=new Map();
  let places=[], groupKey="", request=0, selected=-1, model=null;
  const controller=new AbortController();
  host.dispose=()=>{controller.abort();model?.destroy();};
  let geography;
  function select(i) {
    selected=i;model?.focus(i);
    for(const button of detail.querySelectorAll("[data-place]")) {
      button.setAttribute("aria-pressed",String(Number(button.dataset.place)===i));
    }
  }
  function showDetails(raw) {
    const sellers = places.filter((place) => place.kind === "seller");
    const buyers = places.filter((place) => place.kind === "buyer");
    const traced = normalize(raw.Transaction || "") === "sold" && sellers.length === 1 && buyers.length === 1
      && sellers[0].city && buyers[0].city && sellers[0].city.join("|") !== buyers[0].city.join("|");
    const distinct=new Set(places.filter((p)=>p.city).map((p)=>p.city.join("|"))).size;
    detail.innerHTML=`<div class="atlas-legend"><b>도시 ${distinct}곳</b><span>${traced && distinct>1 ? "금색 선은 한 판매 기록에 기재된 거래 당사자의 주소를 연결합니다." : "도시가 확인된 주소를 지도에 표시합니다."}</span></div>
      <div class="atlas-evidence">${places.map((place,i)=>`<div class="atlas-place">
        <div class="atlas-role">${safe(place.role)}</div>
        <div><strong>${safe(place.person || place.city?.[0] || place.address)}</strong><span>${safe(place.address)}</span>
          <small lang="en">${safe(place.field)}</small></div>
        ${place.city ? `<button type="button" data-place="${i}" aria-pressed="${i===selected}" aria-label="${safe(place.role)} 도시 ${safe(place.city[0])} 보기">${safe(place.city[0])}</button>` : '<span class="atlas-unknown">좌표 미확인</span>'}
      </div>`).join("") || '<p class="empty">이 기록에는 판매자·구매자·위탁자·소장처의 주소가 없습니다.</p>'}</div>
      <div class="atlas-source">${recordButton(groupKey,"장부 원본 필드 보기")}</div>`;
  }
  async function load(key) {
    const token=++request;
    groupKey=key; selected=-1;places=[];
    onRecordChange(key);
    model?.update([],false);
    detail.innerHTML='<p class="empty" role="status">장부의 주소를 확인하는 중입니다.</p>';
    try {
      if(!byKey.has(key)) {
        const response=await fetch(`/api/cases/${encodeURIComponent(current.case_id)}/records/${encodeURIComponent(key)}`,{signal:controller.signal});
        if(!response.ok)throw new Error();
        byKey.set(key,(await response.json()).raw);
      }
      if(!host.isConnected || token!==request)return;
      const raw=byKey.get(key);
      places=placesFor(raw,geography.cities);
      selected=places.findIndex((p)=>p.city);
      model.update(places,normalize(raw.Transaction || "")==="sold");
      showDetails(raw);
    } catch {
      if(!host.isConnected || token!==request)return;
      detail.innerHTML='<p class="empty" role="status">장부를 불러오지 못했습니다. <button type="button" data-atlas-retry>다시 시도</button></p>';
    }
  }
  async function start() {
    try {
      geography=await loadGeography();
      if(!host.isConnected)return;
      vectors ??= landVectors(geography.land);
      model=globe(host.querySelector("canvas"),vectors,select,reduceMotion);
      await load(selector.value);
    } catch {
      if(host.isConnected)detail.innerHTML='<p class="empty" role="status">지도 자료를 불러오지 못했습니다. <button type="button" data-atlas-retry>다시 시도</button></p>';
    }
  }
  selector.onchange=()=>{if(model)load(selector.value);};
  host.querySelector(".atlas-home").onclick=()=>model?.reset();
  detail.onclick=(event)=>{
    const button=event.target.closest("button");
    if(button?.hasAttribute("data-place")) select(Number(button.dataset.place));
    if(button?.hasAttribute("data-atlas-retry")) model ? load(selector.value) : start();
  };
  await start();
}
