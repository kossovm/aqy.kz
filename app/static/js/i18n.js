// Ключ перевода это сама русская фраза, поэтому в коде виден живой текст. Казахские фразы лежат в kk.js.
import { KK } from "./kk.js";

export const lang = document.documentElement.lang;
export const t = (text, words = {}) => ((lang === "kk" && KK[text]) || text).replace(/\{(\w+)\}/g, (all, name) => words[name] ?? all);
