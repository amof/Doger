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
    if (field.id) { typer.id = field.id; field.removeAttribute("id"); }  // a click on the label starts typing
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
        input.dispatchEvent(new Event("input", { bubbles: true }));
        const wrap = input.closest(".field");
        if (wrap) wrap.classList.add("is-autofilled");
        filled.push(wrap?.querySelector("label, span")?.textContent || name);
      }
      if (data.image_token) {
        const image = form.elements.fetched_image;
        image.value = data.image_token;
        image.dispatchEvent(new Event("change", { bubbles: true }));
        if (!form.elements.new_image.files.length) filled.push(t("Photo"));  // else the User's own stays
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

// The Gear Item form: how many and what they weigh together, the photo to be saved, and a warning before losing changes.
document.addEventListener("DOMContentLoaded", () => {
  const form = document.querySelector("[data-item-form]");
  if (!form) return;
  const { weight, quantity_owned: quantity, new_image: file, fetched_image: fetched, remove_image: remove } = form.elements;

  // Written as doger/units.py does.
  const number = (value, digits) => value.toLocaleString(document.documentElement.lang,
    { minimumFractionDigits: digits, maximumFractionDigits: digits, useGrouping: false });
  const written = (value) => form.dataset.itemForm === "imperial"
    ? (value >= 16 ? `${number(value / 16, 2)} lb` : `${number(value, 1)} oz`)
    : (value >= 1000 ? `${number(value / 1000, 2)} kg` : `${number(value, 0)} g`);
  const count = () => {
    const many = quantity.valueAsNumber > 1;
    form.querySelector("[data-step='-1']").disabled = !many;
    form.querySelector("[data-total]").textContent = many && weight.valueAsNumber > 0
      ? `= ${written(quantity.valueAsNumber * weight.valueAsNumber)}` : "";
  };
  form.addEventListener("click", (e) => {
    const step = e.target.closest("[data-step]")?.dataset.step;
    if (!step) return;
    quantity.value = Math.max(1, (quantity.valueAsNumber || 0) + Number(step));
    quantity.dispatchEvent(new Event("input", { bubbles: true }));
  });
  form.addEventListener("input", count);
  count();

  // One click and one types the new weight. The number is as wide as its digits, to stay beside its unit in the middle.
  weight.addEventListener("focus", () => weight.select());
  if (!CSS.supports("field-sizing", "content")) {
    let digits = 1;
    const fit = () => {
      digits = weight.validity.badInput ? digits + 1 : Math.max(1, weight.value.length);
      weight.style.width = `${digits}ch`;
    };
    weight.addEventListener("input", fit);
    fit();
  }

  // The photo: an uploaded one, else a fetched one, stands in front of the saved one until the form is saved.
  const photo = form.querySelector("[data-photo]");
  const frame = photo.querySelector("[data-image-drop]");
  const bin = remove.closest("label");
  const show = (src, alt, isFetched) => {
    frame.querySelector("[data-preview]")?.remove();
    photo.classList.toggle("is-autofilled", !!src && isFetched);
    if (!src) return;
    const img = Object.assign(new Image(), { src, alt });
    img.dataset.preview = "";
    img.addEventListener("error", () => img.remove());  // not one the browser reads: the server says what it makes of it
    frame.append(img);
  };
  const changed = () => {
    const picked = file.files[0];
    photo.querySelector("[data-photo-name]").textContent = picked?.name || "";
    bin.hidden = !picked && !fetched.value && !frame.querySelector("[data-saved]");
    if (picked || fetched.value) remove.checked = false;
    if (!picked) { show(fetched.value && photo.dataset.photo.replace("TOKEN", fetched.value), t("Product image"), true); return; }
    // Not a blob: address, which the Content-Security-Policy refuses.
    const reader = new FileReader();
    reader.addEventListener("load", () => { if (file.files[0] === picked) show(reader.result, t("Photo"), false); });
    reader.readAsDataURL(picked);
  };
  file.addEventListener("change", changed);
  fetched.addEventListener("change", changed);
  remove.addEventListener("change", () => {
    if (!file.files.length && !fetched.value) return;
    file.value = fetched.value = "";  // the bin takes back the photo to be saved, then removes the saved one
    remove.checked = false;
    changed();
  });
  if (fetched.value) bin.hidden = false;

  const over = (on) => photo.classList.toggle("is-over", on);
  addEventListener("dragover", (e) => {
    if (!e.dataTransfer?.types.includes("Files")) return;
    e.preventDefault();  // a photo let go beside the frame must not open in place of the form
    const on = photo.contains(e.target);
    e.dataTransfer.dropEffect = on ? "copy" : "none";
    over(on);
  });
  addEventListener("dragleave", (e) => { if (!e.relatedTarget) over(false); });
  addEventListener("drop", (e) => {
    if (!e.dataTransfer?.types.includes("Files")) return;
    e.preventDefault();
    over(false);
    if (!photo.contains(e.target) || !e.dataTransfer.files.length) return;
    const one = new DataTransfer();
    one.items.add(e.dataTransfer.files[0]);
    file.files = one.files;
    changed();
  });

  const state = () => JSON.stringify([...new FormData(form)].map(([name, value]) => [name, value instanceof File ? value.name : value]));
  const saved = "unsaved" in form.dataset ? null : state();
  let sending = false;
  form.addEventListener("submit", () => { sending = true; });
  addEventListener("pageshow", () => { sending = false; });
  addEventListener("beforeunload", (e) => {
    if (sending || state() === saved) return;
    e.preventDefault();
    setTimeout(() => document.dispatchEvent(new Event("doger:stayed")));  // runs if the User stays
  });
});

// [data-file-drop]: a file field over a dashed zone. It takes files let go on it by itself; this shows which one is
// chosen, with a button to take it back.
document.addEventListener("DOMContentLoaded", () => {
  const box = document.querySelector("[data-file-drop]");
  if (!box) return;
  const input = box.querySelector("input[type=file]"), zone = input.parentElement, clear = box.querySelector("[data-file-clear]");
  const changed = () => {
    const name = input.files[0]?.name || "";
    zone.classList.toggle("is-filled", !!name);
    box.querySelector("[data-file-name]").textContent = name;
    clear.hidden = !name;
    clear.setAttribute("aria-label", t("Remove {name}", { name }));
  };
  input.addEventListener("change", changed);
  clear.addEventListener("click", () => { input.value = ""; changed(); input.focus(); });
  addEventListener("pageshow", changed);  // Back brings the file back in some browsers
  for (const type of ["dragover", "dragleave", "drop"]) addEventListener(type, (e) => {
    if (!e.dataTransfer?.types.includes("Files")) return;
    zone.classList.toggle("is-over", type === "dragover" && e.target === input);
    if (type !== "dragleave" && e.target !== input) {  // let go beside it, a file must not open in place of the page
      e.preventDefault();
      e.dataTransfer.dropEffect = "none";
    }
  });
});

// The Categories page: a row is dragged by its handle with a mouse, a finger or a pen, or moved with the arrow keys
// while its handle has the focus. The neighbours move around it: moved itself, it would lose the pointer or the focus.
document.addEventListener("DOMContentLoaded", () => {
  const list = document.querySelector("[data-reorder]");
  if (!list) return;
  const order = () => [...list.children];
  let kept = order(), next = null, sending = false;
  const up = (row) => row.previousElementSibling && row.after(row.previousElementSibling);
  const down = (row) => row.nextElementSibling && row.before(row.nextElementSibling);
  const send = (rows) => fetch(list.dataset.reorder, {
    method: "POST", keepalive: true, body: new URLSearchParams(rows.map((r) => ["order", r.dataset.id])),
    headers: { "X-CSRFToken": list.querySelector("[name=csrfmiddlewaretoken]").value },
  });
  const save = async (row) => {
    next = order();
    list.parentElement.querySelector("[data-reorder-said]").textContent =
      `${row.dataset.name}: ${t("{number} of {total}", { number: next.indexOf(row) + 1, total: next.length })}`;
    if (sending) return;  // one after the other, and of those that wait the last one alone
    sending = true;
    while (next) {
      const now = next;
      next = null;
      const res = await send(now).catch(() => null);
      if (res?.ok && !res.redirected) { kept = now; continue; }
      next = null;
      list.append(...kept);
      document.dispatchEvent(new CustomEvent("doger:snackbar", { detail: { text: t("Could not reach Doger. Try again.") } }));
    }
    sending = false;
  };
  addEventListener("pagehide", () => { if (next) { send(next); next = null; } });

  list.addEventListener("keydown", (e) => {
    const row = e.target.closest("[data-grip]")?.closest("li");
    if (!row || !["ArrowUp", "ArrowDown"].includes(e.key) || row.classList.contains("is-dragged")) return;
    e.preventDefault();
    const before = row.previousElementSibling;
    (e.key === "ArrowUp" ? up : down)(row);
    if (row.previousElementSibling !== before) save(row);
    row.scrollIntoView({ block: "nearest" });
  });

  list.addEventListener("pointerdown", (e) => {
    const grip = e.target.closest("[data-grip]"), row = grip?.closest("li");
    if (!grip || e.button !== 0 || list.querySelector(".is-dragged")) return;
    const start = order();
    let y = e.clientY, frame;
    const middle = (r) => { const box = r.getBoundingClientRect(); return box.top + box.height / 2; };
    const follow = () => {
      if (y < 90) scrollBy(0, -8); else if (y > innerHeight - 110) scrollBy(0, 8);  // to the rows out of sight
      if (row.previousElementSibling && y < middle(row.previousElementSibling)) up(row);
      else if (row.nextElementSibling && y > middle(row.nextElementSibling)) down(row);
      frame = requestAnimationFrame(follow);
    };
    const move = (e) => { y = e.clientY; };
    const end = (e) => {
      cancelAnimationFrame(frame);
      row.classList.remove("is-dragged");
      grip.removeEventListener("pointermove", move);
      for (const type of ["pointerup", "pointercancel"]) grip.removeEventListener(type, end);
      if (e.type === "pointercancel") list.append(...start);
      else if (order().some((r, i) => r !== start[i])) save(row);
    };
    grip.setPointerCapture(e.pointerId);
    row.classList.add("is-dragged");
    grip.addEventListener("pointermove", move);
    for (const type of ["pointerup", "pointercancel"]) grip.addEventListener(type, end);
    frame = requestAnimationFrame(follow);
  });

  // A name with changes keeps its buttons in sight; Escape takes them back.
  list.addEventListener("input", (e) => e.target.form.classList.toggle("is-changed", e.target.value !== e.target.defaultValue));
  list.addEventListener("reset", (e) => { e.target.classList.remove("is-changed"); document.activeElement.blur(); });
  list.addEventListener("keydown", (e) => { if (e.key === "Escape" && e.target.matches("[data-rename] *")) e.target.form.reset(); });
  list.addEventListener("click", (e) => {
    const field = e.target.closest("[data-select]");
    if (field) document.getElementById(field.dataset.select).select();
  });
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

// A tick of the checklist that could not be saved is taken back: the User would leave without it. defaultChecked is
// what Doger has.
document.addEventListener("htmx:afterOnLoad", (e) => {
  const box = e.target;
  if (box.matches?.(".check-row input") && e.detail.successful) box.defaultChecked = e.detail.requestConfig.formData.has("packed");
});
for (const type of ["htmx:sendError", "htmx:responseError"]) document.addEventListener(type, (e) => {
  const box = e.target;
  if (!box.matches?.(".check-row input")) return;
  box.checked = box.defaultChecked;
  document.dispatchEvent(new CustomEvent("doger:snackbar", { detail: { text: t("Could not reach Doger. Try again.") } }));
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
    if (undo) {
      form.action = undo;
      form.elements.next.value = location.pathname + location.search;  // htmx may have changed the address since
    } else form.remove();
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
  // One who stays on a form with changes is not going anywhere.
  document.addEventListener("doger:stayed", () => stop(true));
  // Coming back with the browser's Back button shows the cached page: clear the line.
  window.addEventListener("pageshow", () => stop(true));
})();

// The Gear page: selecting Gear Items to see or change them together. The server draws everything, the panel
// of what is selected included; this remembers which ones are, across searches and changes.
(function () {
  const page = () => document.querySelector("[data-gear-page]");
  const picked = new Set();
  let last = null;       // where a Shift-click starts from
  const wide = matchMedia("(min-width: 1180px)");  // room for the panel, as in doger.css
  const boxes = () => [...page().querySelectorAll("[data-pick]")];
  const htmxSwap = { target: "#gear-list", swap: "innerHTML" };

  const mark = () => {
    if (!page()) return;
    if (!picked.size) last = null;
    page().classList.toggle("has-selection", picked.size > 0);
    document.getElementById("gear-items").value = [...picked].join(",");
    boxes().forEach((box) => {
      box.checked = picked.has(box.value);
      box.closest("[data-item]").classList.toggle("is-picked", box.checked);
    });
    page().querySelectorAll("[data-pick-all]").forEach((b) => b.setAttribute("aria-pressed", String(within(b).every((x) => x.checked))));
    const whole = page().querySelector("[data-pick-page]");
    if (whole) {
      const n = boxes().filter((x) => x.checked).length;
      whole.checked = n > 0 && n === boxes().length;
      whole.indeterminate = n > 0 && !whole.checked;
    }
  };
  const within = (button) => [...button.closest(".shelf").querySelectorAll("[data-pick]")];
  const changed = () => {
    mark();
    const panel = document.getElementById("gear-selection");
    if (picked.size) htmx.trigger(panel, "gear:picked"); else panel.replaceChildren();
  };
  const toggle = (pk, range) => {
    const shown = boxes().map((b) => b.value);
    if (range && shown.includes(last)) {
      const [from, to] = [shown.indexOf(last), shown.indexOf(pk)].sort((a, b) => a - b);
      shown.slice(from, to + 1).forEach((x) => picked.add(x));
    } else if (!picked.delete(pk)) picked.add(pk);
    last = pk;
    changed();
  };
  const pickAll = (list, on) => {
    list.forEach((b) => (on ? picked.add(b.value) : picked.delete(b.value)));
    changed();
  };
  const clear = () => { picked.clear(); changed(); };

  document.addEventListener("click", (e) => {
    if (!page()?.contains(e.target)) return;
    const on = (selector) => e.target.closest(selector);
    const opener = on(".selection-open");
    page().querySelectorAll(".selection-open").forEach((b) => {
      if (b === opener || !on(".selection-choices")) b.setAttribute("aria-expanded", String(b === opener && b.getAttribute("aria-expanded") !== "true"));
    });
    if (on("[data-pick]")) { toggle(e.target.value, e.shiftKey); return; }
    if (on("[data-pick-page]")) { pickAll(boxes(), e.target.checked); return; }
    if (on("[data-pick-all]")) { const list = within(on("[data-pick-all]")); pickAll(list, !list.every((b) => b.checked)); return; }
    if (on("[data-pick-none]")) { clear(); return; }
    if (on("[data-gear-find]")) { scrollTo({ top: 0 }); document.getElementById("gear-q").focus(); return; }
    const item = on("[data-item]");
    if (!item || on("button, .chips")) return;
    // As in a photo library: once some are ticked, a click adds or removes. Until then it opens the sheet, as on
    // every other page.
    const pk = item.querySelector("[data-pick]").value, link = on("a"), adding = e.shiftKey || e.ctrlKey || e.metaKey;
    if (picked.size || (adding && !link)) { e.preventDefault(); toggle(pk, e.shiftKey); return; }
    if (!link) item.querySelector("a.item-name").click();
  });
  document.addEventListener("keydown", (e) => {
    if (!page() || document.querySelector("dialog[open]")) return;
    if (e.key === "Escape" && picked.size) clear();
    if (e.key !== "/" || e.target.closest("input:not([type=checkbox]), textarea, select")) return;
    e.preventDefault();
    document.getElementById("gear-q").focus();
  });

  // Selects whose options are addresses.
  document.addEventListener("change", (e) => {
    if (e.target.matches("[data-go]")) { htmx.ajax("GET", e.target.value, htmxSwap); scrollTo({ top: 0 }); }
  });

  // Dragging a Gear Item onto a Category of the panel moves it, with the others when it is one of those selected.
  let dragging = false;
  let alone = false;  // it was not selected before: dropped nowhere, it is not selected after
  const dropOn = (e) => dragging && e.target.closest?.("[data-drop]");
  const unmark = () => document.querySelectorAll("[data-drop].is-over").forEach((b) => b.classList.remove("is-over"));
  const dropped = () => { dragging = false; unmark(); page()?.classList.remove("is-dragging"); };
  document.addEventListener("dragstart", (e) => {
    const item = e.target.closest?.("[data-gear-page] [data-item]");
    if (!item || !wide.matches) return;
    const pk = item.querySelector("[data-pick]").value;
    alone = !picked.has(pk);
    if (alone) { picked.clear(); toggle(pk); }
    dragging = true;
    e.dataTransfer.effectAllowed = "move";
    e.dataTransfer.setData("text/plain", item.querySelector(".item-name").textContent);
    page().classList.add("is-dragging");
  });
  document.addEventListener("dragover", (e) => {
    const target = dropOn(e);
    if (!target) return unmark();
    e.preventDefault();
    if (!target.classList.contains("is-over")) { unmark(); target.classList.add("is-over"); }
  });
  document.addEventListener("drop", (e) => { const target = dropOn(e); if (target) { e.preventDefault(); target.click(); } });
  document.addEventListener("dragend", (e) => {
    if (dragging && alone && e.dataTransfer.dropEffect === "none") clear();
    dropped();
  });

  // Undo in place, rather than by loading the page again.
  document.addEventListener("submit", (e) => {
    if (!page() || !e.target.matches(".snackbar-undo")) return;
    e.preventDefault();
    const url = e.target.getAttribute("action");
    e.target.closest(".snackbar").remove();
    htmx.ajax("POST", url, { source: page(), swap: "none" });
  }, true);

  // After a change the server says what is still selected: what left the page is not.
  document.addEventListener("htmx:oobAfterSwap", (e) => {
    if (e.detail.target.id !== "gear-selection") return;
    picked.clear();
    (e.detail.target.querySelector("[data-picked]")?.dataset.picked || "").split(",").filter(Boolean).forEach((pk) => picked.add(pk));
  });
  document.addEventListener("htmx:afterSwap", (e) => {
    if (!page()) return;
    if (e.detail.target.id === "gear-dialog") {
      const dialog = e.detail.target.querySelector("dialog");
      dialog.showModal();
      dialog.addEventListener("submit", () => dialog.close());
    }
    if (e.detail.target.id === "gear-list") mark();
  });
  // Again once settled: htmx then gives elements that were there before their classes as the server wrote them.
  document.addEventListener("htmx:afterSettle", (e) => {
    if (page() && e.detail.target.id === "gear-list") { mark(); look(); }
  });
  // Other filters change how many of the selected ones are not shown; a change (a POST) brings the panel along.
  document.addEventListener("htmx:afterRequest", (e) => {
    if (!page() || !e.detail.successful || e.detail.target.id !== "gear-list" || e.detail.requestConfig.verb !== "get") return;
    if (picked.size) changed();
    if (e.detail.boosted && !e.detail.pathInfo.anchor) scrollTo({ top: 0 });  // another tab or filter: from its start
  });

  // The Category being looked at is marked where one jumps to them; one just jumped to stays marked until the
  // User scrolls, as the last ones never reach the top of the window.
  let jumped = null;
  const look = () => {
    if (!page()) return;
    page().classList.toggle("is-scrolled", scrollY > 70);
    const links = [...page().querySelectorAll("[data-shelf]")];
    const tops = links.map((a) => [a.dataset.shelf, document.getElementById(`shelf-${a.dataset.shelf}`)?.getBoundingClientRect().top ?? Infinity]);
    const seen = jumped || tops.filter(([, top]) => top < 220).sort((a, b) => b[1] - a[1])[0]?.[0] || tops[0]?.[0];
    links.forEach((a) => {
      const on = a.dataset.shelf === seen;
      if (on === a.hasAttribute("aria-current")) return;
      if (on) a.setAttribute("aria-current", "true"); else a.removeAttribute("aria-current");
      const rail = a.closest(".gear-rail");
      if (on && rail) rail.scrollTo({ left: a.offsetLeft - 80 });
    });
  };
  document.addEventListener("click", (e) => {
    const link = e.target.closest?.("[data-shelf]");
    if (link) { jumped = link.dataset.shelf; look(); }
  });
  ["wheel", "touchmove", "keydown"].forEach((name) => addEventListener(name, () => { jumped = null; }, { passive: true }));
  addEventListener("scroll", look, { passive: true });

  document.addEventListener("DOMContentLoaded", () => { mark(); look(); });
  // Back from another page, the browser may tick the boxes it remembers.
  addEventListener("pageshow", () => { if (page()) mark(); });
})();

// The sheet beside the page. A link with data-sheet opens its Gear Item there, where it can be changed for the Pack
// List or Trek of the page (data-from); a button with data-sheet opens the address it holds. With Ctrl, Shift or the
// middle button a link still opens its own page.
(function () {
  const sheet = () => document.getElementById("sheet");
  const veil = () => document.querySelector(".sheet-veil");
  const shown = (el) => el.offsetParent !== null;
  const links = () => [...document.querySelectorAll("main a[data-sheet]")].filter(shown);
  const order = () => [...new Set(links().map((a) => a.pathname))];  // a Gear Item may have several rows
  let open = null;    // the address of the Gear Item or of the gear to add
  let opener = null;  // where the focus goes back to

  const mark = () => {
    document.querySelectorAll("[data-sheet-row], [data-item]").forEach((row) => {
      row.classList.toggle("is-open", !!open && row.querySelector("a[data-sheet]")?.pathname === open);
    });
    const all = order(), at = all.indexOf(open);
    const where = sheet().querySelector("[data-walk-position]");
    if (!where) return;
    where.textContent = at < 0 ? "" : t("{number} of {total}", { number: at + 1, total: all.length });
    sheet().querySelectorAll("[data-walk]").forEach((b) => { b.disabled = at < 0 || !all[at + Number(b.dataset.walk)]; });
  };
  const load = async (address) => {
    const from = document.querySelector("main [data-from]")?.dataset.from;
    const item = /^\/gear\/\d+\/$/.test(address);
    open = address;
    await htmx.ajax("GET", item ? `${address}sheet/${from ? `?from=${from}` : ""}` : address, "#sheet-content");
    if (open !== address) return;  // closed, or another one opened, before the answer came
    sheet().hidden = veil().hidden = false;
    sheet().scrollTop = 0;
    const typing = matchMedia("(hover: hover)").matches && sheet().querySelector("[data-autofocus]");
    (typing || sheet().querySelector("h2"))?.focus({ preventScroll: true });
    mark();
  };
  const show = (address) => {
    if (open) history.replaceState({ sheet: address }, "");
    else {
      opener = document.activeElement;
      history.scrollRestoration = "manual";  // Back closes the sheet, and leaves the page where it is by then
      history.pushState({ sheet: address }, "");
      history.scrollRestoration = "auto";
    }
    load(address);
  };
  const hide = () => {
    open = null;
    history.scrollRestoration = "auto";
    sheet().hidden = veil().hidden = true;
    mark();
    document.getElementById("sheet-content").replaceChildren();
    if (opener?.isConnected) opener.focus({ preventScroll: true });
  };
  const close = () => { if (history.state?.sheet) history.back(); else hide(); };
  const walk = (step) => {
    const all = order(), next = all[all.indexOf(open) + step];
    if (!next || !all.includes(open)) return;
    show(next);
    links().find((a) => a.pathname === next).scrollIntoView({ block: "nearest" });
  };

  // First, so that a click on a card does not also open the loading line for a page that does not come.
  document.addEventListener("click", (e) => {
    const on = (selector) => e.target.closest?.(selector);
    if (on("[data-close-sheet]")) { close(); return; }
    if (on("[data-walk]")) { walk(Number(on("[data-walk]").dataset.walk)); return; }
    // A table row opens it too; in a checklist the row ticks.
    const opens = on("[data-sheet]") || (!on("a, button, input") && on("tr[data-sheet-row]")?.querySelector("[data-sheet]"));
    if (!opens || e.button || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey || document.querySelector(".has-selection")) return;
    e.preventDefault();
    show(opens.dataset.sheet || opens.pathname);
  }, true);
  document.addEventListener("keydown", (e) => {
    if (!open || document.querySelector("dialog[open]")) return;
    if (e.key === "Escape") { e.stopPropagation(); close(); return; }
    const step = { j: 1, k: -1 }[e.key.toLowerCase()];
    if (step && !e.ctrlKey && !e.metaKey && !e.altKey && !e.target.closest("input, textarea, select")) walk(step);
  }, true);
  // On the Gear page the panel of what is selected is under it.
  document.addEventListener("gear:picked", () => { if (open) close(); });
  // The address of what the page shows, which htmx changes with a filter, even while the sheet is open.
  const address = () => location.pathname + location.search;
  let here = address();
  for (const name of ["htmx:pushedIntoHistory", "htmx:replacedInHistory"]) document.addEventListener(name, () => { here = address(); });
  // Back closes it. Before htmx, which would load the page again (this script comes first).
  addEventListener("popstate", (e) => {
    if (address() !== here) { e.stopImmediatePropagation(); location.reload(); return; }  // back to other filters
    if (e.state?.sheet) { e.stopImmediatePropagation(); load(e.state.sheet); } else if (open) { e.stopImmediatePropagation(); hide(); }
  });
  // Back from the page of a Gear Item, to a page whose sheet was open.
  addEventListener("load", () => { if (sheet() && history.state?.sheet) load(history.state.sheet); });

  document.addEventListener("htmx:afterSettle", () => { if (open) mark(); });
  document.addEventListener("htmx:afterRequest", (e) => {
    const adds = e.detail.elt.closest?.("[data-adds]");
    if (adds && e.detail.successful) adds.classList.add("is-added");
  });
})();

// [data-filter]: typing hides what does not match among the [data-text] of its [data-filter-scope], ignoring accents.
document.addEventListener("input", (e) => {
  if (!e.target.matches("[data-filter]")) return;
  const plain = (text) => text.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase();
  const words = plain(e.target.value).split(/\s+/), scope = e.target.closest("[data-filter-scope]");
  scope.querySelectorAll("[data-text]").forEach((el) => { el.hidden = !words.every((w) => plain(el.dataset.text).includes(w)); });
  scope.querySelectorAll("section").forEach((part) => { part.hidden = !part.querySelector("[data-text]:not([hidden])"); });
});

// A menu closes once one chose in it, or clicks elsewhere.
document.addEventListener("click", (e) => {
  document.querySelectorAll("details.menu[open]").forEach((menu) => {
    if (!menu.contains(e.target) || e.target.closest(".menu > div")) menu.open = false;
  });
});

// Pack Lists and Treks: htmx changes what is chosen in place (hx-boost). The page then starts from its top, and on
// phones, where the left side is a row, the chosen one is brought into sight.
(function () {
  const inSight = () => {
    const chosen = document.querySelector(".browse-items > [aria-current]");
    if (chosen) chosen.parentElement.scrollLeft += chosen.getBoundingClientRect().left - 24;
  };
  document.addEventListener("DOMContentLoaded", inSight);
  document.addEventListener("htmx:afterSettle", (e) => {
    if (e.detail.elt.id !== "browse") return;
    inSight();
    if (scrollY > 0) scrollTo({ top: 0 });
  });
})();
