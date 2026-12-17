// Doger: theme switch (light, dark or the device's setting), remembered in this browser.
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
    const buttons = document.querySelectorAll("[data-theme-switch] [data-theme-value]");
    const mark = (theme) => buttons.forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.themeValue === theme)));
    mark(read());
    buttons.forEach((b) => b.addEventListener("click", () => {
      const theme = b.dataset.themeValue;
      write(theme); apply(theme); mark(theme);
    }));
  });
})();

// The texts below in the language of the page, from the JSON base.html holds (doger/js_texts.py):
// t("Remove {name}", {name}) looks one up by its English wording.
const t = (() => {
  let texts;
  return (text, values = {}) => {
    texts ??= JSON.parse(document.getElementById("doger-texts")?.textContent || "{}");
    return (texts[text] || text).replace(/\{(\w+)\}/g, (all, key) => values[key] ?? all);
  };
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
    typer.setAttribute("aria-label", t("Add a Label"));
    typer.placeholder = t("Add a Label…");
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
        x.setAttribute("aria-label", t("Remove {name}", { name }));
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

// "Fetch details" on the Gear Item form (ticket 09).
document.addEventListener("DOMContentLoaded", () => {
  const box = document.querySelector("[data-autofill]");
  if (!box) return;
  const form = box.closest("form");
  const urlInput = box.querySelector("[data-autofill-url]");
  const button = box.querySelector("[data-autofill-button]");
  const note = box.querySelector("[data-autofill-note]");
  const csrf = form.querySelector("[name=csrfmiddlewaretoken]").value;

  const say = (html, kind) => { note.hidden = false; note.className = "autofill-note" + (kind ? " " + kind : ""); note.innerHTML = html; };
  const esc = (t) => String(t).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

  urlInput.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); button.click(); } });
  button.addEventListener("click", async () => {
    if (!urlInput.value.trim()) { urlInput.focus(); return; }
    button.disabled = true; button.textContent = t("Fetching…");
    try {
      const body = new FormData(); body.append("url", urlInput.value.trim());
      const res = await fetch(box.dataset.autofill, { method: "POST", body, headers: { "X-CSRFToken": csrf } });
      const data = await res.json();
      if (!res.ok) { say(esc(data.error || t("Could not read that page.")), "is-error"); return; }
      const filled = [];
      for (const [name, value] of Object.entries(data.fields)) {
        const input = form.querySelector(`[name="${name}"]`);
        if (!input) continue;
        input.value = value;
        const wrap = input.closest(".field");
        if (wrap) wrap.classList.add("is-autofilled");
        filled.push(wrap?.querySelector("span")?.textContent || name);
      }
      if (data.image_token) {
        form.querySelector("[name=fetched_image]").value = data.image_token;
        const drop = form.querySelector("[data-image-drop]");
        drop.innerHTML = `<img src="${box.dataset.preview.replace("TOKEN", data.image_token)}" alt="${esc(t("Product image"))}" style="width:100%;height:100%;object-fit:contain">`;
        drop.classList.add("is-autofilled");
        filled.push(t("Photo"));
      }
      const extra = (data.notes || []).map((n) => `<br><span class="muted">${esc(n)}</span>`).join("");
      const site = `<b>${esc(data.source)}</b>`;
      say(filled.length
        ? `<span class="badge badge-auto">${t("Auto-filled")}</span> <span>${t("From {site}: {fields}. Check the highlighted fields before saving.", { site, fields: esc(filled.join(", ")) })}${extra}</span>`
        : t("Nothing useful found on {site}.", { site }) + extra);
    } catch (e) {
      say(t("Could not reach Doger. Try again."), "is-error");
    } finally {
      button.disabled = false; button.textContent = t("Fetch again");
    }
  });
  // A field the User edits is no longer "auto-filled".
  form.addEventListener("input", (e) => { e.target.closest(".is-autofilled")?.classList.remove("is-autofilled"); });
});

// Chart tooltips: any element with data-tip, on hover and keyboard focus.
(function () {
  let tip;
  // Text only (never innerHTML): names in tooltips are typed by Users.
  const show = (x, y, el) => {
    if (!tip) { tip = document.createElement("div"); tip.className = "tooltip"; tip.setAttribute("role", "status"); document.body.appendChild(tip); }
    tip.replaceChildren();
    if (el.dataset.tipTitle) { const b = document.createElement("b"); b.textContent = el.dataset.tipTitle; tip.append(b, document.createElement("br")); }
    tip.append(document.createTextNode(el.dataset.tip));
    const r = tip.getBoundingClientRect();
    let left = x + 12, top = y + 12;
    if (left + r.width > innerWidth - 8) left = x - r.width - 12;
    if (top + r.height > innerHeight - 8) top = y - r.height - 12;
    tip.style.left = left + "px"; tip.style.top = top + "px";
    tip.classList.add("show");
  };
  const hide = () => tip && tip.classList.remove("show");
  document.addEventListener("mousemove", (e) => {
    const t = e.target.closest && e.target.closest("[data-tip]");
    t ? show(e.clientX, e.clientY, t) : hide();
  });
  document.addEventListener("focusin", (e) => {
    const t = e.target.closest && e.target.closest("[data-tip]");
    if (t) { const r = t.getBoundingClientRect(); show(r.left + 40, r.bottom, t); }
  });
  document.addEventListener("focusout", hide);
})();

// Copy buttons (Share Links).
document.addEventListener("click", async (e) => {
  const btn = e.target.closest && e.target.closest("[data-copy]");
  if (!btn) return;
  const label = btn.querySelector("[data-copy-label]") || btn;  // keeps an icon next to the text
  const copied = t("Copied");
  if (label.textContent === copied) return;  // clicked again before the text changed back
  const before = label.textContent;
  try { await navigator.clipboard.writeText(btn.dataset.copy); label.textContent = copied; }
  catch { window.prompt(t("Copy this link:"), btn.dataset.copy); }
  setTimeout(() => { label.textContent = before; }, 1500);
});

// [data-autosubmit]: a filter or switch that sends its form as soon as it changes.
// (Not an onchange attribute: the Content-Security-Policy allows no inline scripts.)
document.addEventListener("change", (e) => {
  if (e.target.matches("[data-autosubmit]")) e.target.form?.requestSubmit();
});

// Setup page: suggest the browser's time zone if nothing else was chosen yet.
document.addEventListener("DOMContentLoaded", () => {
  const sel = document.querySelector("[data-suggest-time-zone] #id_time_zone");
  const tz = Intl.DateTimeFormat().resolvedOptions().timeZone;
  if (sel && sel.value === "UTC" && tz && [...sel.options].some((o) => o.value === tz)) sel.value = tz;
});

// "Hide packed" on the Trek checklist: remembered while the page is open, also across htmx swaps.
document.addEventListener("change", (e) => {
  if (!e.target.matches("[data-hide-packed]")) return;
  document.querySelector(".hide-packed-scope")?.classList.toggle("hiding", e.target.checked);
});

// Dialogs: [data-open-dialog="id"] opens, [data-close-dialog] closes, [data-open-now] opens on load.
document.addEventListener("click", (e) => {
  const opener = e.target.closest && e.target.closest("[data-open-dialog]");
  if (opener) document.getElementById(opener.dataset.openDialog)?.showModal();
  const closer = e.target.closest && e.target.closest("[data-close-dialog]");
  if (closer) closer.closest("dialog")?.close();
});
document.addEventListener("DOMContentLoaded", () => {
  document.querySelectorAll("dialog[data-open-now]").forEach((d) => d.showModal());
});

// LighterPack import review: running summary.
document.addEventListener("DOMContentLoaded", () => {
  const form = document.querySelector("[data-import-review]");
  if (!form) return;
  const out = form.querySelector("[data-import-summary]");
  const update = () => {
    const rows = [...form.querySelectorAll("[data-row-select]")];
    const linked = rows.filter((s) => s.value.startsWith("link:")).length;
    const created = rows.filter((s) => s.value === "new").length;
    const skipped = rows.filter((s) => s.value === "skip").length;
    const newCats = [...form.querySelectorAll("[data-category-select]")].filter((s) => !s.value).length;
    out.textContent = t("Linked: {linked} · New Gear Items: {created} · Skipped: {skipped} · New Categories: up to {categories}",
      { linked, created, skipped, categories: newCats });
  };
  form.addEventListener("change", update);
  update();
});

// Ticket 26: snackbars. One at a time at the bottom of the screen; gone after 5 s, or 8 s when they offer
// Undo, but kept while hovered or focused. htmx responses send theirs as a "doger:snackbar" event.
(function () {
  const arm = (el) => {
    const ms = el.querySelector(".snackbar-undo") ? 8000 : 5000;
    let timer;
    const start = () => { timer = setTimeout(() => el.remove(), ms); };
    const stop = () => clearTimeout(timer);
    el.addEventListener("mouseenter", stop);
    el.addEventListener("mouseleave", start);
    el.addEventListener("focusin", stop);
    el.addEventListener("focusout", start);
    el.querySelector(".snackbar-close")?.addEventListener("click", () => el.remove());
    start();
  };
  const show = (text, undo) => {
    const tpl = document.getElementById("snackbar-template");
    const host = document.getElementById("snackbars");
    if (!tpl || !host) return;
    const el = tpl.content.firstElementChild.cloneNode(true);
    el.querySelector(".snackbar-text").textContent = text;
    const form = el.querySelector(".snackbar-undo");
    if (undo) form.action = undo; else form.remove();
    host.replaceChildren(el);
    arm(el);
  };
  document.addEventListener("DOMContentLoaded", () => document.querySelectorAll("#snackbars .snackbar").forEach(arm));
  document.addEventListener("doger:snackbar", (e) => show(e.detail.text, e.detail.undo));
})();

// Ticket 27: a thin progress line at the top of the window when a request takes longer than 0.3 s:
// htmx requests, form submissions and link clicks that load another page.
(function () {
  const DELAY = 300;
  let pending = 0, timer = null;
  const bar = () => document.querySelector("[data-loading-bar]");
  const start = () => {
    pending += 1;
    if (!timer) timer = setTimeout(() => bar()?.classList.add("is-loading"), DELAY);
  };
  const stop = (all) => {
    pending = all ? 0 : Math.max(0, pending - 1);
    if (pending) return;
    clearTimeout(timer); timer = null;
    bar()?.classList.remove("is-loading");
  };
  document.addEventListener("htmx:beforeRequest", () => start());
  document.addEventListener("htmx:afterRequest", () => stop());
  // A full page load: the new page starts without the line, so only the old one needs it.
  document.addEventListener("submit", (e) => {
    const form = e.target;
    if (e.defaultPrevented || form.method === "dialog" || form.target === "_blank" || form.hasAttribute("hx-post") || form.hasAttribute("hx-get")) return;
    start();
  });
  document.addEventListener("click", (e) => {
    const a = e.target.closest?.("a[href]");
    if (!a || e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
    if (a.target === "_blank" || a.hasAttribute("download") || a.origin !== location.origin || a.hash && a.pathname === location.pathname) return;
    start();
  });
  // Coming back with the browser's Back button shows the cached page: clear the line.
  window.addEventListener("pageshow", () => stop(true));
})();
