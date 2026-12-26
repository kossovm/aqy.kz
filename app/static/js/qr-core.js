// Рисует QR-код одним SVG: из него же получаются и PNG, и картинка на экране,
// поэтому скачанное всегда совпадает с тем, что видно.
import qrcode from "../vendor/qrcode.mjs";
import { t } from "./i18n.js";

qrcode.stringToBytes = s => [...new TextEncoder().encode(s)];

export function matrix(text, level) {
  const q = qrcode(0, level);
  q.addData(text, "Byte");
  try { q.make(); } catch { throw new Error(t("Слишком много текста: в QR-код помещается до 2,9 КБ, с картинкой до 1,2 КБ.")); }
  const n = q.getModuleCount();
  return Array.from({ length: n }, (_, y) => Array.from({ length: n }, (_, x) => q.isDark(y, x)));
}

const QUIET = 4;
const inEye = (x, y, n) => (x < 7 && y < 7) || (x >= n - 7 && y < 7) || (x < 7 && y >= n - 7);
const r3 = v => Math.round(v * 1000) / 1000;
const circle = (cx, cy, r) => `M${r3(cx - r)} ${cy}a${r} ${r} 0 1 0 ${2 * r} 0a${r} ${r} 0 1 0 ${-2 * r} 0Z`;
const rounded = (x, y, s, r) => `M${x + r} ${y}h${s - 2 * r}a${r} ${r} 0 0 1 ${r} ${r}v${s - 2 * r}a${r} ${r} 0 0 1 ${-r} ${r}h${-(s - 2 * r)}a${r} ${r} 0 0 1 ${-r} ${-r}v${-(s - 2 * r)}a${r} ${r} 0 0 1 ${r} ${-r}Z`;

function dots(m, style, skip) {
  const n = m.length, on = (x, y) => x >= 0 && y >= 0 && x < n && y < n && m[y][x] && !inEye(x, y, n) && !skip(x, y);
  let fill = "", stroke = "";
  for (let y = 0; y < n; y++) for (let x = 0; x < n; x++) {
    if (!on(x, y)) continue;
    const px = x + QUIET, py = y + QUIET;
    if (style === "square") fill += `M${px} ${py}h1v1h-1Z`;
    else if (style === "circle") fill += circle(px + .5, py + .5, .46);
    else if (style === "soft") {
      // Скругляется только тот угол, у которого нет соседей: точки сливаются в капли.
      const u = on(x, y - 1), d = on(x, y + 1), l = on(x - 1, y), r = on(x + 1, y), k = .5;
      const a = u || l ? 0 : k, b = u || r ? 0 : k, c = d || r ? 0 : k, e = d || l ? 0 : k;
      fill += `M${px + a} ${py}H${px + 1 - b}${b ? `a${b} ${b} 0 0 1 ${b} ${b}` : ""}V${py + 1 - c}${c ? `a${c} ${c} 0 0 1 ${-c} ${c}` : ""}H${px + e}${e ? `a${e} ${e} 0 0 1 ${-e} ${-e}` : ""}V${py + a}${a ? `a${a} ${a} 0 0 1 ${a} ${-a}` : ""}Z`;
    } else { // дорожки: площадки, соединённые по горизонтали и вертикали
      fill += circle(px + .5, py + .5, .42);
      if (on(x + 1, y)) stroke += `M${px + .5} ${py + .5}h1`;
      if (on(x, y + 1)) stroke += `M${px + .5} ${py + .5}v1`;
    }
  }
  return { fill, stroke };
}

function eyes(n, style) {
  let d = "";
  for (const [x, y] of [[0, 0], [n - 7, 0], [0, n - 7]]) {
    const px = x + QUIET, py = y + QUIET;
    if (style === "round") d += circle(px + 3.5, py + 3.5, 3.5) + circle(px + 3.5, py + 3.5, 2.5) + circle(px + 3.5, py + 3.5, 1.5);
    else { const [a, b, c] = style === "soft" ? [2, 1.3, .8] : [0, 0, 0]; d += rounded(px, py, 7, a) + rounded(px + 1, py + 1, 5, b) + rounded(px + 2, py + 2, 3, c); }
  }
  return d;
}

export function build(text, o = {}) {
  const { dots: style = "circle", eyes: corner = "round", ink = "#0d0b12", eye = ink, paper = "#ffffff", clear = false, logo = null, logoSize = 22, plate = true } = o;
  const m = matrix(text, logo ? "H" : "M"), n = m.length, full = n + QUIET * 2;
  // Точки под картинкой не рисуем вовсе: недостающее восстановит коррекция ошибок.
  let skip = () => false, picture = "";
  if (logo) {
    const max = n * logoSize / 100, k = max / Math.max(logo.w, logo.h), w = logo.w * k, h = logo.h * k, c = full / 2, pad = .6;
    skip = (x, y) => Math.abs(x + QUIET + .5 - c) < w / 2 + pad + .3 && Math.abs(y + QUIET + .5 - c) < h / 2 + pad + .3;
    if (plate && !clear) picture += `<rect x="${r3(c - w / 2 - pad)}" y="${r3(c - h / 2 - pad)}" width="${r3(w + pad * 2)}" height="${r3(h + pad * 2)}" rx=".8" fill="${paper}"/>`;
    if (!plate) skip = () => false;
    picture += `<image x="${r3(c - w / 2)}" y="${r3(c - h / 2)}" width="${r3(w)}" height="${r3(h)}" href="${logo.url}"/>`;
  }
  const p = dots(m, style, skip);
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${full} ${full}" width="1024" height="1024">`
    + (clear ? "" : `<rect width="${full}" height="${full}" fill="${paper}"/>`)
    + `<path d="${p.fill}" fill="${ink}"${style === "square" ? ' shape-rendering="crispEdges"' : ""}/>`
    + (p.stroke ? `<path d="${p.stroke}" fill="none" stroke="${ink}" stroke-width=".42" stroke-linecap="round"/>` : "")
    + `<path d="${eyes(n, corner)}" fill="${eye}" fill-rule="evenodd"/>${picture}</svg>`;
}

export async function paint(svg, canvas, side = canvas.width) {
  const img = new Image(), url = URL.createObjectURL(new Blob([svg], { type: "image/svg+xml" }));
  try { img.src = url; await img.decode(); } finally { URL.revokeObjectURL(url); }
  canvas.width = canvas.height = side;
  const c = canvas.getContext("2d", { willReadFrequently: true });
  c.clearRect(0, 0, side, side); c.drawImage(img, 0, 0, side, side);
}
