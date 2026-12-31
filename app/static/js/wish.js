// Желание под куранты: цифровая записка, которую сжигают. Открытый текст не покидает телефон и нигде не
// сохраняется. По нажатию он шифруется ключом, который нельзя извлечь: серверу уходит только шифр, и тот
// 12 секунд затирает его и удаляет. До нажатия о желании не уходит ничего.
import { $, $$, el } from "./ui.js";
import { t } from "./i18n.js";
import { burst } from "./board.js";

const WINDOW = 12000, DAY = 864e5, LIMIT = 2 * 1024 * 1024, GLYPHS = "#%&@$*+=<>/\\|01{}[]?!^~;", ASH = "·.,':", SPARKS = "✦*•·+";
const main = $("#main"), field = $("#wish"), dust = $("#dust"), slip = $("#slip"), sure = $("#sure"), done = $("#done"), fate = $("#fate"), cast = $("#cast"), rehearse = $("#rehearse");
const countdown = $("#countdown"), until = $("#until"), lights = $("#lights"), lamps = $$("i", lights);
const festive = $("#festive"), sparks = $("#sparks"), shut = $("#shut"), mute = $("#mute");
const still = matchMedia("(prefers-reduced-motion: reduce)");
const closes = +main.dataset.closes;
// Грубо неверные часы телефона видно сразу по времени сервера на странице. Точнее сверит sync().
let skew = Math.abs(main.dataset.now - Date.now()) > 60000 ? main.dataset.now - Date.now() : 0;
let casts = 0, turn = 0, noise = 0, burning = 0, busy = false, closed = false;

// ---------- часы ----------
const now = () => Date.now() + skew;
const zone = () => $("input[name=zone]:checked").value;

// Сколько прошло с последней полуночи выбранного пояса. Считаем от UTC, пояс сервера тут ни при чём.
function clock(at) {
  const offset = zone() === "phone" ? -new Date(at).getTimezoneOffset() * 60000 : zone() * 60000;
  const local = at + offset, since = ((local % DAY) + DAY) % DAY, day = new Date(local);
  return { since, left: DAY - since, newYear: day.getUTCMonth() === 0 && day.getUTCDate() === 1 };
}

function set(node, text) { if (node.textContent !== text) node.textContent = text; }
function buttons() { cast.disabled = rehearse.disabled = closed || busy; }

function tick() {
  const at = now(), { since, left, newYear } = clock(at), open = since < WINDOW;
  const s = Math.ceil((open ? WINDOW - since : left) / 1000);
  set(countdown, [s / 3600, s / 60 % 60, s % 60].map(n => String(Math.floor(n)).padStart(2, "0")).join(":"));
  set(until, open ? t("Пора! Осталось {n} с.", { n: s }) : zone() === "120" ? t("до полуночи в Калининграде") : zone() === "180" ? t("до полуночи по Москве") : zone() === "300" ? t("до полуночи в Алматы") : t("до полуночи по часам телефона"));
  countdown.classList.toggle("open", open);
  countdown.hidden = until.hidden = closed || (!festive.hidden && newYear && !open); // год уже наступил: ждать нечего
  // во время распада огоньки гаснут вместе с ударами колокола, иначе вместе с окном в 12 секунд
  const gone = burning ? Math.floor((Date.now() - burning) / 1000) : open ? 12 - s : 0;
  lights.classList.toggle("idle", !open && !burning);
  lamps.forEach((lamp, i) => lamp.classList.toggle("off", i >= 12 - gone));
  sure.classList.toggle("now", open); // полночь настала: вопрос гаснет, но кнопки не уезжают из-под пальца
  if (closed !== at >= closes) { closed = !closed; shut.hidden = !closed; if (closed) sure.hidden = true; buttons(); }
}

// Часы телефона могут врать: сверяем с заголовком Date. Нет сети: идём по часам телефона.
let measured = Infinity; // за сколько пришёл ответ, которому поверили
async function sync() {
  for (let i = 0; i < 3; i++) {
    try {
      const a = Date.now(), r = await fetch("/health", { cache: "no-store", signal: AbortSignal.timeout?.(6000) }), b = Date.now();
      const server = Date.parse(r.headers.get("date")), rtt = b - a;
      if (!server) continue;
      const off = server + 1000 - (a + b) / 2; // целые секунды, и сервер обновляет их раз в секунду
      if (rtt > measured && Math.abs(off - skew) <= 2000 + rtt / 2) continue; // замер хуже прежнего и ничего не меняет
      measured = rtt; skew = Math.abs(off) > 2000 + rtt / 2 ? off : 0;
      tick();
    } catch { /* следующая попытка */ }
  }
}

// Пока ждём полночь, экран не должен гаснуть.
let lock;
async function awake() {
  try { if (!lock || lock.released) lock = await navigator.wakeLock?.request("screen"); } catch { /* браузер не разрешил */ }
}

// ---------- сервер: только шифр ----------
const sleep = ms => new Promise(ok => setTimeout(ok, ms));
const any = s => s[Math.floor(Math.random() * s.length)];

async function send(text) {
  const plain = new TextEncoder().encode(text);
  if (plain.length > LIMIT) return "big";
  let id;
  try {
    // Ключ нельзя извлечь даже отсюда, он нигде не лежит и пропадает вместе с этой функцией.
    const key = await crypto.subtle.generateKey({ name: "AES-GCM", length: 256 }, false, ["encrypt"]);
    const iv = crypto.getRandomValues(new Uint8Array(12));
    const sealed = new Uint8Array(await crypto.subtle.encrypt({ name: "AES-GCM", iv }, key, plain));
    plain.fill(0);
    const body = new Uint8Array(12 + sealed.length);
    body.set(iv); body.set(sealed, 12);
    const r = await fetch("/api/wish", { method: "POST", headers: { "Content-Type": "application/octet-stream" }, body, signal: AbortSignal.timeout?.(45000) });
    if (!r.ok) return "refused";
    ({ id } = await r.json());
  } catch { return "lost"; }
  await sleep(12500);
  for (let i = 0; i < 4; i++) {
    try {
      const r = await fetch("/api/wish/" + id, { cache: "no-store", signal: AbortSignal.timeout?.(6000) });
      if ((await r.json()).erased) return "erased";
    } catch { /* спросим ещё раз */ }
    await sleep(1500);
  }
  return "unsure";
}

const answer = verdict => ({
  erased: t("Стёрто с сервера."),
  unsure: t("Шифр дошёл до сервера, но подтверждения стирания нет."),
  lost: t("Связи нет: до сервера желание, похоже, не дошло."),
  refused: t("Сервер не принял желание: до него оно не дошло."),
  big: t("Оно слишком большое для сервера и растворилось только на телефоне."),
})[verdict];

// ---------- звук: всё синтезируется здесь, качать нечего ----------
let audio, master, loud = true;
function tone(freq, at, long, volume) {
  const osc = audio.createOscillator(), gain = audio.createGain();
  osc.frequency.value = freq;
  gain.gain.setValueAtTime(.0001, at);
  gain.gain.exponentialRampToValueAtTime(volume, at + .012);
  gain.gain.exponentialRampToValueAtTime(.0001, at + long);
  osc.connect(gain).connect(master); osc.start(at); osc.stop(at + long + .05);
}
function rustle(at, long) {
  const buffer = audio.createBuffer(1, Math.floor(audio.sampleRate * long), audio.sampleRate), data = buffer.getChannelData(0);
  for (let i = 0; i < data.length; i++) data[i] = Math.random() < .02 ? Math.random() * 2 - 1 : (Math.random() - .5) * .25;
  const source = audio.createBufferSource(), filter = audio.createBiquadFilter(), gain = audio.createGain();
  source.buffer = buffer; filter.type = "bandpass"; filter.frequency.value = 3200;
  gain.gain.setValueAtTime(.0001, at);
  gain.gain.exponentialRampToValueAtTime(.12, at + 2.5);
  gain.gain.exponentialRampToValueAtTime(.0001, at + long);
  source.connect(filter).connect(gain).connect(master); source.start(at);
}
// Звать только прямо из нажатия, иначе телефон звук не включит.
function play() {
  try {
    if (navigator.audioSession) navigator.audioSession.type = "playback"; // iPhone в беззвучном режиме иначе молчит
    audio ??= new (window.AudioContext || window.webkitAudioContext)();
    audio.resume();
    master?.disconnect();
    master = audio.createGain(); master.gain.value = loud ? .6 : 0; master.connect(audio.destination);
    const start = audio.currentTime + .05;
    for (let i = 0; i < 12; i++) [[392, .3], [784, .12], [941, .08], [1176, .05]].forEach(([f, v]) => tone(f, start + i, .95, v)); // колокол
    rustle(start, 11.8);
    [523.25, 659.25, 783.99, 1046.5, 1318.5].forEach((f, i) => tone(f, start + 12 + i * .15, 1.8, .2)); // перезвон в конце
  } catch { /* без звука всё остальное работает так же */ }
}

// ---------- растворение ----------
async function dissolve(text) {
  const mine = ++turn; // настоящее желание прерывает репетицию
  clearInterval(noise);
  dust.getAnimations?.().forEach(a => a.cancel());
  festive.hidden = true; sparks.textContent = "";
  dust.textContent = ""; dust.hidden = false; slip.classList.add("burning");
  burning = Date.now();
  const whole = sleep(WINDOW);
  if (still.matches) {
    dust.textContent = text;
    dust.animate([{ opacity: 1 }, { opacity: 0 }], { duration: WINDOW, fill: "forwards" });
    await whole;
  } else {
    const letters = [];
    for (const piece of text.split(/(\s+)/)) {
      if (!piece.trim()) { dust.append(piece); continue; }
      const word = el("span", { className: "word" });
      for (const sign of piece) { const s = el("span", { textContent: sign }); word.append(s); letters.push(s); }
      dust.append(word);
    }
    noise = setInterval(() => letters.forEach(s => { if (!s.className && Math.random() < .35) s.textContent = any(GLYPHS); }), 90);
    await Promise.all([whole, ...letters.map(async s => {
      await sleep(2500 + Math.random() * 7000);
      if (mine !== turn) return;
      s.textContent = any(ASH); s.className = "ash";
      const to = `translate(${(Math.random() - .5) * 60}px, ${30 + Math.random() * 90}px) rotate(${(Math.random() - .5) * 180}deg)`;
      await s.animate([{ transform: "none", opacity: 1 }, { transform: to, opacity: 0 }], { duration: 1400 + Math.random() * 900, easing: "cubic-bezier(.3,0,.7,1)", fill: "forwards" }).finished.catch(() => {});
    })]);
  }
  if (mine !== turn) return false;
  clearInterval(noise); burning = 0;
  dust.getAnimations?.().forEach(a => a.cancel());
  dust.textContent = ""; dust.hidden = true; slip.classList.remove("burning");
  return true;
}

// Финал: крупное поздравление и салют из того же пепла.
function celebrate() {
  const mine = turn;
  festive.hidden = false;
  festive.animate([{ opacity: 0, transform: still.matches ? "none" : "scale(.6)" }, { opacity: 1, transform: "none" }], { duration: still.matches ? 1500 : 800, easing: "ease-out" });
  festive.scrollIntoView({ block: "center", behavior: still.matches ? "auto" : "smooth" });
  if (still.matches) return;
  const reach = Math.min(170, innerWidth * .4);
  [0, 1700, 3400].forEach((wait, n) => setTimeout(() => {
    if (mine !== turn) return;
    for (let i = 0; i < 34; i++) {
      const angle = Math.PI * 2 * i / 34 + Math.random() * .25, far = reach * (.45 + Math.random() * .55);
      const x = Math.cos(angle) * far + (n - 1) * 24, y = Math.sin(angle) * far * .8;
      const spark = el("i", { textContent: any(SPARKS) });
      sparks.append(spark);
      spark.animate([{ transform: "translate(0, 0) scale(1.5)", opacity: 1 }, { transform: `translate(${x}px, ${y}px)`, opacity: 1, offset: .55 }, { transform: `translate(${x}px, ${y + 55}px) scale(.4)`, opacity: 0 }], { duration: 2200, easing: "ease-out", fill: "forwards" })
        .finished.catch(() => {}).then(() => spark.remove());
    }
  }, wait));
}

// Рассыпаем только то, что видно в поле: сто тысяч букв повесили бы телефон.
function visible(text) {
  if (text.length <= 300 && text.split("\n").length <= 6) return text;
  const from = Math.floor(text.length * field.scrollTop / field.scrollHeight) || 0;
  return text.slice(from, from + 300).split("\n").slice(0, 6).join("\n");
}

function say(text, line = done) { line.textContent = text; line.hidden = !text; }

async function burn() {
  let text = field.value.trim();
  if (busy || closed || !text) return;
  const { since, newYear } = clock(now()), hit = since < WINDOW; // попал или нет решает миг нажатия
  const shown = visible(text); // до очистки поля: потом прокрутка сбросится
  busy = true; buttons();
  const mine = ++casts;
  say("", fate);
  play();
  let verdict;
  const sending = send(text).then(x => { verdict = x; });
  text = ""; field.value = ""; field.readOnly = true; field.blur(); sure.hidden = true;
  say(hit ? t("Успели!") : "");
  navigator.vibrate?.(80);
  burst();
  await dissolve(shown);
  busy = false; field.readOnly = false; buttons();
  say(!hit ? t("Желание растворилось в цифровом шуме.") : t("Успели! Желание растворилось в цифровом шуме.") + (newYear ? " " + t("С Новым годом!") : ""));
  say(verdict ? answer(verdict) : t("Жду ответ сервера…"), fate);
  celebrate();
  await sending;
  if (mine === casts) say(answer(verdict), fate);
}

cast.addEventListener("click", () => {
  if (!field.value.trim()) { say(t("Сначала напиши желание.")); field.focus(); return; }
  say("");
  if (clock(now()).since < WINDOW) return burn();
  field.blur(); sure.hidden = false; sure.scrollIntoView({ block: "nearest" }); // чтобы вопрос не остался под клавиатурой
});
$("#yes").addEventListener("click", burn);
$("#no").addEventListener("click", () => { sure.hidden = true; });
rehearse.addEventListener("click", async () => {
  say(""); sure.hidden = true;
  play();
  if (!await dissolve(t("Хочу, чтобы всё получилось"))) return;
  celebrate();
  say(t("Это репетиция. Желание не тронуто."));
});
mute.addEventListener("click", () => {
  loud = !loud;
  mute.textContent = loud ? t("Звук: вкл") : t("Звук: выкл");
  mute.setAttribute("aria-pressed", !loud);
  if (master) master.gain.value = loud ? .6 : 0;
});
field.addEventListener("input", () => { say(""); awake(); });
$$("input[name=zone]").forEach(radio => radio.addEventListener("change", () => { sure.hidden = true; tick(); }));
addEventListener("pagehide", () => { field.value = ""; }); // ушёл со страницы: желания нигде не осталось
addEventListener("beforeunload", e => { if (field.value.trim()) e.preventDefault(); }); // без сети перезагрузка стоила бы желания
addEventListener("online", sync);
document.addEventListener("visibilitychange", () => { tick(); if (!document.hidden) { awake(); sync(); } });
document.documentElement.classList.add("no-pull"); // свайп вниз не должен перезагружать страницу

// Всё, что понадобится потом, берём сразу: в полночь сети может не быть.
// образец: латиница, кириллица и казахские буквы, чтобы скачались все нужные куски шрифтов
const SAMPLE = "Aa0 \u0416\u0436 \u04d8\u0493\u049b\u04a3\u04e9\u04b1\u04af\u04bb \u00b7 \u00ab\u00bb";
for (const font of ["600 1em Tektur", "1em Onest", "600 1em 'JetBrains Mono'"]) document.fonts?.load(font, SAMPLE).catch(() => {});
tick();
buttons();
setInterval(tick, 100);
sync();
awake();
