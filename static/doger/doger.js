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

// Chip input for Labels: progressive enhancement of a comma-separated text field.
document.addEventListener("DOMContentLoaded", () => {
  document.querySelectorAll("[data-chip-input]").forEach((box) => {
    const field = box.querySelector("input");
    if (!field) return;
    const norm = (t) => t.trim().replace(/^#/, "").toLowerCase().split(/\s+/).filter(Boolean).join("-").slice(0, 40);
    let labels = field.value.split(",").map(norm).filter(Boolean);
    field.type = "hidden";
    box.classList.add("chip-input");
    const typer = document.createElement("input");
    typer.type = "text";
    typer.setAttribute("list", "label-list");
    typer.setAttribute("aria-label", "Add a Label");
    typer.placeholder = "Add a Label…";
    box.appendChild(typer);

    const render = () => {
      box.querySelectorAll(".chip").forEach((c) => c.remove());
      labels.forEach((name) => {
        const chip = document.createElement("span");
        chip.className = "chip";
        chip.textContent = name;
        const x = document.createElement("button");
        x.type = "button";
        x.textContent = "×";
        x.setAttribute("aria-label", "Remove " + name);
        x.addEventListener("click", () => { labels = labels.filter((l) => l !== name); render(); });
        chip.appendChild(x);
        box.insertBefore(chip, typer);
      });
      field.value = labels.join(", ");
    };
    const add = () => {
      const name = norm(typer.value.replace(/,/g, ""));
      if (name && !labels.includes(name)) labels.push(name);
      typer.value = "";
      render();
    };
    typer.addEventListener("keydown", (e) => {
      if (e.key === "Enter" || e.key === ",") { e.preventDefault(); add(); }
      else if (e.key === "Backspace" && !typer.value && labels.length) { labels.pop(); render(); }
    });
    typer.addEventListener("change", () => { if (typer.value) add(); });
    box.closest("form")?.addEventListener("submit", () => { if (typer.value) add(); });
    box.addEventListener("click", (e) => { if (e.target === box) typer.focus(); });
    render();
  });
});
