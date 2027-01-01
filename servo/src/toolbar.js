"use strict";
const $ = selector => document.querySelector(selector);
const address = $("#address");
const strip = $("#tabs");
const mark = "data:image/svg+xml;base64,LUMA_MARK";
const preview = document.createElement("span");
preview.id = "preview";
preview.textContent = "Servo preview";
$("nav").append(preview);
let editing = false, last = "", active = 0, serial = 0;
function send(cmd, value) {
  document.title = JSON.stringify({ serial: ++serial, cmd, value });
}
for (const el of document.querySelectorAll("[data-icon]")) {
  el.innerHTML = icon(el.dataset.icon);
}
for (const cmd of ["new", "back", "forward", "reload"]) {
  document.querySelector('[data-action="' + cmd + '"]').onclick = () => send(cmd);
}
address.placeholder = "Search or enter an address";
address.onfocus = () => { editing = true; address.select(); };
address.onblur = () => { editing = false; address.value = last; };
address.onkeydown = e => {
  if (e.isComposing) return;
  if (e.key === "Enter" && address.value.trim()) {
    e.preventDefault();
    const typed = address.value.trim();
    address.blur();
    send("go", typed);
  }
  if (e.key === "Escape") {
    address.blur();
    send("page");
  }
};
function updateToolbar(s) {
  const changed = active !== s.active;
  active = s.active;
  const current = s.tabs.find(t => t.id === active);
  last = current.url;
  if (!editing || changed) address.value = last;
  $("#back").disabled = !current.back;
  $("#forward").disabled = !current.forward;
  $("#reload").disabled = !last;
  const keep = new Set();
  for (const t of s.tabs) {
    const key = "tab-" + t.id;
    keep.add(key);
    let row = document.getElementById(key);
    if (!row) {
      row = document.createElement("div");
      row.className = "tab";
      row.id = key;
      row.setAttribute("role", "tab");
      row.tabIndex = 0;
      const img = document.createElement("img");
      img.src = mark;
      img.alt = "";
      const label = document.createElement("span");
      const close = document.createElement("button");
      close.className = "close";
      close.title = "Close tab";
      close.innerHTML = icon("cross");
      close.onclick = e => { e.stopPropagation(); send("close", t.id); };
      row.onclick = () => send("select", t.id);
      row.onkeydown = e => {
        if (e.target === row && e.key === "Enter") send("select", t.id);
      };
      row.append(img, label, close);
      strip.append(row);
    }
    row.setAttribute("aria-selected", String(t.id === active));
    row.querySelector("span").textContent = t.title || t.url || "New tab";
    row.title = t.title || t.url;
    row.querySelector(".close").setAttribute("aria-label", "Close " + (t.title || t.url || "tab"));
  }
  for (const node of Array.from(strip.children)) if (!keep.has(node.id)) node.remove();
  if (changed && !s.focus) address.blur();
  if (s.focus) { address.focus(); address.select(); }
  return !!(strip.offsetWidth && address.offsetWidth && document.getElementById("tab-" + active));
}
send("ready");
