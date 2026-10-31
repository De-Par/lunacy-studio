// Снимки и анимация для README: настоящий интерфейс на заглушке клавиатуры (tests/stub_studio.py), окно Edge без экрана.
// В клавиатуру и в данные пользователя ничего не пишет, но заглушка должна быть запущена отдельно:
//   python -I tests/stub_studio.py --port 47801
//   node tools/docs_media.mjs http://127.0.0.1:47801
// Результат: docs/images/*.jpg, banner.png, demo.webp. Нужны Edge и ffmpeg.
import { spawn, spawnSync } from "node:child_process";
import { mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { pathToFileURL } from "node:url";

const BASE = process.argv[2] || "http://127.0.0.1:47801";
const OUT = resolve("docs/images");
const EDGE = "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe";
const PORT = 9377;
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

const profile = mkdtempSync(join(tmpdir(), "studio-media-"));
const edge = spawn(EDGE, ["--headless=new", `--remote-debugging-port=${PORT}`, `--user-data-dir=${profile}`, "--no-first-run",
  "--hide-scrollbars", "--window-size=1600,1000", "about:blank"], { stdio: "ignore" });

async function connect() {
  for (let i = 0; i < 60; i++) {
    try {
      const r = await fetch(`http://127.0.0.1:${PORT}/json/new?about:blank`, { method: "PUT" });
      return (await r.json()).webSocketDebuggerUrl;
    } catch { await sleep(250); }
  }
  throw new Error("Edge не открыл порт отладки");
}

const ws = new WebSocket(await connect());
await new Promise((r, e) => { ws.onopen = r; ws.onerror = e; });
let id = 0;
const pending = new Map();
ws.onmessage = (m) => { const d = JSON.parse(m.data); if (d.id && pending.has(d.id)) { pending.get(d.id)(d); pending.delete(d.id); } };
const cdp = (method, params = {}) => new Promise((res, rej) => {
  const n = ++id; pending.set(n, (d) => (d.error ? rej(new Error(`${method}: ${d.error.message}`)) : res(d.result)));
  ws.send(JSON.stringify({ id: n, method, params }));
});
const run = async (expression) => {
  const r = await cdp("Runtime.evaluate", { expression, awaitPromise: true, returnByValue: true });
  if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text);
  return r.result.value;
};
const size = (width, height) => cdp("Emulation.setDeviceMetricsOverride", { width, height, deviceScaleFactor: 1, mobile: false });
const go = async (url) => { await cdp("Page.navigate", { url }); await sleep(1500); };
const page = async (name, wait = 2200) => { await run(`location.hash = "#/${name}"; 1`); await sleep(wait); };
const shot = async (name, opts = {}) => {
  const r = await cdp("Page.captureScreenshot", { format: name.endsWith(".png") ? "png" : "jpeg", quality: name.endsWith(".png") ? undefined : 84, ...opts });
  writeFileSync(join(OUT, name), Buffer.from(r.data, "base64"));
  console.log("снимок", name);
};
const clickText = (sel, text) => run(`[...document.querySelectorAll(${JSON.stringify(sel)})].find((e) => e.textContent.includes(${JSON.stringify(text)}))?.click(); 1`);
const press = (code) => run(`for (const type of ["keydown", "keyup"]) document.dispatchEvent(new KeyboardEvent(type, { code: ${JSON.stringify(code)}, bubbles: true })); 1`);

await cdp("Page.enable"); await cdp("Runtime.enable");
await size(1600, 1000);
await go(`${BASE}/#/overview`);

// ---------- данные для витрины: только в заглушке ----------
await run(`(async () => {
  const P = (u, b) => fetch(u, { method: "POST", headers: { "X-Studio-Token": window.STUDIO_TOKEN, "Content-Type": "application/json" }, body: JSON.stringify(b) }).then((r) => r.json());
  const text = await P("/api/macros/from_text", { text: "С уважением, Иван" });
  const combo = (...h) => [...h.map((x) => ["down", x]), ["delay", 40], ...h.reverse().map((x) => ["up", x])];
  await P("/api/macros", { macros: [{ name: "Подпись письма", layout: "ru", actions: text.actions }, { name: "Снимок области", actions: combo(0xE3, 0xE1, 0x16) }, { name: "Вставка без формата", actions: combo(0xE0, 0xE1, 0x19) }] });
  await P("/api/macros/triggers", { triggers: [{ mods: ["ctrl", "shift"], hid: 0x10, macro: 0 }] });
  const st = await fetch("/api/state").then((r) => r.json()), by = (n) => st.keys.find((k) => k.name === n)?.key_index;
  const km = { base: {}, fn: {} };
  km.base[st.keys.find((k) => /caps/i.test(k.name)).key_index] = { type: "key", hid: 0x29, mods: 0 };
  [["F1", "prev"], ["F2", "play_pause"], ["F3", "next"]].forEach(([k, name]) => { km.base[by(k)] = { type: "media", name }; });
  km.fn[by("F5")] = { type: "macro", index: 0, mode: 1, count: 1 };
  await P("/api/keymap/commit", { keymap: km });
  await P("/api/lighting/effect", { mode: 11, colorful: 1, brightness: 5, speed: 3 });
  await P("/api/profiles/save", { name: "Рабочий" });
  await P("/api/profiles/save", { name: "Игры" });
  location.reload();
})()`).catch(() => {});
await sleep(6000);

// ---------- «Мои видео»: три узора через настоящий редактор ----------
await page("screen");
await run(`document.querySelector('[data-stab="patterns"]').click(); 1`);
await sleep(500);
const patterns = await run(`[...document.querySelectorAll("[data-pat]")].map((b) => b.dataset.pat)`);
for (const pat of patterns.slice(0, 4)) {
  await run(`document.querySelector('[data-pat="${pat}"]').click(); 1`);
  await sleep(1800);
  await run(`document.querySelector("#libSave").click(); 1`);
  await sleep(4000);
}

// ---------- снимки ----------
await page("overview", 9000);
await shot("overview.jpg");
await page("keys");
await press("CapsLock"); await sleep(900);
await shot("keys.jpg");
await page("macros", 2600);
await shot("macros.jpg");
await page("light", 2600);
await shot("light.jpg");
await page("signals", 2600);
await shot("signals.jpg");
await page("settings", 2600);
await shot("settings.jpg");
await page("screen");
await run(`document.querySelector('[data-stab="patterns"]').click(); 1`); await sleep(400);
await run(`document.querySelector('[data-pat="${patterns[1]}"]').click(); document.querySelector("#lcd").scrollIntoView({ block: "start" }); window.scrollBy(0, -90); 1`);
await sleep(3000);
await shot("screen.jpg");

// ---------- анимация для начала README ----------
const frames = mkdtempSync(join(tmpdir(), "studio-frames-"));
await size(1280, 800);
await run(`location.hash = "#/overview"; window.scrollTo(0, 0); 1`);
await sleep(300);
if (await run(`!!document.querySelector("dialog[open]")`)) await clickText("dialog[open] button", "Уйти");
await sleep(5000);
let n = 0;
const list = [];
async function record(ms) {
  const end = Date.now() + ms;
  while (Date.now() < end) {
    const t0 = Date.now();
    const r = await cdp("Page.captureScreenshot", { format: "jpeg", quality: 82 });
    const f = `f${String(n++).padStart(5, "0")}.jpg`;
    writeFileSync(join(frames, f), Buffer.from(r.data, "base64"));
    const wait = Math.max(0, 110 - (Date.now() - t0));
    await sleep(wait);
    list.push([f, (Date.now() - t0) / 1000]);
  }
}
await record(3200);
await run(`location.hash = "#/keys"; 1`);
await record(1400);
for (const c of ["CapsLock", "KeyQ", "KeyW", "KeyE"]) { await press(c); await record(450); }
await run(`location.hash = "#/light"; 1`);
await record(1400);
for (const mode of [10, 17, 12]) {
  await run(`document.querySelector('[data-mode="${mode}"]')?.click(); 1`);
  await record(800);
}
await run(`location.hash = "#/macros"; 1`);
await record(1400);
await run(`document.querySelector('[data-a="play"]')?.click(); 1`);
await record(2200);
await run(`location.hash = "#/overview"; 1`);
await record(1400);
writeFileSync(join(frames, "list.txt"), list.map(([f, d]) => `file '${f}'\nduration ${d.toFixed(3)}`).join("\n") + `\nfile '${list.at(-1)[0]}'\n`);
const ff = spawnSync("ffmpeg", ["-hide_banner", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0", "-i", join(frames, "list.txt"),
  "-vf", "fps=10,scale=960:-2:flags=lanczos", "-c:v", "libwebp_anim", "-quality", "62", "-compression_level", "5", "-loop", "0", join(OUT, "demo.webp")], { stdio: "inherit" });
if (ff.status) throw new Error("ffmpeg не собрал анимацию");
console.log("анимация demo.webp, кадров", n);

// ---------- обложка: своя страница со снимком Обзора ----------
await size(1280, 640);
await go(pathToFileURL(resolve("tools/docs_banner.html")).href);
await sleep(800);
await shot("banner.png");

ws.close();
edge.kill();
await sleep(500);
for (const d of [profile, frames]) { try { rmSync(d, { recursive: true, force: true, maxRetries: 3 }); } catch {} }
process.exit(0);
