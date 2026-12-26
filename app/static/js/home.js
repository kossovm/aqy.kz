import { burst } from "./board.js";
import { $, api, copy, drawAddress, el, fail, life, picked, show, toast } from "./ui.js";
import { build, paint } from "./qr-core.js";
import { t } from "./i18n.js";

const form = $("#maker"), content = $("#content"), short = $('#address-kind [value="short"]'), three = $('#address-kind [value="3"]');
let made = null;

const looksLikeUrl = s => !/\s/.test(s) && (/^https?:\/\/\S+$/i.test(s) || /^([\w-]+\.)+[^\W\d_]{2,24}(:\d+)?([/?#]\S*)?$/u.test(s));

function refresh() {
  content.style.height = "auto"; content.style.height = content.scrollHeight + 3 + "px";
  const forever = picked(form, "term") === "forever";
  show($("#ttl-box"), !forever);
  // Случайный адрес: временный из двух знаков или трёх, постоянный только из трёх.
  short.textContent = t(forever ? "3 символа" : "2 символа");
  if (forever) three.remove();
  else if (!three.isConnected) {  // вынутый пункт помнит, что был выбран, и при возврате перебил бы новый выбор
    const list = $("#address-kind"), chosen = list.value;
    short.after(three);
    if (chosen !== "short") list.value = chosen;
  }
  const text = content.value.trim(), kind = $("#address-kind").value, url = looksLikeUrl(text), lines = [];
  show($("#custom-box"), kind === "custom"); show($("#own"), kind === "custom");
  show($("#password"), $("#lock").checked);
  if (text) {
    lines.push(url ? t("Это ссылка: адрес сразу перекинет на неё.") : t("Это текст, знаков: {n}. По адресу откроется страница с ним.", { n: text.length }));
    if (!url && kind !== "long" && !$("#lock").checked) lines.push(t("Такой адрес легко подобрать, для личного поставь пароль или длинный адрес."));
  }
  if ($("#lock").checked) lines.push(t("Содержимое зашифруется паролем: забудешь его, и открыть не сможешь даже ты."));
  $("#kind").textContent = lines.join(" ");
}

function data() {
  return { content: content.value, ttl: picked(form, "term") === "forever" ? "never" : $("#ttl").value, address: $("#address-kind").value, custom: $("#custom").value,
    password: $("#lock").checked ? $("#password").value : "", once: $("#once").checked };
}

async function submit() {
  fail($("#error"));
  if (!content.value.trim()) { content.focus(); return; }
  if ($("#lock").checked && !$("#password").value) { $("#password").focus(); return fail($("#error"), t("Напиши пароль или сними галочку.")); }
  if ($("#address-kind").value === "custom" && !$("#custom").value.trim()) { $("#custom").focus(); return fail($("#error"), t("Напиши свой адрес или выбери случайный.")); }
  $("#go").disabled = true;
  try {
    made = await api("POST", "/api/links", data());
    try { sessionStorage.removeItem("draft"); } catch { /* хранилище закрыто */ }
    drawAddress(made, $("#address"));
    $("#about").textContent = [t(made.kind === "url" ? "Ссылка" : "Текст"), life(made.left), made.locked && t("под паролем"), made.once && t("откроется один раз")].filter(Boolean).join(", ");
    show($("#made"), true);
    burst();
    await paint(build(made.url, { dots: "circle", eye: "#7a3df2" }), $("#qr"));
    if (await copy(made.url)) toast(t("Адрес скопирован"));
  } catch (e) {
    fail($("#error"), e.message);
    if (e.admin) { // введённое, кроме пароля, не теряем: после входа оно вернётся в форму
      try { sessionStorage.setItem("draft", JSON.stringify({ ...data(), password: "", lock: $("#lock").checked })); } catch { /* хранилище закрыто */ }
      $("#error").append(". ", el("a", { href: "/login?next=/", textContent: t("Войти") }));
    }
  }
  $("#go").disabled = false;
}

form.addEventListener("submit", e => { e.preventDefault(); submit(); });
form.addEventListener("input", refresh);
content.addEventListener("keydown", e => {
  // Ссылку отправляет Enter, а в тексте он нужен для новой строки: там Ctrl+Enter.
  if (e.key === "Enter" && !e.shiftKey && !e.isComposing && (e.ctrlKey || e.metaKey || looksLikeUrl(content.value.trim()))) { e.preventDefault(); submit(); }
});
$("#copy").addEventListener("click", async () => toast(t(await copy(made.url) ? "Адрес скопирован" : "Скопируй адрес вручную")));
if (navigator.share) { show($("#share"), true); $("#share").addEventListener("click", () => navigator.share({ url: made.url }).catch(() => {})); }

try {
  const d = JSON.parse(sessionStorage.getItem("draft"));
  if (d && form.dataset.owner !== undefined) {
    sessionStorage.removeItem("draft");
    content.value = d.content; form.elements.term.value = d.ttl === "never" ? "forever" : "temp"; if (d.ttl !== "never") $("#ttl").value = d.ttl;
    if ([...$("#address-kind").options].some(o => o.value === d.address)) $("#address-kind").value = d.address;
    $("#custom").value = d.custom; $("#lock").checked = d.lock; $("#once").checked = d.once;
  }
} catch { /* хранилище закрыто или черновик испорчен */ }
refresh();
