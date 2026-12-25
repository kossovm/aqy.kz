import { burst } from "./board.js";
import { $, api, copy, el, fail, life, times, toast } from "./ui.js";

const list = $("#links"), form = $("#new");
let busy = false;

const readable = x => { if (x.kind !== "url") return x.head; try { return decodeURI(x.head); } catch { return x.head; } };
const button = (text, onclick, bad) => el("button", { type: "button", className: "mini" + (bad ? " bad" : ""), textContent: text, onclick });

function row(x) {
  const li = el("li"), body = el("span", { className: "body" }), acts = el("span", { className: "acts" });
  const url = "/api/links/" + x.code;
  body.textContent = body.title = x.locked ? "Под паролем" : readable(x).replace(/\s+/g, " ").slice(0, 200);
  const change = async (fields, done) => { try { li.replaceWith(row(await api("PATCH", url, fields))); toast(done); } catch (e) { toast(e.message); } };
  const kill = button("Удалить", async () => {
    // Вместо окна подтверждения: второй клик по той же кнопке.
    if (kill.textContent === "Удалить") { kill.textContent = "Точно?"; setTimeout(() => (kill.textContent = "Удалить"), 2500); return; }
    try { await api("DELETE", url); li.remove(); count(); } catch (e) { toast(e.message); }
  }, true);
  const edit = button("Изменить", () => {
    const input = el("input", { type: "text", value: x.head, ariaLabel: "Новая цель для " + x.short, spellcheck: false });
    const save = () => change({ target: input.value }, "Адрес ведёт на новую цель");
    input.addEventListener("keydown", e => { if (e.key === "Enter") save(); if (e.key === "Escape") li.replaceWith(row(x)); });
    body.replaceChildren(input); acts.replaceChildren(button("Сохранить", save), button("Отмена", () => li.replaceWith(row(x)))); input.focus(); input.select();
  });
  acts.append(button("Копировать", async () => toast(await copy(x.url) ? "Адрес скопирован" : "Не вышло скопировать")), ...(x.note ? [] : [edit]),
    ...(x.left === null ? [] : [button("Навсегда", () => change({ ttl: "never" }, "Теперь постоянная"))]), kill);
  li.append(el("a", { className: "code", href: x.url, target: "_blank", rel: "noopener", textContent: "/" + x.code, title: x.short }), body,
    el("span", { className: "life", textContent: [life(x.left), x.once ? "одноразовая" : times(x.views)].join(", ") }), acts);
  return li;
}
function count() { $("#empty").textContent = list.children.length ? `Живых: ${list.children.length}. Просроченные убираются сами.` + (list.children.length >= 1900 ? " Показаны только последние 2000." : "") : "Пока ни одной."; }

async function load() {
  if (busy || list.querySelector("input")) return;
  busy = true;
  try { list.replaceChildren(...(await api("GET", "/api/links")).map(row)); count(); } catch (e) { fail($("#error"), e.message); }
  busy = false;
}

form.addEventListener("input", () => { $("#length").disabled = !!$("#custom").value.trim(); });
form.addEventListener("submit", async e => {
  e.preventDefault(); fail($("#error"));
  const custom = $("#custom").value.trim();
  $("#go").disabled = true;
  try {
    const x = await api("POST", "/api/links", { content: $("#content").value, ttl: $("#ttl").value, address: custom ? "custom" : $("#length").value, custom, admin: true });
    list.prepend(row(x)); count(); burst();
    $("#content").value = $("#custom").value = ""; $("#length").disabled = false; $("#content").focus();
    toast(await copy(x.url) ? `${x.short} скопирован` : x.short);
  } catch (err) { fail($("#error"), err.message); }
  $("#go").disabled = false;
});
$("#content").addEventListener("keydown", e => { if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); form.requestSubmit(); } });
load();
addEventListener("visibilitychange", () => { if (!document.hidden) load(); });
