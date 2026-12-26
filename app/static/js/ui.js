import { lang, t } from "./i18n.js";

export const $ = (s, r = document) => r.querySelector(s);
export const $$ = (s, r = document) => [...r.querySelectorAll(s)];

export function el(tag, props = {}, ...children) {
  const node = Object.assign(document.createElement(tag), props);
  node.append(...children.filter(c => c != null));
  return node;
}

export function show(node, on) { node.hidden = !on; }

export function fail(node, text) { node.textContent = text ?? ""; node.hidden = !text; }

let timer;
export function toast(text) {
  const box = $(".toast");
  box.textContent = text; box.classList.add("on");
  clearTimeout(timer); timer = setTimeout(() => box.classList.remove("on"), 2200);
}

export function toLogin() { location.href = "/login?next=" + encodeURIComponent(location.pathname); }

export async function api(method, url, body) {
  let r;
  try {
    r = await fetch(url, { method, headers: { "X-Lang": lang, ...(body && { "Content-Type": "application/json" }) }, body: body ? JSON.stringify(body) : undefined });
  } catch { throw new Error(t("Нет связи с сервером. Проверь интернет.")); }
  if (r.status === 401) { toLogin(); throw new Error(t("Нужно войти.")); }
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw Object.assign(new Error(data.error || t("Сервер ответил ошибкой.")), { admin: data.admin });
  return data;
}

export async function copy(text) {
  try { await navigator.clipboard.writeText(text); return true; } catch { /* старый браузер или http */ }
  const box = el("textarea", { value: text, className: "sr", readOnly: true });
  document.body.append(box); box.select();
  const ok = document.execCommand("copy"); box.remove();
  return ok;
}

export function size(n) {
  return n < 1048576 ? `${Math.max(1, Math.round(n / 1024))} КБ` : `${(n / 1048576).toFixed(1).replace(".", ",")} МБ`;
}

const plural = (n, one, few, many) => { const a = n % 10, b = n % 100; return a === 1 && b !== 11 ? one : a > 1 && a < 5 && (b < 12 || b > 14) ? few : many; };
export function life(sec) {
  if (sec === null) return t("постоянная");
  const m = Math.ceil(sec / 60), h = Math.round(sec / 3600), d = Math.round(sec / 86400);
  if (m < 90) return t("ещё {n} мин", { n: m });
  if (h < 48) return t(plural(h, "ещё {n} час", "ещё {n} часа", "ещё {n} часов"), { n: h });
  return t(plural(d, "ещё {n} день", "ещё {n} дня", "ещё {n} дней"), { n: d });
}
export const times = n => t(plural(n, "{n} открытие", "{n} открытия", "{n} открытий"), { n });

export const picked = (form, name) => form.elements[name].value;

// Адрес со знаком сайта: косая черта нарисована дорожкой.
export function drawAddress(link, a) {
  a.href = link.url; a.setAttribute("aria-label", link.short);
  a.classList.toggle("long", link.code.length > 8);
  const cut = link.short.indexOf("/"), slash = document.querySelector(".brand .slash").cloneNode(true);
  slash.querySelector("path").setAttribute("pathLength", "100");
  a.replaceChildren(link.short.slice(0, cut), slash, link.code);
}

export function dropzone(drop, input, take) {
  input.addEventListener("change", () => { if (input.files.length) take([...input.files]); input.value = ""; });
  let depth = 0;
  addEventListener("dragenter", e => { if (e.dataTransfer?.types.includes("Files")) { depth++; drop.classList.add("over"); } });
  addEventListener("dragleave", () => { if (--depth <= 0) { depth = 0; drop.classList.remove("over"); } });
  addEventListener("dragover", e => { if (e.dataTransfer?.types.includes("Files")) e.preventDefault(); });
  addEventListener("drop", e => {
    if (!e.dataTransfer?.files.length) return;
    e.preventDefault(); depth = 0; drop.classList.remove("over"); take([...e.dataTransfer.files]);
  });
  addEventListener("paste", e => { const f = [...(e.clipboardData?.files ?? [])]; if (f.length) { e.preventDefault(); take(f); } });
}

// Отправка файлов в обработчик. XHR вместо fetch: только он показывает, сколько уже ушло.
export function process(op, files, params, { sent, signal } = {}) {
  return new Promise((ok, no) => {
    const form = new FormData(), x = new XMLHttpRequest();
    form.append("params", JSON.stringify(params));
    for (const f of files) form.append("files", f, f.name || t("картинка.png"));
    x.open("POST", "/api/files/" + op); x.responseType = "blob"; x.setRequestHeader("X-Lang", lang);
    x.upload.onprogress = e => sent?.(e.lengthComputable ? e.loaded / e.total : 0);
    x.upload.onload = () => sent?.(1);
    x.onerror = () => no(new Error(t("Связь прервалась. Попробуй ещё раз.")));
    x.onabort = () => no(new DOMException("", "AbortError"));
    x.onload = async () => {
      if (x.status === 401) { toLogin(); return; }
      if (x.status !== 200) {
        let text = t("Сервер ответил ошибкой.");
        if (x.status === 413) text = t("Файл больше, чем разрешено.");
        try { text = JSON.parse(await x.response.text()).error || text; } catch { /* не JSON */ }
        no(new Error(text)); return;
      }
      const head = x.getResponseHeader("Content-Disposition") ?? "";
      const name = /filename\*=utf-8''([^;]+)/i.exec(head)?.[1] ?? /filename="([^"]+)"/.exec(head)?.[1] ?? "file";
      ok({ blob: x.response, name: decodeURIComponent(name), notes: decodeURIComponent(x.getResponseHeader("X-Notes") ?? "") });
    };
    signal?.addEventListener("abort", () => x.abort());
    x.send(form);
  });
}

export function save(blob, name) {
  const url = URL.createObjectURL(blob);
  el("a", { href: url, download: name }).click();
  setTimeout(() => URL.revokeObjectURL(url), 60000);
}
