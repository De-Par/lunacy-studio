// Рисование текстовых карточек без состояния страницы и обращения к сервису
const W = 240, H = 135;
export const STYLES = [{ id: "silver", label: "Серебро" }, { id: "gold", label: "Золото" }, { id: "atlas", label: "Атлас" }];

const CARD = {
  silver: { bg: "#070b16", fg: "#e6ebf7", line: "rgba(196,207,232,.5)", line2: "rgba(196,207,232,.2)", star: "196,207,232" },
  gold: { bg: "#0b0e1a", fg: "#ecd6a6", line: "rgba(216,189,132,.6)", line2: "rgba(216,189,132,.25)", star: "236,214,166" },
  atlas: { bg: "#08101f", fg: "#c4cfe8", line: "rgba(196,207,232,.35)", line2: "rgba(196,207,232,.09)", star: "196,207,232" },
};
const STARS = (() => {   // постоянное «небо», чтобы картинка не менялась от перерисовки
  let s = 7; const r = () => ((s = (s * 16807) % 2147483647) / 2147483647);
  return Array.from({ length: 22 }, () => [r() * W, r() * H, .35 + r() * .8, .25 + r() * .6]);
})();

export function drawCard(cv, card) {
  const g = cv.getContext("2d"), S = CARD[card.style] || CARD.silver;
  g.setTransform(cv.width / W, 0, 0, cv.height / H, 0, 0);
  g.fillStyle = S.bg; g.fillRect(0, 0, W, H);
  g.lineWidth = 1;
  if (card.style === "atlas") {
    g.strokeStyle = S.line2; g.beginPath();
    for (let x = 20; x < W; x += 20) { g.moveTo(x + .5, 0); g.lineTo(x + .5, H); }
    for (let y = 15; y < H; y += 20) { g.moveTo(0, y + .5); g.lineTo(W, y + .5); }
    g.stroke();
    g.strokeStyle = S.line; g.beginPath();
    for (let x = 10; x < W; x += 10) { const l = x % 50 ? 2 : 4; g.moveTo(x + .5, 0); g.lineTo(x + .5, l); g.moveTo(x + .5, H); g.lineTo(x + .5, H - l); }
    g.stroke();
  }
  for (const [x, y, rad, a] of STARS) { g.fillStyle = `rgba(${S.star},${a})`; g.beginPath(); g.arc(x, y, rad, 0, Math.PI * 2); g.fill(); }
  if (card.style !== "atlas") {
    g.strokeStyle = S.line; g.strokeRect(5.5, 5.5, W - 11, H - 11);
    g.strokeStyle = S.line2; g.strokeRect(8.5, 8.5, W - 17, H - 17);
    if (card.style === "gold") {   // гравированные уголки
      g.strokeStyle = S.line; g.beginPath();
      for (const [x, y, dx, dy] of [[12, 12, 1, 1], [W - 12, 12, -1, 1], [12, H - 12, 1, -1], [W - 12, H - 12, -1, -1]]) {
        g.moveTo(x + .5, y + 8 * dy + .5); g.lineTo(x + .5, y + .5); g.lineTo(x + 8 * dx + .5, y + .5);
      }
      g.stroke();
    }
  }
  const lines = [card.l1, card.l2].map((s) => (s || "").trim()).filter(Boolean);
  if (!lines.length) return;
  const serif = '"Sitka Display", "Sitka Heading", Georgia, serif';
  const fit = (t, size, weight) => { let s = size; do { g.font = `${weight} ${s}px ${serif}`; } while (g.measureText(t).width > W - 30 && --s > 8); return s; };
  g.fillStyle = S.fg; g.textAlign = "center"; g.textBaseline = "alphabetic";
  const sizes = lines.map((t, i) => fit(t, i === 0 ? 26 : 15, i === 0 ? 500 : 400));
  const total = sizes.reduce((a, s) => a + s, 0) + (lines.length - 1) * 8;
  let y = (H - total) / 2;
  lines.forEach((t, i) => { y += sizes[i]; g.font = `${i === 0 ? 500 : 400} ${sizes[i]}px ${serif}`; g.fillText(t, W / 2, y - sizes[i] * .12); y += 8; });
  if (lines.length > 1) {   // тонкая гравированная черта между строками
    const yl = (H - total) / 2 + sizes[0] + 4;
    g.strokeStyle = S.line2; g.beginPath(); g.moveTo(W / 2 - 30, yl + .5); g.lineTo(W / 2 + 30, yl + .5); g.stroke();
  }
}

