/* Decreta's light and dark switch, shared like decreta.css. Light unless the person picked
   dark; the choice is kept in this browser under "decreta-theme". Any element with
   data-theme-switch toggles it. Load it in <head> so a chosen theme never flashes. */
(function () {
  var KEY = "decreta-theme";
  var root = document.documentElement;
  try { if (localStorage.getItem(KEY) === "dark") root.dataset.theme = "dark"; } catch (e) {}
  function label() {
    var next = root.dataset.theme === "dark" ? "light" : "dark";
    document.querySelectorAll("[data-theme-switch]").forEach(function (button) {
      button.setAttribute("aria-label", "Switch to " + next + " mode");
      button.setAttribute("title", "Switch to " + next + " mode");
    });
  }
  function wire() {
    label();
    document.querySelectorAll("[data-theme-switch]").forEach(function (button) {
      button.addEventListener("click", function () {
        if (root.dataset.theme === "dark") delete root.dataset.theme; else root.dataset.theme = "dark";
        try { localStorage.setItem(KEY, root.dataset.theme === "dark" ? "dark" : "light"); } catch (e) {}
        label();
        document.dispatchEvent(new Event("themechange"));
      });
    });
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", wire);
  else wire();
})();
