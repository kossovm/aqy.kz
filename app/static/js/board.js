// Фон: печатная плата, которая разводится под конкретную страницу.
//
// Страница делится на сетку. Блоки с содержимым (data-keep) это запретные зоны, поэтому
// дорожки обходят текст, а не лежат под ним. Сначала разводятся цепи от источника
// (data-source) к инструментам (data-net), затем пустое место заполняют пучки дорожек.
// Повороты только на 45 градусов, как на настоящей плате.
//
// Наружу: burst() пускает импульс по всем цепям от источника, run(el) по одной,
// pulses.set(0…10) меняет, как часто импульсы бегут сами.

const PITCH = 11;
const DIRS = [[1, 0], [1, 1], [0, 1], [-1, 1], [-1, 0], [-1, -1], [0, -1], [1, -1]];
const NS = "http://www.w3.org/2000/svg";
const root = document.querySelector(".board");
const still = matchMedia("(prefers-reduced-motion: reduce)");
let nets = [], byElement = new Map(), owner, cols = 0, rows = 0, hot = null, live, count = 0;

const make = (tag, attrs, parent) => {
  const el = document.createElementNS(NS, tag);
  for (const k in attrs) el.setAttribute(k, attrs[k]);
  parent?.append(el);
  return el;
};
const at = (x, y) => y * cols + x;
const inside = (x, y) => x >= 0 && y >= 0 && x < cols && y < rows;

function random(seed) { // одинаковый рисунок при каждом открытии страницы
  return () => { seed = (seed + 0x6d2b79f5) | 0; let t = Math.imul(seed ^ (seed >>> 15), 1 | seed); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
}

function box(el) {
  const r = el.getBoundingClientRect();
  return { l: r.left + scrollX, t: r.top + scrollY, r: r.right + scrollX, b: r.bottom + scrollY };
}

function block(b, pad, busy) {
  const x0 = Math.max(0, Math.floor((b.l - pad) / PITCH)), x1 = Math.min(cols - 1, Math.ceil((b.r + pad) / PITCH));
  const y0 = Math.max(0, Math.floor((b.t - pad) / PITCH)), y1 = Math.min(rows - 1, Math.ceil((b.b + pad) / PITCH));
  for (let y = y0; y <= y1; y++) busy.fill(1, at(x0, y), at(x1, y) + 1);
}

// Диагональ не должна проскочить между двумя соседями по другой диагонали.
const passable = (busy, x, y, dx, dy) =>
  inside(x + dx, y + dy) && !busy[at(x + dx, y + dy)] && !(dx && dy && busy[at(x + dx, y)] && busy[at(x, y + dy)]);

// A* по клеткам с направлением: длина плюс штраф за поворот, поворот не круче 45 градусов.
function route(busy, start, goals, heading) {
  const n = cols * rows, cost = new Float32Array(n * 8).fill(Infinity), from = new Int32Array(n * 8).fill(-1);
  const isGoal = new Set(goals.map(([x, y]) => at(x, y)));
  const guess = (x, y) => { let m = Infinity; for (const [gx, gy] of goals) { const a = Math.abs(gx - x), b = Math.abs(gy - y); m = Math.min(m, Math.max(a, b) + .41 * Math.min(a, b)); } return m; };
  const heap = [];
  const push = (f, s) => { let i = heap.push([f, s]) - 1; while (i) { const p = (i - 1) >> 1; if (heap[p][0] <= f) break; heap[i] = heap[p]; i = p; } heap[i] = [f, s]; };
  const pop = () => { const top = heap[0], last = heap.pop(); if (heap.length) { let i = 0; for (;;) { let c = 2 * i + 1; if (c >= heap.length) break; if (c + 1 < heap.length && heap[c + 1][0] < heap[c][0]) c++; if (heap[c][0] >= last[0]) break; heap[i] = heap[c]; i = c; } heap[i] = last; } return top; };
  const s0 = at(...start) * 8 + heading;
  cost[s0] = 0; push(guess(...start), s0);
  let left = 90000;
  while (heap.length && left--) {
    const [, s] = pop(), cell = s >> 3, d = s & 7, x = cell % cols, y = (cell - x) / cols, g = cost[s];
    if (isGoal.has(cell)) {
      const path = [];
      for (let k = s; k >= 0; k = from[k]) { const c = k >> 3; path.push([c % cols, (c - c % cols) / cols]); }
      return path.reverse();
    }
    for (const turn of [0, 1, -1]) {
      const nd = (d + turn + 8) & 7, [dx, dy] = DIRS[nd];
      if (!passable(busy, x, y, dx, dy)) continue;
      const next = at(x + dx, y + dy), ns = next * 8 + nd, ng = g + (dx && dy ? 1.41 : 1) + (turn ? 1.6 : 0);
      if (ng < cost[ns]) { cost[ns] = ng; from[ns] = s; push(ng + guess(x + dx, y + dy), ns); }
    }
  }
  return null;
}

const toPoint = ([x, y]) => [x * PITCH, y * PITCH];
function line(points) { // убираем точки на прямых, чтобы путь был коротким
  const p = points.filter((a, i) => { const b = points[i - 1], c = points[i + 1]; return !b || !c || (a[0] - b[0]) * (c[1] - a[1]) !== (a[1] - b[1]) * (c[0] - a[0]); });
  return "M" + p.map(a => a.join(" ")).join("L");
}

function add(points, layer, { ends = [true, true], el = null } = {}) {
  const g = make("g", {}, layer), d = line(points);
  make("path", { d }, g);
  if (ends[0]) make("circle", { cx: points[0][0], cy: points[0][1], r: 3.4 }, g);
  if (ends[1]) make("circle", { cx: points.at(-1)[0], cy: points.at(-1)[1], r: 3.4 }, g);
  const net = { g, d, el, top: Math.min(...points.map(p => p[1])), bottom: Math.max(...points.map(p => p[1])), length: 0 };
  for (let i = 1; i < points.length; i++) net.length += Math.hypot(points[i][0] - points[i - 1][0], points[i][1] - points[i - 1][1]);
  nets.push(net);
  if (el) byElement.set(el, net);
  return nets.length;
}

function take(cells, busy, id) { for (const [x, y] of cells) { busy[at(x, y)] = 1; owner[at(x, y)] = id; } }

function build() {
  if (!root) return;
  root.replaceChildren(); nets = []; byElement = new Map(); hot = null; count = 0;
  const W = document.documentElement.clientWidth, H = Math.max(document.body.scrollHeight, innerHeight);
  cols = Math.floor(W / PITCH) + 1; rows = Math.floor(H / PITCH) + 1;
  owner = new Uint16Array(cols * rows);
  const busy = new Uint8Array(cols * rows), rnd = random(W < 700 ? 11 : 7);
  const svg = make("svg", { width: W, height: H }), layer = make("g", {}, svg);
  live = make("svg", { width: W, height: H });
  live.classList.add("live");

  document.querySelectorAll("[data-keep]").forEach(el => { if (el.offsetParent) block(box(el), 9, busy); });
  const source = document.querySelector("[data-source]"), targets = [...document.querySelectorAll("[data-net]")].filter(e => e.offsetParent);
  if (source && targets.length) wire(source, targets, busy, layer, W);
  fill(busy, layer, rnd, W);
  root.append(svg, live);
}

function wire(source, targets, busy, layer, W) {
  const s = box(source), narrow = W < 700;
  if (narrow) { // на телефоне одна общая шина слева, от неё отводы к каждому инструменту
    const x = Math.max(9, box(targets[0]).l - 17), y0 = s.b;
    for (const el of targets) {
      const t = box(el), y = (t.t + t.b) / 2, dx = t.l - x;
      const id = add([[x + dx, y0], [x + dx, y0 + 5], [x, y0 + 5 + dx], [x, y - dx], [t.l, y]], layer, { ends: [false, true], el });
      for (let p = y0; p < y; p += PITCH) owner[at(Math.round(x / PITCH), Math.min(rows - 1, Math.round(p / PITCH)))] = id;
    }
    block({ l: x - 6, r: x + 6, t: y0, b: box(targets.at(-1)).b }, 4, busy);
    return;
  }
  // Ближние инструменты берут средние выводы, дальние крайние: так цепи меньше пересекаются.
  const y = Math.ceil((s.b + 10) / PITCH), list = targets.map(el => ({ el, b: box(el) }));
  const mid = (s.l + s.r) / 2, step = Math.max(2, Math.floor((s.r - s.l - 80) / PITCH / (targets.length + 1)));
  const slots = targets.map((_, i) => Math.round((s.l + 40) / PITCH) + step * (i + 1));
  const order = [...list].sort((a, b) => a.b.t - b.b.t || Math.abs((a.b.l + a.b.r) / 2 - mid) - Math.abs((b.b.l + b.b.r) / 2 - mid));
  for (const t of order) {
    const cx = (t.b.l + t.b.r) / 2, cy = (t.b.t + t.b.b) / 2;
    slots.sort((a, b) => Math.abs(a * PITCH - cx) - Math.abs(b * PITCH - cx));
    const goals = [];
    const free = (x, y, end) => { if (inside(x, y) && !busy[at(x, y)]) goals.push(Object.assign([x, y], { end })); };
    // Клетка сразу за запретной зоной блока; последний отрезок до вывода дорисовываем отдельно.
    free(Math.round(cx / PITCH), Math.floor((t.b.t - 9) / PITCH) - 1, [cx, t.b.t]);
    free(Math.floor((t.b.l - 9) / PITCH) - 1, Math.round(cy / PITCH), [t.b.l, cy]);
    free(Math.ceil((t.b.r + 9) / PITCH) + 1, Math.round(cy / PITCH), [t.b.r, cy]);
    if (!goals.length) continue;
    for (const slot of slots.slice(0, 6)) {
      if (busy[at(slot, y)] && busy[at(slot, y + 1)]) continue;
      const cells = route(busy, [slot, y], goals, 2);
      if (!cells) continue;
      const last = cells.at(-1), end = goals.find(g => g[0] === last[0] && g[1] === last[1]).end;
      const p = cells.map(toPoint);
      const id = add([[slot * PITCH, s.b], ...p, end[1] === t.b.t ? [p.at(-1)[0], end[1]] : [end[0], p.at(-1)[1]]], layer, { ends: [false, true], el: t.el });
      take(cells, busy, id);
      slots.splice(slots.indexOf(slot), 1);
      break;
    }
    if (byElement.has(t.el)) continue;
    // До источника не дотянуться: подключаемся к микросхеме сверху, цепочкой.
    const above = list.filter(o => o.b.b < t.b.t && Math.abs(o.b.l - t.b.l) < 40).sort((a, b) => b.b.b - a.b.b)[0];
    if (!above) continue;
    const gx = Math.round((t.b.l + (t.b.r - t.b.l) * .3) / PITCH), y0 = Math.ceil(above.b.b / PITCH), y1 = Math.floor(t.b.t / PITCH), cells = [];
    for (let gy = y0; gy <= y1; gy++) cells.push([gx, gy]);
    take(cells, busy, add([[gx * PITCH, above.b.b], [gx * PITCH, t.b.t]], layer, { el: t.el }));
  }
}

function fill(busy, layer, rnd, W) {
  // Пучки: ведущая дорожка гуляет сама, соседние повторяют её со сдвигом на клетку.
  const tries = Math.round(cols * rows / (W < 700 ? 60 : 38));
  for (let n = 0; n < tries; n++) {
    const x = Math.floor(rnd() * cols), y = Math.floor(rnd() * rows);
    if (busy[at(x, y)]) continue;
    let d = Math.floor(rnd() * 4) * 2;
    const moves = [], want = 10 + Math.floor(rnd() * 46);
    let cx = x, cy = y, straight = 0, base = d;
    while (moves.length < want) {
      if (straight > 4 && rnd() < .13) { d = d === base ? (d + (rnd() < .5 ? 1 : 7)) & 7 : base; straight = 0; }
      let [dx, dy] = DIRS[d];
      if (!passable(busy, cx, cy, dx, dy)) {
        const other = [base, (base + 1) & 7, (base + 7) & 7].find(k => k !== d && passable(busy, cx, cy, ...DIRS[k]) && Math.min((k - d + 8) & 7, (d - k + 8) & 7) < 2);
        if (other === undefined) break;
        d = other; straight = 0; [dx, dy] = DIRS[d];
      }
      moves.push([dx, dy]); cx += dx; cy += dy; straight++;
    }
    if (moves.length < 7) continue;
    const side = base % 4 ? [1, 0] : [0, 1], wide = 1 + Math.floor(rnd() * rnd() * 7);
    for (let k = 0; k < wide; k++) {
      let px = x + side[0] * k, py = y + side[1] * k;
      if (!inside(px, py) || busy[at(px, py)]) break;
      const cells = [[px, py]], trim = k ? Math.floor(rnd() * 5) : 0;
      for (const [dx, dy] of moves.slice(0, moves.length - trim)) { if (!passable(busy, px, py, dx, dy)) break; px += dx; py += dy; cells.push([px, py]); }
      if (cells.length < 6) break;
      take(cells, busy, add(cells.map(toPoint), layer));
    }
  }
}

function pulse(net, back = false) {
  if (still.matches || !net || document.hidden || count > 40) return;
  const tail = Math.min(90, net.length * .5), time = Math.max(420, net.length / .42);
  const on = live; // после переразводки счёт начинается заново, старые импульсы его не трогают
  count++;
  const shots = [["", tail], ["tip", 10]].map(([cls, len]) => {
    const p = make("path", { d: net.d, class: cls, "stroke-dasharray": `${len} ${net.length + 200}` }, live);
    // Штрих длиной len начинается в точке -offset. Вперёд ведёт его конец, назад начало: там же и искра.
    const frames = back ? [-net.length, tail] : [len, len - net.length - tail];
    return p.animate(frames.map(strokeDashoffset => ({ strokeDashoffset })), { duration: time, easing: "cubic-bezier(.45,.1,.6,.95)" })
      .finished.catch(() => {}).then(() => p.remove());
  });
  Promise.all(shots).then(() => { if (on === live) count--; });
}

function light(net) {
  if (net === hot) return;
  hot?.g.classList.remove("hot");
  hot = net ?? null;
  hot?.g.classList.add("hot");
}

export function run(el) { pulse(byElement.get(el)); }
// Обычно зовётся сразу после того, как страница изменилась. Ждём, пока плата переразведётся,
// и только тогда берём цепи: старых путей уже нет.
export function burst() {
  setTimeout(() => {
    const wired = [...byElement.values()], list = wired.length ? wired : nets.filter(visible).slice(0, 24);
    list.forEach((n, i) => setTimeout(() => nets.includes(n) && pulse(n), i * 25));
  }, 320);
}
const visible = n => n.bottom > scrollY && n.top < scrollY + innerHeight;

// ---------- плата живёт своей жизнью: время от времени по одной из видимых дорожек идёт импульс ----------
const USUAL = 5, MOST = 10;
let level = USUAL, next = 0;
function recall() { // выбор общий для всех страниц и вкладок
  let n = null;
  try { n = localStorage.getItem("pulse"); } catch { /* хранилище закрыто */ }
  level = /^\d+$/.test(n ?? "") && +n <= MOST ? +n : USUAL;
}
recall();
function beat() { // шаг шкалы меняет частоту примерно в полтора раза, на 0 таймера нет совсем
  clearTimeout(next);
  if (!level) return;
  const seen = nets.filter(n => n.length > 90 && visible(n));
  if (seen.length && count < level * 1.6) pulse(seen[Math.floor(Math.random() * seen.length)], Math.random() < .5);
  next = setTimeout(beat, (innerWidth < 700 ? 1000 : 420) * 2 ** ((USUAL - level) / 1.6));
}
export const pulses = {
  most: MOST, usual: USUAL, still, get: () => level,
  set(n) { level = n; try { localStorage.setItem("pulse", n); } catch { /* хранилище закрыто */ } beat(); },
};

if (root) {
  // Не в start: в фоновой вкладке он ждёт первого показа, а выбор могут поменять раньше.
  addEventListener("storage", e => { if (e.key === "pulse") { recall(); beat(); } });
  addEventListener("pageshow", e => { if (e.persisted) { recall(); beat(); } }); // вернулись кнопкой «Назад»
  const start = () => {
    build(); beat();
  };
  (document.fonts?.ready ?? Promise.resolve()).then(() => requestAnimationFrame(start));
  // Переразводим, когда меняется ширина, высота страницы или появляется новый блок.
  let timer, size = "";
  const keeps = document.querySelectorAll("[data-keep]");
  const watch = new ResizeObserver(() => {
    const now = [document.documentElement.clientWidth, document.body.scrollHeight, ...[...keeps].map(k => Math.round(k.offsetHeight / PITCH))].join();
    if (now === size) return;
    const first = !size; size = now;
    if (!first) { clearTimeout(timer); timer = setTimeout(build, 180); }
  });
  watch.observe(document.body); keeps.forEach(k => watch.observe(k));

  // Наведение подсвечивает всю цепь целиком, как в редакторе плат.
  addEventListener("pointermove", e => {
    if (e.pointerType !== "mouse" || !owner) return;
    const chip = e.target.closest?.("[data-net]");
    if (chip) { const net = byElement.get(chip); if (net !== hot) { light(net); pulse(net); } return; }
    const x = Math.round((e.clientX + scrollX) / PITCH), y = Math.round((e.clientY + scrollY) / PITCH);
    for (const [dx, dy] of [[0, 0], ...DIRS]) { const id = inside(x + dx, y + dy) && owner[at(x + dx, y + dy)]; if (id) return light(nets[id - 1]); }
    light(null);
  }, { passive: true });
  document.addEventListener("focusin", e => { const chip = e.target.closest?.("[data-net]"); light(chip ? byElement.get(chip) : null); });
}
