// Библиотека готовых кадров, миниатюры и передача работы в редактор
import { $, esc, on, fmt, reduceMotion } from "../../core/dom.js";
import { icon } from "../../core/icons.js";
import { store } from "../../core/store.js";
import { get, post, postRaw } from "../../core/api.js";
import { toast, setMsg, confirmDialog } from "../../core/feedback.js";
import * as ED from "./editor.js";

const W = 240, H = 135;
const slotInfo = (slot) => store.server.slots?.[String(slot)] || null;
const connected = () => !!(store.status || store.server).connected;
const framesText = (count) => `${count} ${fmt.plural(count, "кадр", "кадра", "кадров")}`;

export function createMediaLibrary(state, { editor, upload }) {
  let v = state;
  // библиотека: свои видео, готовые для слота (studio/library.py)
  // Все, что заливаешь, сервис кладет сюда сам; «В библиотеку» сохраняет без заливки. Переключиться - одна заливка
  const libCache = new Map();          // id → массив ImageData (последние три - для оживших миниатюр и редактора)

  function loopText(ms) { return `${(ms / 1000).toFixed(ms < 10000 ? 1 : 0).replace(".", ",")} с`; }

  async function loadLib() {
    const cur = v;
    try { const r = await get("/api/library"); if (v !== cur) return; v.lib.items = r.items; v.lib.limit = r.limit; v.lib.err = ""; }
    catch (e) { if (v !== cur) return; v.lib.err = e.message; }
    renderLib();
  }

  function renderLib() {
    const body = $("#libBody", v.root); if (!body) return;
    const L = v.lib, inSlot = slotInfo(2)?.lib, inSlot1 = slotInfo(1)?.lib;
    $("#libNote", v.root).textContent = L.items?.length ? `${L.items.length} из ${L.limit} · хранятся в Studio, не в клавиатуре` : "";
    if (L.err && !L.items) {
      body.innerHTML = `<div class="row wrap"><span class="msg err">Библиотека не открылась: ${esc(L.err)}</span><button class="btn small" data-a="lib-retry">${icon("refresh")}Ещё раз</button></div>`;
      return;
    }
    if (!L.items) { body.innerHTML = `<div class="lib-row">${"<div class='lib-card skel'></div>".repeat(3)}</div>`; return; }
    if (!L.items.length) {
      body.innerHTML = `<p class="note lib-empty">${icon("screen")}Пока пусто. Сюда само попадает всё, что заливаешь в клавиатуру, и то, что сохранишь кнопкой «В библиотеку» в «Правке». Потом между видео можно переключаться в один щелчок — без повторной правки.</p>`;
      return;
    }
    const busy = upload.state().busy || v.job?.status === "running";
    body.innerHTML = `<div class="lib-row" role="list">${L.items.map((m) => {
      const here = m.id === inSlot || m.id === inSlot1;
      const name = L.renaming === m.id
        ? `<input class="input lib-rename" value="${esc(m.name)}" maxlength="60" aria-label="Новое название" data-libname="${m.id}">`
        : `<b class="lib-name" title="${esc(m.name)}">${esc(m.name)}</b>`;
      return `<article class="lib-card${here ? " here" : ""}" role="listitem" data-lib="${m.id}">
        <div class="lib-th"><img src="${esc(m.thumb)}" alt="" loading="lazy"><canvas width="${W}" height="${H}" aria-hidden="true"></canvas>
          ${here ? `<span class="tag ok">в слоте ${m.id === inSlot ? 2 : 1}</span>` : ""}${m.frames > 1 ? `<span class="lib-len">${loopText(m.loop_ms)}</span>` : ""}</div>
        ${name}<small class="muted">${m.frames > 1 ? framesText(m.frames) : "картинка"} · ${fmt.dateTime(m.created)}</small>
        <div class="row lib-act">
          <button class="btn small ${here ? "" : "primary"}" data-libup="${m.id}" ${busy ? "aria-disabled=\"true\"" : ""}>${icon("upload")}${here ? "Залить снова" : "На клавиатуру"}</button>
          <button class="btn small quiet icon" data-libedit="${m.id}" aria-label="Открыть «${esc(m.name)}» в редакторе" data-tip="Править">${icon("edit")}</button>
          <button class="btn small quiet icon" data-libren="${m.id}" aria-label="Переименовать «${esc(m.name)}»" data-tip="Переименовать">${icon("text")}</button>
          <button class="btn small quiet icon" data-libdel="${m.id}" aria-label="Удалить «${esc(m.name)}» из библиотеки" data-tip="Удалить">${icon("trash")}</button>
        </div></article>`;
    }).join("")}</div>`;
    const inp = $(".lib-rename", body); if (inp) { inp.focus(); inp.select(); }
  }

  async function libFrames(m) {
    if (libCache.has(m.id)) return libCache.get(m.id);
    const r = await fetch(`/api/library/${m.id}/frames.bin`);
    if (!r.ok) throw new Error("видео в библиотеке не читается — удали его и сохрани заново");
    const buf = await r.arrayBuffer(), out = [];
    for (let i = 0; i < m.frames; i++) {
      const dv = new DataView(buf, i * W * H * 2, W * H * 2), id = new ImageData(W, H), d = id.data;
      for (let q = 0; q < W * H; q++) {
        const c = dv.getUint16(q * 2, true), r5 = c >> 11, g6 = (c >> 5) & 63, b5 = c & 31;
        d[q * 4] = (r5 << 3) | (r5 >> 2); d[q * 4 + 1] = (g6 << 2) | (g6 >> 4); d[q * 4 + 2] = (b5 << 3) | (b5 >> 2); d[q * 4 + 3] = 255;
      }
      out.push(id);
    }
    libCache.set(m.id, out);
    if (libCache.size > 3) libCache.delete(libCache.keys().next().value);
    return out;
  }

  // миниатюра оживает при наведении: кадры с настоящими задержками
  async function libHover(card) {
    const m = v.lib.items?.find((x) => x.id === card.dataset.lib);
    if (!m || m.frames < 2 || reduceMotion()) return;
    libHoverStop();
    const h = v.lib.hover = { card, raf: 0 };
    let frames; try { frames = await libFrames(m); } catch { return; }
    if (v?.lib.hover !== h) return;
    const cv = $("canvas", card), g = cv.getContext("2d");
    card.classList.add("playing");
    let i = 0, next = 0;
    const tick = (now) => {
      if (v?.lib.hover !== h) return;
      h.raf = requestAnimationFrame(tick);
      if (now < next) return;
      g.putImageData(frames[i], 0, 0); next = now + m.delays[i]; i = (i + 1) % frames.length;
    };
    h.raf = requestAnimationFrame(tick);
  }
  function libHoverStop() {
    const h = v?.lib.hover; if (!h) return;
    cancelAnimationFrame(h.raf); h.card.classList.remove("playing"); v.lib.hover = null;
  }

  // источник редактора из кадров библиотеки: правь поверх (текст, рисунок, цвет) и заливай заново
  async function libEdit(id) {
    if (!(await editor.confirmReplace())) return;
    const m = v.lib.items.find((x) => x.id === id), msg = $("#libMsg", v.root);
    try {
      const frames = await libFrames(m);
      let src;
      if (frames.length === 1) {
        const cv = document.createElement("canvas"); cv.width = W; cv.height = H; cv.getContext("2d").putImageData(frames[0], 0, 0);
        src = await ED.fromCanvas(cv, m.name);
      } else {
        const durs = m.delays.map((d) => d / 1000), starts = []; let t = 0;
        for (const d of durs) { starts.push(t); t += d; }
        const cache = new Map(), n = frames.length;
        src = { kind: "anim", name: m.name, size: 0, w: W, h: H, duration: t, frames: n, starts, durs,
          frameAt(at) {
            const x = ((at % t) + t) % t; let i = starts.findIndex((s0, j) => x < s0 + durs[j]); if (i < 0) i = n - 1;
            if (!cache.has(i)) cache.set(i, createImageBitmap(frames[i]));
            return cache.get(i);
          },
          close() { cache.forEach((p) => p.then((b) => b.close(), () => {})); cache.clear(); } };
      }
      editor.setSource(src, "library");
      setMsg(msg, `«${m.name}» открыто в редакторе — правь и заливай`, "ok");
      $(".s-studio", v.root)?.scrollIntoView({ behavior: reduceMotion() ? "auto" : "smooth", block: "start" });
    } catch (e) { setMsg(msg, e.message, "err"); }
  }

  async function libUpload(id) {
    const m = v.lib.items.find((x) => x.id === id), msg = $("#libMsg", v.root), s = upload.state();
    if (s.busy || v.job?.status === "running") { setMsg(msg, "Сейчас идёт другая запись — дождись её конца.", "err"); return; }
    if (!connected()) { setMsg(msg, "Клавиатура не подключена: подключи кабель, ползунок в центр.", "err"); return; }
    const slot = v.slot, cur = v;
    if (!slotInfo(slot)) {
      const ok = await confirmDialog({
        title: `Залить поверх слота ${slot}?`, danger: true, confirm: "Залить",
        body: slot === 1 ? "В слоте 1 сейчас заводская анимация. Заливка сотрёт её, а вернуть её нечем."
          : "В слоте сейчас то, что залито не из Lunacy Studio. Заливка сотрёт его, и вернуть прежнее будет нечем.",
      });
      if (!ok || v !== cur) return;
    }
    v.waitSince = Date.now() / 1000; setMsg(msg, "", "");
    try {
      await post("/api/library/upload", { id, slot });
      if (v !== cur) return;
      v.job = { name: `Заливка «${m.name}» в слот ${slot}`, status: "running", progress: 0, total: 0, started: Date.now() / 1000 };
      upload.progress(v.job); setMsg(msg, `Заливаю «${m.name}» в слот ${slot}…`, "");
    } catch (e) { if (v !== cur) return; v.waitSince = 0; setMsg(msg, e.message, "err"); }
    upload.render(); renderLib();
  }

  async function libSave() {
    const msg = $("#upMsg", v.root), btn = $("#libSave", v.root);
    if (!v.src) { setMsg(msg, "Сначала открой видео, узор или рисунок.", "err"); return; }
    btn.classList.add("busy");
    try {
      const frames = await editor.ensureAll();
      const r = await postRaw("/api/library/save", new Blob(frames.map((f) => f.bytes)), {
        "X-Delays": frames.map((f) => f.delay).join(","), "X-Filename": encodeURIComponent(v.src.name), "X-Source": v.origin || "file",
      });
      toast(r.message, { sub: "Переключиться на него — кнопка «На клавиатуру» в «Моих видео»" });
      if (v) v.cleanKey = editor.workKey();
      await loadLib();
    } catch (e) { setMsg(msg, e.message, "err"); }
    btn?.classList.remove("busy");
  }

  async function libRename(id, name) {
    const msg = $("#libMsg", v.root), m = v.lib.items.find((x) => x.id === id);
    v.lib.renaming = null;
    if (!name.trim() || name.trim() === m.name) { renderLib(); return; }
    try { const r = await post("/api/library/rename", { id, name: name.trim() }); Object.assign(m, { name: r.item.name }); }
    catch (e) { setMsg(msg, e.message, "err"); }
    renderLib();
  }

  async function libDelete(id) {
    const m = v.lib.items.find((x) => x.id === id), cur = v;
    const ok = await confirmDialog({ title: `Удалить «${m.name}» из библиотеки?`, danger: true, confirm: "Удалить",
      body: "Файл видео в Studio сотрётся. В клавиатуре ничего не изменится: если оно сейчас в слоте, там и останется." });
    if (!ok || v !== cur) return;
    try { await post("/api/library/delete", { id }); toast(`«${m.name}» удалено из библиотеки`); libCache.delete(id); await loadLib(); }
    catch (e) { setMsg($("#libMsg", v.root), e.message, "err"); }
  }

  function bindLib() {
    const box = $("#libBody", v.root);
    v.offs.push(
      on(box, "click", "[data-libup]", (e, el) => libUpload(el.dataset.libup)),
      on(box, "click", "[data-libedit]", (e, el) => libEdit(el.dataset.libedit)),
      on(box, "click", "[data-libren]", (e, el) => { v.lib.renaming = el.dataset.libren; renderLib(); }),
      on(box, "click", "[data-libdel]", (e, el) => libDelete(el.dataset.libdel)),
      on(box, "click", "[data-a=lib-retry]", () => { v.lib.err = ""; v.lib.items = null; renderLib(); loadLib(); }),
      on(box, "keydown", "[data-libname]", (e, el) => {
        if (e.key === "Enter") { e.preventDefault(); libRename(el.dataset.libname, el.value); }
        if (e.key === "Escape") { e.preventDefault(); v.lib.renaming = null; renderLib(); }
      }),
      on(box, "focusout", "[data-libname]", (e, el) => { if (v.lib.renaming === el.dataset.libname) libRename(el.dataset.libname, el.value); }),
      on(box, "pointerover", ".lib-card", (e, el) => { if (v.lib.hover?.card !== el) libHover(el); }),
      on(box, "pointerleave", ".lib-card", (e, el) => { if (!el.contains(e.relatedTarget)) libHoverStop(); }, true),
    );
    $("#libSave", v.root).onclick = libSave;
  }

  return { load: loadLib, render: renderLib, bind: bindLib,
    dispose() { libHoverStop(); libCache.clear(); v = null; } };
}
