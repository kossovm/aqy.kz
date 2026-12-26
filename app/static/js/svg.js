import { $, $$, copy, dropzone, fail, picked, process, show, toast } from "./ui.js";
import { t } from "./i18n.js";

const form = $("#form"), dial = $("#threshold");
let auto = true, file = null, result = "", stop = null, before = "", after = "";

async function run() {
  $$("[data-for]").forEach(b => show(b, b.dataset.for === picked(form, "kind")));
  if (!file) return;
  stop?.abort(); const me = (stop = new AbortController());
  show($("#result"), true); $("#after-box").classList.add("wait"); fail($("#error")); $("#note").textContent = t("Обвожу контуры…");
  try {
    const r = await process("svg", [file], { kind: picked(form, "kind"), detail: +picked(form, "detail"), colors: +$("#colors").value, threshold: auto ? null : +dial.value }, { signal: me.signal });
    result = await r.blob.text();
    URL.revokeObjectURL(after); after = URL.createObjectURL(new Blob([result], { type: "image/svg+xml" }));
    $("#after").src = after; $("#save").href = after; $("#save").download = r.name; $("#note").textContent = r.notes.replaceAll("\n", ". ");
  } catch (e) {
    if (e.name === "AbortError") return;
    $("#note").textContent = ""; fail($("#error"), e.message);
  }
  if (me === stop) $("#after-box").classList.remove("wait");
}
dropzone($("#drop"), $("#file"), ([f]) => { file = f; URL.revokeObjectURL(before); before = URL.createObjectURL(f); $("#before").src = before; $("#drop").classList.add("small"); run(); });
dial.addEventListener("input", () => { auto = false; });
let timer;
form.addEventListener("input", () => { $("#colors-out").value = $("#colors").value; $("#threshold-out").value = auto ? t("сам") : dial.value; clearTimeout(timer); timer = setTimeout(run, 250); });
form.addEventListener("submit", e => e.preventDefault());
$("#copy").addEventListener("click", async () => toast(t(await copy(result) ? "Код SVG скопирован" : "Не вышло скопировать, скачай файл")));
