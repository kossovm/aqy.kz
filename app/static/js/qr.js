import { $, $$, el, picked, save, show, toast } from "./ui.js";
import { build, paint } from "./qr-core.js";
import { t } from "./i18n.js";

const form = $("#form"), canvas = $("#qr");
let logo = null, svg = "", turn = 0;

const esc = s => s.replace(/([\\;,:"])/g, "\\$1");
function text() {
  if (picked(form, "type") === "text") return $("#text").value.trim();
  const pass = $("#pass").value;
  return $("#ssid").value ? `WIFI:T:${pass ? "WPA" : "nopass"};S:${esc($("#ssid").value)};${pass ? `P:${esc(pass)};` : ""};` : "";
}
const light = hex => { const c = [1, 3, 5].map(i => parseInt(hex.slice(i, i + 2), 16) / 255).map(v => (v <= .04045 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4)); return .2126 * c[0] + .7152 * c[1] + .0722 * c[2]; };
const contrast = (a, b) => { const [x, y] = [light(a), light(b)].sort((p, q) => q - p); return (x + .05) / (y + .05); };

function verdict(kind, words) { const v = $("#verdict"); v.className = "verdict " + kind; v.textContent = words; }

// Читаем готовый код обратно, как телефон: с нескольких расстояний. Хватит одного удачного.
function readable(expected) {
  const full = +/viewBox="0 0 (\d+)/.exec(svg)[1];
  return [5, 2, 3, 6].some(scale => {
    const n = full * scale, small = el("canvas", { width: n, height: n }), c = small.getContext("2d", { willReadFrequently: true });
    c.fillStyle = "#fff"; c.fillRect(0, 0, n, n); c.imageSmoothingQuality = "high"; c.drawImage(canvas, 0, 0, n, n);
    const got = jsQR(c.getImageData(0, 0, n, n).data, n, n);
    return got && new TextDecoder().decode(new Uint8Array(got.binaryData)) === expected;
  });
}

async function draw() {
  const mine = ++turn, value = text(), wifi = picked(form, "type") === "wifi";
  $$("[data-for]").forEach(b => show(b, b.dataset.for === (wifi ? "wifi" : "text")));
  $("#paper").disabled = $("#clear").checked;
  show($("#nologo"), logo); show($("#logo-size-box"), logo); show($("#plate-box"), logo);
  const ok = $$("#png, #svg, #copy");
  if (!value) { ok.forEach(b => (b.disabled = true)); return verdict("", t(wifi ? "Впиши имя сети." : "Впиши ссылку или текст.")); }
  const o = { dots: picked(form, "dots"), eyes: picked(form, "eyes"), ink: $("#ink").value, eye: $("#eye").value, paper: $("#paper").value,
    clear: $("#clear").checked, logo, logoSize: +$("#logo-size").value, plate: $("#plate").checked };
  try {
    svg = build(value, o);
    await paint(svg, canvas, 1024);
  } catch (e) { ok.forEach(b => (b.disabled = true)); return verdict("no", e.message); }
  if (mine !== turn) return; // пока рисовали, настройки уже поменяли
  ok.forEach(b => (b.disabled = false));
  const paper = o.clear ? "#ffffff" : o.paper, weak = Math.min(contrast(o.ink, paper), contrast(o.eye, paper));
  if (!readable(value)) return verdict("no", t(logo ? "Не считывается. Уменьши картинку или выбери точки попроще." : "Не считывается. Сделай точки темнее фона."));
  if (light(o.ink) > light(paper)) return verdict("no", t("Считывается, но светлое на тёмном понимают не все камеры."));
  if (weak < 3) return verdict("no", t("Считывается, но контраст слабый: на бумаге или солнце может не сработать."));
  verdict("ok", t(o.clear ? "Проверил: считывается. Клади на светлый фон." : "Проверил: считывается."));
}

$("#logo").addEventListener("change", async e => {
  const file = e.target.files[0]; e.target.value = "";
  if (!file) return;
  try {
    const img = new Image(), url = URL.createObjectURL(file);
    img.src = url; await img.decode();
    // Перерисовываем в PNG до 512 точек: SVG с кодом останется лёгким и не потащит внешние ссылки.
    const w = img.naturalWidth || 512, h = img.naturalHeight || 512, k = Math.min(1, 512 / Math.max(w, h));
    const c = el("canvas", { width: Math.round(w * k), height: Math.round(h * k) });
    c.getContext("2d").drawImage(img, 0, 0, c.width, c.height); URL.revokeObjectURL(url);
    logo = { url: c.toDataURL("image/png"), w: c.width, h: c.height };
    draw();
  } catch { toast(t("Эту картинку браузер не открыл")); }
});
$("#nologo").addEventListener("click", () => { logo = null; draw(); });
form.addEventListener("submit", e => e.preventDefault());
let timer;
form.addEventListener("input", () => { clearTimeout(timer); timer = setTimeout(draw, 60); });

const png = async () => { const c = el("canvas"); await paint(svg, c, 2048); return new Promise(ok => c.toBlob(ok, "image/png")); };
$("#png").addEventListener("click", async () => save(await png(), "qr.png"));
$("#svg").addEventListener("click", () => save(new Blob([svg], { type: "image/svg+xml" }), "qr.svg"));
$("#copy").addEventListener("click", async () => {
  try { await navigator.clipboard.write([new ClipboardItem({ "image/png": png() })]); toast(t("Картинка скопирована")); } catch { toast(t("Браузер не дал скопировать, скачай PNG")); }
});
addEventListener("DOMContentLoaded", draw);
if (document.readyState === "complete") draw();
