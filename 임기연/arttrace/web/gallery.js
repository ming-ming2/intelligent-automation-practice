import {lookupWork, works} from "./catalog.js";

export function createGallery(view, onSelect) {
  const stage = view.querySelector("#gallery-stage");
  const canvas = view.querySelector("#gallery-canvas");
  const motionButton = document.querySelector("#motion-toggle");
  const preference = window.matchMedia("(prefers-reduced-motion: reduce)");
  let index = 0;
  let visible = false;
  let scene = null;
  let loading = false;
  let failed = false;
  let pointer = null;
  let manualReduction = false;
  try { manualReduction = localStorage.getItem("arttrace-motion") === "off"; } catch {}

  const reduced = () => preference.matches || manualReduction;

  function select(next, announce = true) {
    const resolved = (next % works.length + works.length) % works.length;
    const changed = resolved !== index;
    index = resolved;
    const work = works[index];
    view.querySelector("#gallery-title").textContent = work.title;
    view.querySelector("#gallery-institution").textContent = work.institution;
    view.querySelector("#gallery-artist").textContent = `${work.artist} · ${work.date}`;
    view.querySelector("#gallery-source").href = work.source;
    view.querySelector("#gallery-position").firstChild.textContent = String(index + 1).padStart(2, "0") + " ";
    for (const img of view.querySelectorAll("[data-frame]")) {
      const position = works.findIndex((item) => item.id === img.dataset.frame);
      img.classList.toggle("is-center", position === index);
      img.classList.toggle("is-left", position < index);
      img.classList.toggle("is-right", position > index);
    }
    for (const item of view.querySelectorAll('[data-action="gallery-select"]')) {
      item.setAttribute("aria-pressed", String(item.dataset.key === work.id));
    }
    if (scene && changed) scene.select(index, announce && !reduced());
    if (announce) onSelect(work.id);
  }

  function fallBack() {
    scene?.dispose();
    scene = null;
    failed = true;
    stage.classList.remove("has-renderer");
    stage.dataset.renderer = "static";
  }

  async function enableRendering() {
    if (!visible || reduced() || loading || scene || failed || document.hidden) return;
    let renderer;
    loading = true;
    try {
      const {mountScene} = await import("./gallery-scene.js");
      if (!visible || reduced()) return;
      renderer = await mountScene(canvas, works, fallBack);
      if (!visible || reduced()) {
        renderer.dispose();
        return;
      }
      scene = renderer;
      scene.select(index, false);
      scene.show(!document.hidden);
      if (scene !== renderer) return;
      stage.classList.add("has-renderer");
      stage.dataset.renderer = scene.backend;
    } catch {
      renderer?.dispose();
      fallBack();
    } finally { loading = false; }
  }

  function applyMotion() {
    const disabled = reduced();
    motionButton.setAttribute("aria-pressed", String(disabled));
    motionButton.disabled = preference.matches;
    motionButton.textContent = preference.matches ? "모션 줄임" : disabled ? "모션 켜기" : "모션 끄기";
    stage.classList.toggle("static-motion", disabled);
    document.body.classList.toggle("reduced-ui", disabled);
    if (disabled) {
      scene?.show(false);
      stage.classList.remove("has-renderer");
      stage.dataset.renderer = "static";
    } else if (scene && visible) {
      scene.select(index, false);
      scene.show(!document.hidden);
      if (!scene) return;
      stage.classList.add("has-renderer");
      stage.dataset.renderer = scene.backend;
    } else {
      enableRendering();
    }
  }

  preference.addEventListener("change", applyMotion);
  motionButton.addEventListener("click", () => {
    manualReduction = !manualReduction;
    try { localStorage.setItem("arttrace-motion", manualReduction ? "off" : "on"); } catch {}
    applyMotion();
  });
  document.addEventListener("visibilitychange", () => {
    scene?.show(visible && !reduced() && !document.hidden);
    enableRendering();
  });

  stage.addEventListener("keydown", (event) => {
    if (event.target !== stage || !["ArrowLeft", "ArrowRight"].includes(event.key)) return;
    event.preventDefault();
    select(index + (event.key === "ArrowRight" ? 1 : -1));
  });
  stage.addEventListener("pointerdown", (event) => {
    if (!event.isPrimary || event.button !== 0 || event.target.closest("button")) return;
    pointer = {x: event.clientX, y: event.clientY, id: event.pointerId};
    stage.setPointerCapture(event.pointerId);
  });
  stage.addEventListener("pointercancel", () => { pointer = null; });
  stage.addEventListener("pointerup", (event) => {
    if (!pointer || pointer.id !== event.pointerId) return;
    const dx = event.clientX - pointer.x;
    const dy = event.clientY - pointer.y;
    pointer = null;
    if (Math.abs(dx) >= 32 && Math.abs(dx) > Math.abs(dy) * 1.25) {
      select(index + (dx < 0 ? 1 : -1));
    } else if (Math.abs(dx) + Math.abs(dy) < 12 && !reduced()) {
      const chosen = scene?.pick(event.clientX, event.clientY);
      if (Number.isInteger(chosen)) select(chosen);
      else if (!scene) {
        const layer = document.elementFromPoint(event.clientX, event.clientY)?.closest("[data-frame]");
        if (layer) select(works.findIndex((item) => item.id === layer.dataset.frame));
      }
    }
  });
  applyMotion();
  return {
    show(id) {
      visible = true;
      select(Math.max(0, works.indexOf(lookupWork(id))), false);
      applyMotion();
    },
    hide() {
      visible = false;
      scene?.show(false);
    },
    move(delta) { select(index + delta); },
    choose(id) { if (lookupWork(id)) select(works.indexOf(lookupWork(id))); },
    active() { return works[index]; },
    motionReduced: reduced,
  };
}
