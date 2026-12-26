// Терминал поверх портфолио, сделан как монитор порта: загрузочный лог, скорость в бодах,
// темы это цвета паяльной маски. Факты берёт прямо со страницы, своих копий не держит.
import { burst, pulses } from "./board.js";
import { $, $$, copy, el, life } from "./ui.js";
import { lang, t as local } from "./i18n.js";

const t = (ru, en, words) => (lang === "en" ? local(en, words) : local(ru, words)); // казахский находится по русской фразе
const box = $("#terminal"), out = $("#term-out"), input = $("#term-input"), still = matchMedia("(prefers-reduced-motion: reduce)");
let baud = 115200, queue = [], frame = 0, last = 0, budget = 0, booted = false;
const past = []; let cursor = 0;

// ---------- печать со скоростью порта: 10 бит на знак ----------
// Строка это массив кусков: "текст", ["b", "выделено"], ["a", "ссылка", "https://…"].
function wake() { if (!frame) { last = performance.now(); frame = requestAnimationFrame(pump); } }
let row = null, part = 0, node = null, done = 0;
function pump(now) {
  budget += still.matches ? 1e9 : (now - last) * baud / 10000; last = now;
  while (queue.length && budget >= 1) {
    const line = queue[0];
    if (!row) { row = el("div", { className: line.cls ?? "" }); out.append(row); part = 0; node = null; }
    if (part >= line.length) { queue.shift(); row = null; continue; }
    const piece = line[part], [tag, text, href] = Array.isArray(piece) ? piece : ["span", String(piece)];
    if (!node) { node = el(tag, href ? { href, rel: "noopener", target: href.startsWith("http") ? "_blank" : "" } : {}); row.append(node); done = 0; }
    const n = Math.min(text.length - done, Math.floor(budget));
    node.append(text.slice(done, done + n)); done += n; budget -= n;
    if (done >= text.length) { node = null; part++; }
  }
  budget %= 1;
  out.scrollTop = out.scrollHeight;
  frame = queue.length ? requestAnimationFrame(pump) : 0;
}
const say = (...parts) => { queue.push(parts); wake(); };
const gap = () => say("");
function wipe() { queue = []; row = node = null; out.replaceChildren(); }

// ---------- факты со страницы ----------
const txt = n => n?.textContent.replace(/\s+/g, " ").trim() ?? "";
const projects = () => $$(".cv article[id]");
const section = name => $$(".cv section").find(s => txt($("h2", s)) === name);
const heads = $$(".cv section h2").map(txt); // проекты, лидерство, награды, образование, навыки

function article(a, full) {
  const link = $(".role a", a), role = txt($(".role", a)).replace(link ? txt(link) : "\u0000", "").replace(/\.\s*$/, "");
  say(["b", txt($("h3", a))], $(".when", a) ? ["i", "  " + txt($(".when", a))] : "");
  if (role) say(["i", role]);
  if (!full) return;
  $$("p:not(.when, .role, .tech)", a).forEach(p => say("- " + txt(p)));
  if ($(".tech", a)) say(["i", txt($(".tech", a))]);
  if (link) say(["a", txt(link), link.href]);
}

// ---------- команды ----------
const calm = t("На устройстве включено «меньше движения», поэтому импульсов нет.", "Your device asks for reduced motion, so there are no pulses.");
const commands = {
  help: [["помощь", "көмек", "?"], t("список команд", "list commands"), () => {
    Object.entries(commands).filter(([, c]) => c[1]).forEach(([name, c]) => say(["b", name.padEnd(10)], c[1]));
    say(["i", t("Есть и те, которых нет в списке. Подумай как паяльщик.", "Some are not listed. Think like someone with a soldering iron.")]);
  }],
  about: [["обо", "туралы", "whoami"], t("кто это", "who is this"), () => { say(["b", txt($(".cv h1"))]); say(txt($(".lead"))); }],
  projects: [["проекты", "жобалар", "ls"], t("проекты, подробнее: open имя", "projects, details: open name"), () => {
    projects().forEach(a => article(a)); say(["i", t("Подробнее: ", "Details: ") + projects().map(a => "open " + a.id).join(", ")]);
  }],
  open: [["открой", "аш", "cat", "cd"], "", name => {
    const a = projects().find(x => x.id.startsWith((name || "?").toLowerCase()) || txt($("h3", x)).toLowerCase().startsWith((name || "?").toLowerCase()));
    a ? article(a, true) : say(t("Такого проекта нет. Есть: ", "No such project. Try: ") + projects().map(x => x.id).join(", "));
  }],
  lead: [["лидерство", "көшбасшылық"], t("инкубатор и хакатоны", "incubator and hackathons"), () => $$("article", section(heads[1])).forEach(a => article(a, true))],
  awards: [["награды", "марапаттар"], t("награды", "awards"), () => $$(".awards li").forEach(li => { const [medal, event, when] = [...li.children].map(txt); say(["b", medal.padEnd(10)], event, ["i", "  " + when]); })],
  education: [["учёба", "учеба", "оқу", "білім"], t("где учусь", "where I study"), () => $$("article", section(heads[3])).forEach(a => article(a, true))],
  skills: [["навыки", "дағдылар"], t("что умею", "what I can do"), () => $$(".cv dl div").forEach(d => { say(["b", txt($("dt", d))]); say(txt($("dd", d))); })],
  contact: [["контакты", "байланыс", "mail"], t("как связаться", "how to reach me"), () => new Map($$(".contacts a, .foot a[rel~=me]").map(a => [a.href, a])).forEach(a => say(["a", txt(a), a.href]))],
  theme: [["тема", "түс", "mask"], t("цвет платы: ", "board colour: ") + boardTheme.names.join(", "), name => {
    if (!name) name = boardTheme.names[(boardTheme.names.indexOf(boardTheme.get()) + 1) % boardTheme.names.length];
    say(boardTheme.set(name) ? t("Маска: ", "Solder mask: ") + name : t("Такой маски нет. Есть: ", "No such mask. Try: ") + boardTheme.names.join(", "));
  }],
  pulse: [["импульсы", "импульс", "импульстер", "ток"], t("импульсы на плате: от 0 до 10", "pulses on the board: 0 to 10"), n => {
    const known = /^\d+$/.test(n) && +n <= pulses.most;
    if (known) pulses.set(+n);
    const now = pulses.get();
    say(["b", "#".repeat(now) + ".".repeat(pulses.most - now)], ` ${now}/${pulses.most}`);
    if (!known) say(t("Напиши число от 0 до {most}, обычно {usual}. Например: pulse 8", "Pick a number from 0 to {most}, the default is {usual}. Example: pulse 8", pulses));
    else if (still.matches) say(calm);
    else if (!now) say(t("На плате тихо. Импульсы пойдут только от твоих действий.", "The board is quiet. Pulses will only answer what you do."));
    else if (now === pulses.most) say(t("Максимум. Предохранитель пока держит.", "Maximum. The fuse is holding, for now."));
  }],
  baud: [["бод"], t("скорость порта: 300, 9600, 115200", "port speed: 300, 9600, 115200"), n => {
    if (![300, 1200, 9600, 19200, 57600, 115200].includes(+n)) return say(t("Бывает 300, 1200, 9600, 19200, 57600, 115200.", "Pick 300, 1200, 9600, 19200, 57600 or 115200."));
    baud = +n; $("#term-baud").textContent = n;
    say(baud === 300 ? t("300 бод. Так звучал интернет твоих родителей.", "300 baud. Your parents' internet.") : `${n}, 8N1`);
  }],
  lang: [["язык", "тіл"], t("язык: kk, ru, en", "language: kk, ru, en"), name => {
    const a = $$(".bar a[hreflang]").find(x => x.hreflang === name?.toLowerCase());
    if (!a) return say(t("Напиши язык: ", "Pick a language: ") + $$(".bar a[hreflang]").map(x => "lang " + x.hreflang).join(", "));
    sessionStorage.setItem("term", "1"); a.click();
  }],
  clear: [["чисто", "тазала", "cls"], t("очистить экран", "clear the screen"), wipe],
  exit: [["выход", "шығу", "quit", "q", ":q", ":q!", ":wq"], t("закрыть", "close"), () => box.close()],

  // Дальше то, чего нет в help.
  kz: [["кз", "қз", "short", "замыкание"], "", () => {
    say(["b", t("КЗ!", "SHORT!")]);
    say(t("Короткое замыкание. Короткая ссылка. Казахстан. Домен выбирал себя сам.", "Short circuit. Short link. Kazakhstan. The domain picked itself."));
    burst(); if (!still.matches) { box.classList.remove("shorted"); void box.offsetWidth; box.classList.add("shorted"); }
  }],
  blink: [["мигни", "led"], "", () => { say(t("Hello, world для железа:", "Hello, world, hardware edition:")); say("digitalWrite(LED_BUILTIN, HIGH); delay(1000);"); let n = 0; const id = setInterval(() => { box.style.borderColor = n++ % 2 ? "" : "var(--spark)"; if (n > 7) { clearInterval(id); box.style.borderColor = ""; } }, still.matches ? 1000 : 400); }],
  solder: [["паяй", "smoke", "дым"], "", () => { say("    )  ("); say("   (   ) )"); say("    ) ( ("); say(t("Волшебный дым вышел. Обратно он не заходит.", "The magic smoke got out. It does not go back in.")); }],
  coffee: [["кофе"], "", () => { say("418 I'm a teapot"); say(t("Кофе варили кофейни с AqyPOS. Я только считал зёрна по FIFO.", "The coffee was made by the shops on AqyPOS. I just counted the beans, FIFO.")); }],
  ping: [["пинг"], "", () => { burst(); say(still.matches ? calm : t("Импульс ушёл. Посмотри на плату под окном.", "Pulse sent. Watch the board behind this window.")); }],
  sudo: [["su"], "", () => say(t("Прав нет. Зато есть паяльник.", "Permission denied. I do have a soldering iron, though."))],
  rm: [["format"], "", () => say(t("Дорожки медные. Удалить можно только ножом.", "The traces are copper. You would need a knife."))],
  reset: [["reboot", "перезагрузка"], "", () => { wipe(); boot(); }],
  hayshin: [[], "", () => say(t("Идею терминала подсмотрел тут: ", "Terminal idea spotted at "), ["a", "hayshin.dev", "https://hayshin.dev"])],
};
// ---------- /admin: свои ссылки прямо из терминала ----------
let waiting = null;
class Cancel extends Error {}
function ask(question, secret = false) {
  say(["i", question]);
  input.type = secret ? "password" : "text"; input.focus();
  return new Promise((ok, no) => { waiting = { ok, no, secret }; });
}
function answer(value) {
  const w = waiting; waiting = null; input.type = "text";
  echo(w.secret ? "•".repeat(8) : value);
  if (!w.secret && /^(отмена|болдырмау|cancel|exit|выход|шығу)$/i.test(value.trim())) w.no(new Cancel()); else w.ok(w.secret ? value : value.trim());
}
async function server(path, body) {
  let r;
  try { r = await fetch(path, body ? { method: "POST", headers: { "Content-Type": "application/json", "X-Lang": lang }, body: JSON.stringify(body) } : {}); } catch { throw new Error(t("Сервер не отвечает.", "The server is not responding.")); }
  const data = await r.json().catch(() => null);
  if (!data) throw new Error(t("Сервер не отвечает.", "The server is not responding."));
  return Object.assign(data, { status: r.status });
}
async function admin(line) {
  let [target, address, ttl] = line.split(/\s+/).filter(Boolean);
  try {
    const quick = !!target;
    target ||= await ask(t("Куда ведёт? Ссылка или текст. Передумал: отмена.", "Where to? A link or text. Changed your mind: cancel."));
    if (!target) return say(t("Пусто. Начни заново: /admin", "Empty. Start again: /admin"));
    address ??= quick ? "" : await ask(t("Адрес после {host}/ любой, от 1 до 64 символов. Пусто: 3 случайных, 2: два случайных, long: длинный.", "Address after {host}/, 1 to 64 characters. Empty: 3 random, 2: two random, long: a long one.", { host: location.host }));
    ttl ??= quick ? "" : await ask(t("Срок? Пусто: постоянная. Или 10m, 1h, 1d, 7d, 30d.", "How long? Empty: forever. Or 10m, 1h, 1d, 7d, 30d."));
    const kind = { "": "3", 2: "2", 3: "3", long: "long", длинный: "long", длинная: "long", ұзын: "long" }[address.toLowerCase()];
    const wish = { content: target, address: kind ?? "custom", custom: kind ? "" : address, ttl: ttl || "never", admin: true };
    let x = await server("/api/links", wish);
    if (x.admin) { // чужой сокращатель или что-то подозрительное: пропустит только владелец
      say(x.error);
      const me = await server("/api/login", { password: await ask(t("Пароль, или пустая строка, чтобы выйти:", "Password, or an empty line to quit:"), true) });
      if (!me.owner) return say(me.error);
      x = await server("/api/links", wish);
    }
    if (x.error) return say(x.error);
    say(["a", x.short, x.url], "  ", ["i", lang !== "en" ? life(x.left) : x.left === null ? "forever" : ttl]);
    burst();
    if (await copy(x.url)) say(["i", t("Скопировал. Ещё одну: /admin", "Copied. One more: /admin")]);
  } catch (e) { say(e instanceof Cancel ? t("Отменил.", "Cancelled.") : e.message); }
}
commands.admin = [["админ", "link", "ссылка", "сілтеме"], t("сделать ссылку со своим адресом", "make a link with your own address"), admin];

const names = Object.keys(commands), find = w => names.find(n => n === w || commands[n][0].includes(w));

function echo(line) { const l = [["b", "/ "], line]; l.cls = "cmd"; queue.push(l); wake(); }
function run(line) {
  line = line.trim().replace(/^\//, ""); // «/admin» и «admin» это одно и то же
  const [word = "", ...rest] = line.split(/\s+/), name = find(word.toLowerCase());
  echo(line);
  if (!word) return;
  if (name) return commands[name][2](rest.join(" "));
  const id = projects().find(a => a.id === word.toLowerCase());
  id ? article(id, true) : say(t("Не знаю «{word}». Набери help.", "Unknown command “{word}”. Type help.", { word }));
}

function boot() {
  const step = (name, value) => say(["i", name.padEnd(22, ".")], " ", value);
  say(["b", location.host], t("  загрузка", "  booting"));
  step(t("питание 3,3 В", "3.3 V rail"), t("есть", "ok"));
  step(t("короткое замыкание", "short circuit"), t("пока нет", "not yet"));
  step(heads[0].toLowerCase(), String(projects().length));
  step(heads[2].toLowerCase(), String($$(".awards li").length));
  gap(); say(t("Набери help или нажми кнопку ниже.", "Type help or tap a button below."));
}

function start() { if (!box.open) box.showModal(); if (!booted) { booted = true; boot(); } if (matchMedia("(pointer: fine)").matches) input.focus(); }

$("#open-terminal").hidden = false;
$("#open-terminal").addEventListener("click", start);
$("#term-close").addEventListener("click", () => box.close());
box.addEventListener("close", () => { waiting = null; input.type = "text"; input.value = ""; });
box.addEventListener("click", e => { if (e.target === box) box.close(); });
$("#term-form").addEventListener("submit", e => { e.preventDefault(); const v = input.value; input.value = ""; if (waiting) return answer(v); if (v.trim()) past.push(v); cursor = past.length; run(v); });
input.addEventListener("keydown", e => {
  if (e.key === "ArrowUp" || e.key === "ArrowDown") { e.preventDefault(); cursor = Math.max(0, Math.min(past.length, cursor + (e.key === "ArrowUp" ? -1 : 1))); input.value = past[cursor] ?? ""; }
  else if (e.key === "Tab" && input.value) { // подсказка по Tab, пустое поле Tab просто покидает
    const [w, arg] = input.value.split(/\s+/), pool = arg === undefined ? names.filter(n => commands[n][1] || n === "open") : w === "open" ? projects().map(a => a.id) : w === "theme" ? boardTheme.names : [];
    const hit = pool.filter(n => n.startsWith((arg ?? w).toLowerCase()));
    if (hit.length === 1) { e.preventDefault(); input.value = arg === undefined ? hit[0] + (["open", "theme", "pulse", "baud", "lang"].includes(hit[0]) ? " " : "") : `${w} ${hit[0]}`; }
    else if (hit.length) { e.preventDefault(); say(["i", hit.join("  ")]); }
  }
});
// На телефоне клавиатура съедает пол-экрана, поэтому главное доступно кнопками.
$("#term-keys").append(...["help", "projects", "awards", "skills", "contact", "theme", "kz"].map(n => el("button", { type: "button", textContent: n, onclick: () => { waiting = null; input.type = "text"; run(n); } })));
addEventListener("keydown", e => { if ((e.key === "`" || e.key === "~" || e.key === "ё") && !box.open && !e.target.closest("input, textarea")) { e.preventDefault(); start(); } });
if (location.hash === "#terminal" || sessionStorage.getItem("term")) { sessionStorage.removeItem("term"); start(); }
