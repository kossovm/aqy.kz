import { $, $$, dropzone, el, fail, process, show, size, toast } from "./ui.js";
import { t } from "./i18n.js";

const spec = JSON.parse($("#app").dataset.spec), form = $("#form"), list = $("#files"), sheet = $("#pages");
const allowed = spec.accept.split(",").filter(x => x.startsWith("."));
let files = [], stop = null, link = "", id = 0;

// ---------- настройки, описанные на сервере ----------
function field(f) {
  const key = "f-" + f.key;
  if (f.type === "radio") return el("fieldset", {}, el("legend", { textContent: f.label }), el("div", { className: "picks" },
    ...f.options.map(([value, name], i) => el("label", {}, el("input", { type: "radio", name: f.key, value, defaultChecked: f.value === undefined ? i === 0 : f.value === value }), name))));
  if (f.type === "check") return el("label", { className: "check" }, el("input", { type: "checkbox", name: f.key }), f.label);
  const input = f.type === "select" ? el("select", { name: f.key, id: key }, ...f.options.map(([value, textContent]) => el("option", { value, textContent })))
    : el("input", { type: f.type === "password" ? "text" : f.type, name: f.key, id: key, value: f.value ?? "", placeholder: f.placeholder ?? "", autocomplete: "off", spellcheck: false, required: !!f.required });
  if (f.min !== undefined) { input.min = f.min; input.max = f.max; input.value = f.value; }
  return el("div", { className: "field" }, el("label", { htmlFor: key, textContent: f.label }), input);
}
const fields = spec.fields.map(f => ({ f, node: field(f) }));
$("#fields").append(...fields.map(x => x.node)); show($("#fields"), fields.length);
function params() {
  const p = {};
  for (const { f } of fields) {
    const c = form.elements[f.key];
    p[f.key] = f.type === "check" ? c.checked : f.number || f.type === "number" || f.type === "range" ? Number(c.value) : c.value;
  }
  return p;
}
function visible() { const p = params(); for (const { f, node } of fields) if (f.show) show(node, Object.entries(f.show).every(([k, v]) => v.includes(p[k]))); }
form.addEventListener("input", visible); visible();

// ---------- файлы ----------
function draw() {
  $("#drop").classList.toggle("small", files.length > 0); show(list, files.length);
  list.replaceChildren(...files.map((x, i) => { const li = el("li", {}, spec.many ? el("span", { className: "n", textContent: i + 1 }) : null, el("span", { className: "name", textContent: x.file.name }), el("span", { className: "size", textContent: size(x.file.size) }),
    el("button", { type: "button", className: "mini bad", textContent: t("Убрать"), ariaLabel: t("Убрать {name}", { name: x.file.name }), onclick: () => { files = files.filter(y => y !== x); draw(); } })); li.dataset.id = x.id; return li; }));
  show(form, files.length >= (spec.min ?? 1) && spec.special !== "pages");
  if (files.length && files.length < (spec.min ?? 1)) fail($("#error"), t("Добавь ещё хотя бы один файл.")); else fail($("#error"));
  if (spec.special === "pages") { show(sheet, false); if (files.length) thumbs(); }
}
function take(incoming) {
  const good = incoming.filter(f => allowed.some(x => f.name.toLowerCase().endsWith(x)) || (f.type.startsWith("image/") && spec.accept.includes(".png")));
  if (good.length < incoming.length) toast(t(good.length ? "Лишние файлы пропустил" : "Такой файл сюда не подходит"));
  if (!good.length) return;
  show($("#ready"), false);
  if (files.length + good.length > 100) return toast(t("Не больше 100 файлов за раз"));
  const next = good.map(file => ({ file, id: String(++id) }));
  files = spec.many ? [...files, ...next] : next.slice(0, 1);
  draw();
}
dropzone($("#drop"), $("#file"), take);
addEventListener("DOMContentLoaded", () => {
  const common = { animation: 130, delay: 150, delayOnTouchOnly: true, filter: "button", preventOnFilter: false };
  if (spec.many) Sortable.create(list, { ...common, onEnd: () => { files = $$("li", list).map(li => files.find(x => x.id === li.dataset.id)); draw(); } });
  if (spec.special === "pages") Sortable.create(sheet, common);
});

// ---------- страницы ----------
async function thumbs() {
  const mine = files[0];
  busy(t("Готовлю миниатюры"));
  try {
    const r = await process("preview", [mine.file], {}, { signal: stop.signal, sent: progress });
    if (files[0] !== mine) return;
    const { pages } = JSON.parse(await r.blob.text());
    sheet.replaceChildren(...pages.map((src, i) => {
      let turn = 0;
      const li = el("li", {}, el("div", { className: "thumb" }, el("img", { src, alt: t("Страница {n}", { n: i + 1 }), draggable: false })),
        el("div", { className: "row" }, el("span", { textContent: i + 1 }),
          el("button", { type: "button", className: "mini", textContent: "↻", ariaLabel: t("Повернуть страницу {n}", { n: i + 1 }), title: t("Повернуть"), onclick: () => { turn = (turn + 90) % 360; li.dataset.turn = turn; li.firstChild.className = "thumb r" + turn; } }),
          el("button", { type: "button", className: "mini bad", textContent: "✕", ariaLabel: t("Удалить страницу {n}", { n: i + 1 }), title: t("Удалить"), onclick: () => { li.remove(); show(form, sheet.children.length); } })));
      li.dataset.page = i; li.dataset.turn = 0; return li;
    }));
    show(sheet, true); show(form, true);
  } catch (e) { if (e.name !== "AbortError") fail($("#error"), e.message); }
  show($("#progress"), false);
}

// ---------- работа ----------
function busy(text) { stop?.abort(); stop = new AbortController(); fail($("#error")); show($("#ready"), false); show($("#progress"), true); $("#stage").textContent = text; $("#stage").dataset.text = text; $("#wire").classList.remove("busy"); }
function progress(part) {
  const done = part >= 1;
  $("#wire").classList.toggle("busy", done);
  $("#wire .on").style.strokeDasharray = done ? "" : `${part * 100} 200`;
  $("#stage").textContent = done ? $("#stage").dataset.text : t("Отправляю: {n}%", { n: Math.round(part * 100) });
}
form.addEventListener("submit", async e => {
  e.preventDefault();
  const p = params();
  if (spec.special === "pages") p.order = $$("li", sheet).map(li => ({ p: +li.dataset.page, r: +li.dataset.turn }));
  busy(t("Обрабатываю")); show(form, false);
  try {
    const r = await process(spec.op, files.map(x => x.file), p, { signal: stop.signal, sent: progress });
    URL.revokeObjectURL(link); link = URL.createObjectURL(r.blob);
    Object.assign($("#save"), { href: link, download: r.name });
    $("#ready-name").textContent = r.name; $("#ready-note").textContent = [r.notes.replaceAll("\n", ". "), size(r.blob.size)].filter(Boolean).join(". ");
    show($("#ready"), true); $("#save").focus();
  } catch (err) { if (err.name !== "AbortError") fail($("#error"), err.message); }
  show($("#progress"), false); show(form, true);
});
$("#stop").addEventListener("click", () => stop?.abort());
$("#again").addEventListener("click", () => { files = []; show($("#ready"), false); show(form, false); draw(); $("#file").click(); });
