// Желание под куранты: цифровая записка, которую сжигают. Оно живёт только в поле на телефоне:
// здесь нет ни отправки, ни хранилища. Единственный запрос уходит при загрузке, чтобы сверить часы.
import { $, $$, el } from "./ui.js";
import { t } from "./i18n.js";
import { burst } from "./board.js";

const WINDOW = 12000, DAY = 864e5, GLYPHS = "#%&@$*+=<>/\\|01{}[]?!^~;", ASH = "·.,':";
const field = $("#wish"), dust = $("#dust"), slip = $("#slip"), sure = $("#sure"), done = $("#done"), cast = $("#cast"), rehearse = $("#rehearse");
const countdown = $("#countdown"), until = $("#until"), lights = $("#lights"), lamps = $$("i", lights);
const still = matchMedia("(prefers-reduced-motion: reduce)");
let skew = 0, turn = 0, noise = 0, burning = false;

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

function tick() {
  const { since, left } = clock(now()), open = since < WINDOW;
  const s = Math.ceil((open ? WINDOW - since : left) / 1000);
  set(countdown, [s / 3600, s / 60 % 60, s % 60].map(n => String(Math.floor(n)).padStart(2, "0")).join(":"));
  set(until, open ? t("Пора! Осталось {n} с.", { n: s }) : zone() === "120" ? t("до полуночи в Калининграде") : zone() === "180" ? t("до полуночи по Москве") : zone() === "300" ? t("до полуночи в Алматы") : t("до полуночи по часам телефона"));
  countdown.classList.toggle("open", open);
  lights.classList.toggle("idle", !open);
  lamps.forEach((lamp, i) => lamp.classList.toggle("off", open && i >= s));
  sure.classList.toggle("now", open); // полночь настала: вопрос гаснет, но кнопки не уезжают из-под пальца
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

// ---------- растворение ----------
const sleep = ms => new Promise(ok => setTimeout(ok, ms));
const any = s => s[Math.floor(Math.random() * s.length)];

async function dissolve(text) {
  const mine = ++turn; // настоящее желание прерывает репетицию
  clearInterval(noise);
  dust.getAnimations?.().forEach(a => a.cancel());
  dust.textContent = ""; dust.hidden = false; slip.classList.add("burning");
  if (still.matches) {
    dust.textContent = text;
    await dust.animate([{ opacity: 1 }, { opacity: 0 }], { duration: 3000, fill: "forwards" }).finished.catch(() => {});
  } else {
    const letters = [];
    for (const piece of text.split(/(\s+)/)) {
      if (!piece.trim()) { dust.append(piece); continue; }
      const word = el("span", { className: "word" });
      for (const sign of piece) { const s = el("span", { textContent: sign }); word.append(s); letters.push(s); }
      dust.append(word);
    }
    noise = setInterval(() => letters.forEach(s => { if (Math.random() < .5) s.textContent = any(GLYPHS); }), 70);
    await sleep(1100);
    if (mine !== turn) return false;
    clearInterval(noise);
    await Promise.all(letters.map(s => {
      s.textContent = any(ASH); s.className = "ash";
      const to = `translate(${(Math.random() - .5) * 60}px, ${30 + Math.random() * 90}px) rotate(${(Math.random() - .5) * 180}deg)`;
      return s.animate([{ transform: "none", opacity: 1 }, { transform: to, opacity: 0 }], { duration: 1400 + Math.random() * 900, delay: Math.random() * 300, easing: "cubic-bezier(.3,0,.7,1)", fill: "forwards" }).finished.catch(() => {});
    }));
  }
  if (mine !== turn) return false;
  dust.getAnimations?.().forEach(a => a.cancel());
  dust.textContent = ""; dust.hidden = true; slip.classList.remove("burning");
  return true;
}

// Рассыпаем только то, что видно в поле: сто тысяч букв повесили бы телефон.
function visible(text) {
  if (text.length <= 300 && text.split("\n").length <= 6) return text;
  const from = Math.floor(text.length * field.scrollTop / field.scrollHeight) || 0;
  return text.slice(from, from + 300).split("\n").slice(0, 6).join("\n");
}

function say(text) { done.textContent = text; done.hidden = !text; }

async function burn() {
  const text = field.value.trim();
  if (burning || !text) return;
  const { since, newYear } = clock(now()), hit = since < WINDOW; // попал или нет решает миг нажатия
  const shown = visible(text); // до очистки поля: потом прокрутка сбросится
  burning = true; cast.disabled = rehearse.disabled = true;
  field.value = ""; field.readOnly = true; field.blur(); sure.hidden = true; say("");
  navigator.vibrate?.(80);
  burst();
  await dissolve(shown);
  burning = false; cast.disabled = rehearse.disabled = false; field.readOnly = false;
  say(!hit ? t("Желание растворилось в цифровом шуме.") : t("Успели! Желание растворилось в цифровом шуме.") + (newYear ? " " + t("С Новым годом!") : ""));
}

cast.addEventListener("click", () => {
  if (!field.value.trim()) { say(t("Сначала напиши желание.")); field.focus(); return; }
  say("");
  if (clock(now()).since < WINDOW) burn(); else sure.hidden = false;
});
$("#yes").addEventListener("click", burn);
$("#no").addEventListener("click", () => { sure.hidden = true; });
rehearse.addEventListener("click", async () => {
  say(""); sure.hidden = true;
  if (await dissolve(t("Хочу, чтобы всё получилось"))) say(t("Это репетиция. Желание не тронуто."));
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
setInterval(tick, 100);
sync();
awake();
cast.disabled = rehearse.disabled = false;
