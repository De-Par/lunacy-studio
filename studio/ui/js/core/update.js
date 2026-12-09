// Обновления Lunacy Studio (studio/updater.py): кнопка в шапке, когда на GitHub вышла новая версия,
// и диалог «что нового» → «Обновить». Студия сама скачает установщик, сверит SHA-256, закроется и перезапустится
import { $, esc } from "./dom.js";
import { icon } from "./icons.js";
import { post } from "./api.js";
import { confirmDialog, toast, toastError } from "./feedback.js";

let chip = null, last = "", lastStatus = null;

export function renderUpdate(st) {
  const u = st?.update;
  if (u?.status === "error" && lastStatus && lastStatus !== "error") toast("Обновление не установилось", { sub: u.error || "", kind: "err", timeout: 10000 });
  lastStatus = u?.status;
  if (!chip) {
    chip = document.createElement("button");
    chip.className = "btn small update-chip"; chip.id = "updateChip"; chip.hidden = true;
    chip.onclick = openUpdate;
    $("#paletteBtn")?.before(chip);
  }
  const show = !!(u && (u.available || u.status === "downloading" || u.status === "installing" || u.status === "error" && u.latest));
  const pct = u?.total ? Math.floor((u.progress / u.total) * 100) : 0;
  const text = !show ? "" : u.status === "downloading" ? `Скачиваю обновление… ${pct}%`
    : u.status === "installing" ? "Устанавливаю — Studio перезапустится" : `Обновление ${u.latest}`;
  const sig = `${show}|${text}|${u?.status}`;
  if (sig === last) return;
  last = sig;
  chip.hidden = !show;
  chip.classList.toggle("busy", u?.status === "downloading" || u?.status === "installing");
  chip.innerHTML = `${icon("download")}${esc(text)}`;
  chip.dataset.tip = u?.error ? u.error : "Новая версия Lunacy Studio на GitHub";
}

export async function openUpdate() {
  if (lastStatus === "downloading" || lastStatus === "installing") { toast("Обновление уже идёт", { sub: "Studio перезапустится сама" }); return; }
  let u;
  try { u = await post("/api/update/check", {}); } catch (e) { toastError(e); return; }
  if (!u.available) { toast(`У тебя последняя версия — ${u.current}`); return; }
  const notes = (u.notes || "").replace(/\r/g, "").trim();
  if (!u.installed) {                // портативная версия и запуск из исходников сами не обновляются
    const mac = u.platform === "macOS";
    const open = await confirmDialog({
      title: `Вышла версия ${u.latest}`, confirm: mac ? "Скачать для этого Mac" : "Открыть страницу выпуска", cancel: "Позже",
      body: mac ? `Сейчас у тебя ${u.current}. Скачай архив, закрой Studio через меню ☾ и замени приложение в Applications. Настройки сохранятся. Копию из исходников обнови через git pull.`
        : `Сейчас у тебя ${u.current}. Сама обновляется только установленная программа: портативную версию скачай заново, копию из исходников обнови через git pull.`,
      code: notes ? notes.slice(0, 1800) + (notes.length > 1800 ? "\n…" : "") : "",
    });
    if (open && (u.download_url || u.url)) window.open(mac ? u.download_url || u.url : u.url, "_blank", "noopener");
    return;
  }
  const ok = await confirmDialog({
    title: `Обновить Lunacy Studio до ${u.latest}?`, confirm: "Обновить",
    body: `Сейчас у тебя ${u.current}. Studio скачает установщик с GitHub, проверит его и перезапустится — это около минуты. Профиль, макросы и «Мои видео» останутся.`,
    code: notes ? notes.slice(0, 1800) + (notes.length > 1800 ? "\n…" : "") : "",
  });
  if (!ok) return;
  try { await post("/api/update/install", {}); toast("Скачиваю обновление", { sub: "Studio перезапустится сама, страница обновится" }); }
  catch (e) { toastError(e); }
}
