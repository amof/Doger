// Doger: theme toggle (system → light → dark), remembered in this browser.
(function () {
  const root = document.documentElement;
  const KEY = "doger-theme";
  const read = () => { try { return localStorage.getItem(KEY) || "system"; } catch { return "system"; } };
  const write = (v) => { try { localStorage.setItem(KEY, v); } catch {} };

  const apply = (theme) => {
    if (theme === "system") delete root.dataset.theme; else root.dataset.theme = theme;
  };
  apply(read());

  document.addEventListener("DOMContentLoaded", () => {
    const btn = document.querySelector("[data-theme-toggle]");
    if (!btn) return;
    const label = () => { btn.title = "Theme: " + read(); };
    label();
    btn.addEventListener("click", () => {
      const order = ["system", "light", "dark"];
      const next = order[(order.indexOf(read()) + 1) % order.length];
      write(next); apply(next); label();
    });
  });
})();
