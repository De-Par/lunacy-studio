// Управление набором графики экрана и его фоновой записью
import { $, esc, fmt } from "../../core/dom.js";
import { icon } from "../../core/icons.js";
import { store } from "../../core/store.js";
import { post, humanError } from "../../core/api.js";
import { toast, setMsg, confirmDialog } from "../../core/feedback.js";

const STRIP = [["0115bc", 35, 18], ["01f4f8", 35, 18], ["01aa98", 94, 28], ["016ce8", 94, 28], ["02199c", 29, 28],
  ["01eea0", 29, 28], ["02003c", 29, 28], ["02264c", 29, 28], ["32510a", 49, 29]];

export function createGraphicsPanel(state, { onChange, onProgress, onRefresh }) {
  let v = state;
  const gfx = () => store.server.graphics || null;
  const isGfx = (job) => job?.kind === "gfx";
  const connected = () => !!(store.status || store.server).connected;
  const wireless = () => !!(store.status || store.server).wireless;
  const packUrl = (address) => `/api/screen/pack/${address}.png?v=${encodeURIComponent((gfx()?.pack?.sha256 || "").slice(0, 12))}`;

  // графика экрана (04 38)
  function gfxState() {
    const g = gfx(), st = store.status || store.server, job = v.job;
    if (job?.status === "running" && isGfx(job)) return { kind: "", text: `Идёт запись: ${job.progress || 0} из ${job.total || g?.pack?.blocks || "…"} блоков. Не отключай кабель.` };
    // метку «оборвалось» сервис ставит на время записи, поэтому пока клавиатура занята, это еще не обрыв
    if (st?.unsynced === "графика экрана" && !st.busy) return { kind: "err", text: "Последняя запись графики оборвалась: значки и фон экрана могут быть испорчены. Залей набор ещё раз." };
    if (!g?.pack) return { kind: "warn", text: "Набора графики нет. Его собирает tools/build_pack.py в репозитории — после сборки он появится здесь." };
    if (g.matches) return { kind: "ok", text: `В клавиатуре этот набор: залит ${fmt.dateTime(g.written.at)}.` };
    if (g.written) return { kind: "warn", text: `Набор пересобран после последней заливки (${fmt.dateTime(g.written.at)}): в клавиатуре прежний.` };
    return { kind: "", text: "Отсюда набор ещё не заливали: в клавиатуре заводская графика или залитая другой программой." };
  }

  function gfxUpState() {
    const job = v.job;
    if (v.gfxSending) return { busy: "send" };
    if (job?.status === "running") return isGfx(job) ? { busy: "job" } : { why: `Сейчас идёт «${job.name}». Залить набор можно, когда она закончится.` };
    if (v.sending) return { why: "Сейчас запускается заливка слота. Залить набор можно, когда она закончится." };
    if (!gfx()?.pack) return { why: "Заливать нечего: набор графики не собран." };
    if (!connected()) return { why: "Клавиатура не подключена. Подключи кабель, ползунок в центр." };
    if (wireless()) return { why: "Графика заливается только по кабелю: через ресивер 2.4G экран не настраивается." };
    return { ok: true };
  }

  function renderGfx() {
    const btn = $("#gfxBtn", v.root); if (!btn) return;
    const g = gfx(), s = gfxUpState(), job = v.job, state = gfxState();
    const pct = s.busy === "job" && job.total ? Math.floor(job.progress / job.total * 100) : 0;
    const sig = JSON.stringify([s, pct, state, g?.pack?.sha256]);
    if (sig === v.gfxSig) return;
    v.gfxSig = sig;
    const tiles = new Set(g?.pack?.tiles || []);
    $("#gfxStrip", v.root).innerHTML = STRIP.filter(([a]) => tiles.has(a))
      .map(([a, w, h]) => `<img src="${esc(packUrl(a))}" alt="" width="${w * 1.5}" height="${h * 1.5}">`).join("")
      + (tiles.has("_sheet") ? `<a class="more" href="${esc(packUrl("_sheet"))}" target="_blank" rel="noopener">Все картинки набора</a>` : "");
    const el = $("#gfxState", v.root);
    el.className = `gfx-state ${state.kind}`; el.textContent = state.text;
    btn.classList.toggle("busy", !!s.busy);
    btn.toggleAttribute("aria-busy", !!s.busy);
    btn.setAttribute("aria-disabled", String(!s.ok));
    if (s.busy === "send") btn.textContent = "Отправляю…";
    else if (s.busy === "job") btn.textContent = `Записываю… ${pct}%`;
    else btn.innerHTML = `${icon("upload")}${g?.matches ? "Залить заново" : "Залить набор"}${s.ok ? ` <span class="est">≈ ${Math.round((g.seconds || 280) / 60)} мин</span>` : ""}`;
    const why = $("#gfxWhy", v.root);
    why.hidden = !s.why; why.textContent = s.why || "";
  }

  async function gfxWrite() {
    const msg = $("#gfxMsg", v.root);
    const s = gfxUpState();
    if (s.busy) return;
    if (!s.ok) { setMsg(msg, s.why, "err"); return; }
    const g = gfx(), cur = v, fw = store.server.device?.firmware, known = (g.tested_firmware || []).includes(fw);
    const ok = await confirmDialog({
      title: "Стереть графику экрана и залить набор?", danger: true, confirm: "Стереть и залить",
      body: "Запись сотрёт то, что сейчас во флеш клавиатуры с адреса 0 до 0x740000: фон экрана статуса, значки, анимации поиска. Вернуть заводскую графику нечем — её копии нет. Картинки в слотах 1 и 2 не затрагиваются.",
      items: [
        ...(g.matches ? ["В клавиатуре уже этот набор. Повторять стоит, только если прошлая запись оборвалась."] : []),
        `Займёт около ${Math.round((g.seconds || 280) / 60)} минут, прервать нельзя. Не отключай кабель: оборванная запись оставит значки недописанными.`,
        "Пока идёт запись, остальные настройки клавиатуры недоступны.",
        `Набор собран ${fmt.dateTime(g.pack.built_at)}, ${g.pack.blocks} блоков по 4 КБ, SHA-256 ${g.pack.sha256.slice(0, 8)}…`,
        ...(known ? [] : [`Набор проверен только на прошивке ${(g.tested_firmware || []).join(", ")}, а у этой клавиатуры ${fw || "версия неизвестна"}. На другой прошивке значки могут лечь не на свои места.`]),
      ],
    });
    if (!ok || v !== cur) return;
    v.gfxSending = true; v.gfxWait = Date.now() / 1000;
    setMsg(msg, "", ""); renderGfx(); onChange();
    try {
      await post("/api/screen/graphics/write", { sha256: g.pack.sha256, any_firmware: !known });
      if (v !== cur) return;
      v.job = { name: "Запись графики экрана", kind: "gfx", status: "running", progress: 0, total: g.pack.blocks, started: Date.now() / 1000 };
      v.gfxSending = false;
      onProgress(v.job);
    } catch (e) {
      if (v !== cur) return;
      v.gfxSending = false; v.gfxWait = 0;
      setMsg(msg, e.message, "err");
    }
    renderGfx(); onChange();
  }

  async function gfxFinish(job) {
    v.gfxWait = 0;
    const msg = $("#gfxMsg", v.root), cur = v;
    if (job.status === "done") { toast("Графика экрана обновлена", { sub: job.message }); setMsg(msg, "Залито", "ok"); }
    else setMsg(msg, `Запись не прошла: ${humanError(job.message) || "причина неизвестна"}. Значки и фон могли остаться недописанными — проверь кабель и залей набор ещё раз.`, "err");
    try { await window.__studio.refreshServer(); } catch (e) { if (v === cur) setMsg(msg, `${job.status === "done" ? "Залито" : "Запись не прошла"}, но состояние набора не обновилось: ${e.message}`, "err"); }
    if (v !== cur) return;
    renderGfx(); onRefresh();
  }

  return { render: renderGfx, write: gfxWrite, finish: gfxFinish, dispose() { v = null; } };
}
