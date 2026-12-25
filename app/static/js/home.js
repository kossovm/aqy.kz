import { burst } from "./board.js";
import { $, api, copy, drawAddress, el, fail, life, picked, show, toast } from "./ui.js";
import { build, paint } from "./qr-core.js";

const form = $("#maker"), content = $("#content"), note = $("#kind").textContent;
let made = null;

const looksLikeUrl = t => !/\s/.test(t) && (/^https?:\/\/\S+$/i.test(t) || /^([\w-]+\.)+[^\W\d_]{2,24}(:\d+)?([/?#]\S*)?$/u.test(t));

function refresh() {
  content.style.height = "auto"; content.style.height = content.scrollHeight + 3 + "px";
  const text = content.value.trim(), kind = $("#address-kind").value, url = looksLikeUrl(text);
  show($("#custom-box"), kind === "custom");
  show($("#password"), $("#lock").checked);
  const forever = picked(form, "term") === "forever";
  show($("#ttl-box"), !forever);
  $('#address-kind [value="short"]').textContent = forever ? "3 символа" : "2 символа";
  let line = note;
  if (text) {
    line = url ? "Это ссылка: адрес сразу перекинет на неё." : `Это текст, знаков: ${text.length}. По адресу откроется страница с ним.`;
    if (!url && kind === "short" && !$("#lock").checked) line += " Такой адрес легко подобрать, для личного поставь пароль или длинный адрес.";
  }
  if ($("#lock").checked) line += " Содержимое зашифруется паролем: забудешь его, и открыть не сможешь даже ты.";
  $("#kind").textContent = line;
}

function data() {
  return { content: content.value, ttl: picked(form, "term") === "forever" ? "never" : $("#ttl").value, address: $("#address-kind").value, custom: $("#custom").value,
    password: $("#lock").checked ? $("#password").value : "", once: $("#once").checked };
}

async function submit() {
  fail($("#error"));
  if (!content.value.trim()) { content.focus(); return; }
  if ($("#lock").checked && !$("#password").value) { $("#password").focus(); return fail($("#error"), "Напиши пароль или сними галочку."); }
  $("#go").disabled = true;
  try {
    made = await api("POST", "/api/links", data());
    try { sessionStorage.removeItem("draft"); } catch { /* хранилище закрыто */ }
    drawAddress(made, $("#address"));
    $("#about").textContent = [made.kind === "url" ? "Ссылка" : "Текст", life(made.left), made.locked && "под паролем", made.once && "откроется один раз"].filter(Boolean).join(", ");
    show($("#made"), true);
    burst();
    await paint(build(made.url, { dots: "circle", eye: "#7a3df2" }), $("#qr"));
    if (await copy(made.url)) toast("Адрес скопирован");
  } catch (e) {
    fail($("#error"), e.message);
    if (e.admin) { // введённое, кроме пароля, не теряем: после входа оно вернётся в форму
      try { sessionStorage.setItem("draft", JSON.stringify({ ...data(), password: "", lock: $("#lock").checked })); } catch { /* хранилище закрыто */ }
      $("#error").append(". ", el("a", { href: "/login?next=/", textContent: "Войти" }));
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
$("#copy").addEventListener("click", async () => toast(await copy(made.url) ? "Адрес скопирован" : "Скопируй адрес вручную"));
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
