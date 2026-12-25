import { $, copy, toast } from "./ui.js";

const text = $("#text"), button = $("#copy");
$("#wrap").addEventListener("change", e => text.classList.toggle("wrapped", e.target.checked));
button.addEventListener("click", async () => {
  if (await copy(text.textContent)) return toast(button.dataset.done);
  getSelection().selectAllChildren(text); toast(button.dataset.manual);
});
