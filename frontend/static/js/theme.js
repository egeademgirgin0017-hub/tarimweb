/* TOPRAK - Tema Yonetimi (karanlik/acik mod) */
(function () {
  "use strict";

  var STORAGE_KEY = "toprak-theme";

  function applyTheme(theme) {
    if (theme === "dark" || theme === "light") {
      document.documentElement.setAttribute("data-theme", theme);
    } else {
      document.documentElement.removeAttribute("data-theme");
    }
    var btn = document.getElementById("theme-toggle-btn");
    if (btn) {
      btn.textContent = theme === "dark" ? "\u2600\uFE0F" : "\uD83C\uDF19";
      btn.setAttribute("aria-label", theme === "dark" ? "A\u00e7\u0131k moda ge\u00e7" : "Karanl\u0131k moda ge\u00e7");
      btn.setAttribute("data-tip", theme === "dark" ? "A\u00e7\u0131k mod" : "Karanl\u0131k mod");
    }
  }

  function currentTheme() {
    return document.documentElement.getAttribute("data-theme") || "light";
  }

  function resolveInitialTheme() {
    var saved = null;
    try {
      saved = localStorage.getItem(STORAGE_KEY);
    } catch (e) { /* localStorage kapali olabilir */ }
    if (saved === "dark" || saved === "light") return saved;
    if (window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches) {
      return "dark";
    }
    return "light";
  }

  function toggleTheme() {
    var next = document.documentElement.getAttribute("data-theme") === "dark" ? "light" : "dark";
    try {
      localStorage.setItem(STORAGE_KEY, next);
    } catch (e) { /* yoksay */ }
    applyTheme(next);
  }

  function init() {
    applyTheme(resolveInitialTheme());

    if (!document.getElementById("theme-toggle-btn")) {
      var btn = document.createElement("button");
      btn.id = "theme-toggle-btn";
      btn.className = "theme-toggle";
      btn.type = "button";
      btn.setAttribute("aria-label", "Tema degistir");
      btn.setAttribute("data-tip", "Tema");
      btn.addEventListener("click", toggleTheme);
      document.body.appendChild(btn);
    }
  }

  // Sayfa yuklemeden once FLASH olmasini engelle (inline cagri icin)
  window.TOPRAK_THEME = {
    init: init,
    toggle: toggleTheme,
    apply: applyTheme,
    resolve: resolveInitialTheme
  };

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();

/* ── PWA Service Worker kaydı ─────────────────────────────── */
if ('serviceWorker' in navigator) {
  window.addEventListener('load', () => {
    navigator.serviceWorker.register('/sw.js').catch(() => {});
  });
}
