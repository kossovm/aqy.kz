// Обычный скрипт в <head>: цвет платы ставится до первой отрисовки.
// Цвета как у настоящих плат, это цвета паяльной маски.
(function () {
  var root = document.documentElement, names = ["black", "white", "green", "blue", "red", "purple"];
  function set(name) {
    if (names.indexOf(name) < 0) return false;
    if (name === "black") delete root.dataset.theme; else root.dataset.theme = name;
    try { localStorage.setItem("board", name); } catch (e) { /* хранилище закрыто */ }
    return true;
  }
  var saved;
  try { saved = localStorage.getItem("board"); } catch (e) { /* хранилище закрыто */ }
  if (saved) set(saved);
  window.boardTheme = { names: names, set: set, get: function () { var t = root.dataset.theme; return names.indexOf(t) < 0 ? "black" : t; } };
  addEventListener("DOMContentLoaded", function () {
    document.querySelectorAll("[data-theme-switch]").forEach(function (b) {
      b.addEventListener("click", function () { set(names[(names.indexOf(window.boardTheme.get()) + 1) % names.length]); });
    });
  });
})();
