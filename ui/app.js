"use strict";
const $ = (s) => document.querySelector(s),
  $$ = (s) => [...document.querySelectorAll(s)];
const bridge = window.chrome?.webview;
const webkitBridge = window.webkit?.messageHandlers?.luma;
const platform = "LUMA_TARGET_OS";
const isWindows = platform === "windows";
const isMac = platform === "macos";
document.documentElement.dataset.platform = platform;
function send(cmd, extra = {}) {
  const message = { cmd, ...extra };
  if (bridge) bridge.postMessage(message);
  else webkitBridge?.postMessage(JSON.stringify(message));
}
window.addEventListener("error", (e) => send("interfaceError", { message: e.message, line: e.lineno }));
const marks = LUMA_BUILTIN_MARKS;
const supportAddress = "TGpPYmh5a9MpwE4PLz4aCiR2in75MG1AXK";
const supportUrl = "https://tronscan.org/#/address/" + supportAddress;
let locale = "en";
let translations = Object.create(null);

function tr(key, values = {}, form = "") {
  const text = translations[key + "|" + form] ?? translations[key] ?? key;
  const label = text.replace(/\{(\w+)\}/g, (token, name) => values[name] ?? token);
  if (isMac && key === "Downloads (Ctrl+J)") return label.replace("Ctrl+J", "⇧⌘J");
  return isMac ? label.replace("Ctrl+Shift+", "⇧⌘").replace("Ctrl+", "⌘")
    .replace("Alt+F4", "⌘Q").replace("Alt+Left", "⌘[").replace("Alt+Right", "⌘]").replace("F11", "⌃⌘F") : label;
}

// Remember the shell's English labels. Never translate page titles, bookmarks or user input.
const labels = [];
for (const node of $$("[title], [aria-label]")) {
  for (const attr of ["title", "aria-label"]) {
    const key = node.getAttribute(attr);
    if (key) labels.push(() => node.setAttribute(attr, tr(key)));
  }
}
for (const el of $$("#links [data-go], #theme, #allstars")) {
  const node = el.lastChild;
  const key = node.textContent;
  labels.push(() => { node.textContent = tr(key); });
}
function tabSearchHint() {
  const button = $("#tabmenu");
  const keys = isMac ? "⇧⌘A" : "Ctrl+Shift+A";
  button.title = tr("Search tabs") + " (" + keys + ")";
  button.setAttribute("aria-keyshortcuts", isMac ? "Meta+Shift+A" : "Control+Shift+A");
}
tabSearchHint();
labels.push(tabSearchHint);
function setLocale(message) {
  locale = message.locale;
  translations = Object.assign(Object.create(null), message.labels);
  document.documentElement.lang = locale;
  labels.forEach((update) => update());
  for (const el of $$("[data-icon][title]")) el.setAttribute("aria-label", el.title);
  // The native hosts send the locale before the first library and tab state.
  // Apply labels immediately, without building a placeholder profile.
  if (!hasLibrary && !hasState) return;
  lastLib = "";
  barSource = null;
  for (const node of tabNodes.values()) node.summary = null;
  library();
  refresh();
  if (panel === "settings") {
    prefs();
    $("#language").focus();
  }
}
function pinTitle(link) {
  const defaults = {
    "https://vk.com/": "VK",
    "https://www.google.com/maps": "Maps",
    "https://en.wikipedia.org/": "Wikipedia",
  };
  return defaults[link.url] === link.title ? tr(link.title) : link.title;
}
const ico = {
  key: "M10.5 14a6 6 0 1 1 3 3H11l-2 2H6l-2 2H2v-4l3-3zM17 8.5h.01",
  external: "M10 5H4v15h15v-6M13 4h7v7M20 4 9 15",
  down: "M6 9l6 6 6-6",
  up: "M6 15l6-6 6 6",
  print: "M6 9V3h12v6M6 17H3V9h18v8h-3M6 14h12v7H6zM17 12h1",
  back: "M20 12H4m7-7-7 7 7 7",
  forward: "M4 12h16m-7-7 7 7-7 7",
  plus: "M12 4v16M4 12h16",
  min: "M5 12h14",
  max: "M5 5h14v14H5z",
  restore: "M8 8V4h12v12h-4 M4 8h12v12H4z",
  cross: "M5 5l14 14M19 5 5 19",
  reload: "M19 10a7.4 7.4 0 1 0 .1 5M19 4v6h-6",
  star: "M12 2.6 15 9l7 .9-5.1 4.9 1.2 6.9-6.1-3.3-6.1 3.3 1.2-6.9L2 9.9 9 9z",
  download: "M12 3v12m-5-5 5 5 5-5M4 15v5h16v-5",
  search: "M16 10.5A6.5 6.5 0 1 1 3 10.5a6.5 6.5 0 0 1 13 0ZM14 15l6 6",
  sliders:
    "M4 7h4m4 0h8M4 17h8m4 0h4M12 7a2.3 2.3 0 1 1-4.6 0A2.3 2.3 0 0 1 12 7ZM16.6 17a2.3 2.3 0 1 1-4.6 0 2.3 2.3 0 0 1 4.6 0Z",
  pen: "M4 16 16.5 3.5a1.5 1.5 0 0 1 2 0l2 2a1.5 1.5 0 0 1 0 2L8 20l-5 1zM14 6l4 4",
  sleep: "M20.5 14A9 9 0 0 1 10 3.5 9 9 0 1 0 20.5 14Z",
  history: "M4 10a8.4 8.4 0 1 1 1 7M3 4v6h6m3-3v5l3 2",
  tabs: "M3 4h18v16H3zM3 9h18m-9-5v5",
  globe: "M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0ZM3 12h18M12 3a15 15 0 0 0 0 18 15 15 0 0 0 0-18Z",
  settings:
    "M10 2h4l.7 2.3 2 .9 2.1-1.1 2.4 3.5-1.6 1.9.4 2.4 2 1-1.2 4.2-2.4-.2-1.6 1.8.2 2.2-4 1.1-1.2-2-2.4-.4-1.8 1.6-3.5-2.5 1-2.2-.9-2L2 14v-4l2.3-.7.9-2-1-2L7.6 3l1.8 1.5ZM15.5 12a3.5 3.5 0 1 1-7 0 3.5 3.5 0 1 1 7 0Z",
  full: "M4 9V4h5m6 0h5v5m0 6v5h-5m-6 0H4v-5",
  pin: "M8 3h8m-7 0v6l-4 5v1h14v-1l-4-5V3m-3 12v6",
  edit: "M4 16L16 4l4 4L8 20H4zM14 6l4 4",
  duplicate: "M8 8h12v12H8zM4 16V4h12",
  speaker: "M3 9h4l5-4v14l-5-4H3zM16 8a6 6 0 0 1 0 8m3-11a10 10 0 0 1 0 14",
  mute: "M3 9h4l5-4v14l-5-4H3zM16 9l6 6m-6 0 6-6",
  bin: "M3 6h18m-16 0 1 15h12l1-15M9 6V3h6v3m-5 4v7m4-7v7",
  code: "M8 6 2 12l6 6m8-12 6 6-6 6m-2-15-4 18",
  info: "M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0ZM12 11v6m0-10v.3",
};
function icon(name) {
  const path =
    name === "dots" || name === "grid"
      ? (name === "grid" ? [5, 12, 19] : [12])
          .map((x) =>
            [5, 12, 19]
              .map(
                (y) =>
                  `<circle cx="${x}" cy="${y}" r="${name === "grid" ? 1.65 : 2.15}" fill="currentColor" stroke="none"/>`,
              )
              .join(""),
          )
          .join("")
      : `<path d="${ico[name] || ""}"/>`;
  return `<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round" stroke-width="1.8">${path}</svg>`;
}
const esc = (s) =>
  String(s ?? "").replace(
    /[&<>"']/g,
    (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c],
  );
const img = (key, cn = "") => `<img alt="" class="${cn}" src="${marks[key]}">`;
const favicon = (t) =>
  t.busy
    ? '<i class="spin"></i>'
    : t.icon && /^[\w+/=]+$/.test(t.icon)
      ? `<img alt="" src="data:image/png;base64,${t.icon}">`
      : !t.url
        ? img("app")
        : icon(t.mute ? "mute" : "globe");
const exactHost = (url) => {
  try {
    return new URL(url).hostname;
  } catch {
    return "";
  }
};
const urlHost = (url) => exactHost(url).replace(/^www\./, "");
let hasLibrary = false, hasState = false;
let db = { stars: [], history: [], pins: [], theme: "system", engine: "Google" },
  state = { active: 1, tabs: [{ id: 1, title: tr("New tab"), url: "" }], home: true, zoom: 100 },
  panel = "",
  editing = false,
  marked = -1,
  dragging = 0,
  toastTimer,
  lastLib = "",
  priorAddress = "",
  stamp = "";
const current = () => state.tabs.find((t) => t.id === state.active) || state.tabs[0];
const addr = $("#address"),
  query = $("#query"),
  pop = $("#panel"),
  toast = $("#toast"),
  tablist = $("#tabs");
$$("[data-icon]").forEach((b) => {
  b.innerHTML = icon(b.dataset.icon);
  if (b.title) b.setAttribute("aria-label", b.title);
});
function theme() {
  let t = db.theme;
  if (t === "system") t = matchMedia("(prefers-color-scheme:dark)").matches ? "dark" : "light";
  document.documentElement.dataset.theme = t;
  const style = document.documentElement.style;
  if (t === "dark" && /^#[0-9a-f]{6}$/i.test(db.accent)) {
    style.setProperty("--accent", db.accent);
    style.setProperty("--strip", `color-mix(in srgb, ${db.accent} 15%, #101217)`);
    style.setProperty("--surface", `color-mix(in srgb, ${db.accent} 20%, #191a1d)`);
    style.setProperty("--page", `color-mix(in srgb, ${db.accent} 14%, #22242a)`);
  } else for (const k of ["--accent", "--strip", "--surface", "--page"]) style.removeProperty(k);
}
matchMedia("(prefers-color-scheme:dark)").addEventListener("change", theme);
function symbol(link) {
  const h = urlHost(link.url);
  const map = {
    "youtube.com": ["yt"],
    "vk.com": ["vk"],
    "github.com": ["github", "mono"],
    "google.com": ["maps", "map"],
    "chatgpt.com": ["chatgpt"],
    "en.wikipedia.org": ["wiki", "wiki"],
  };
  return map[h] ? img(...map[h]) : esc((link.title || h)[0]?.toUpperCase());
}
function pathOf(l) {
  const group =
    l.group === "other"
      ? tr("Other bookmarks")
      : l.group === "synced"
        ? tr("Mobile bookmarks")
        : tr("Bookmarks bar");
  return [group, ...(l.folders || [])].join(" / ");
}
function prettyIcon(l) {
  const h = urlHost(l.url);
  const known = {
    "youtube.com": "yt",
    "vk.com": "vk",
    "google.com": "g",
    "github.com": "github",
    "chatgpt.com": "chatgpt",
    "en.wikipedia.org": "wiki",
  };
  if (Object.hasOwn(known, h)) return img(known[h]);
  return `<span class="initial">${esc([...(h || l.title || "•")][0].toUpperCase())}</span>`;
}
const folderMark =
  '<svg class="folderIcon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M2.5 6Q2.5 4 4.5 4H10L13 7H20Q22 7 22 9V18Q22 20 20 20H4Q2.5 20 2.5 18Z"/></svg>';
const bookmarkBatch = 80;
let libraryRevision = 0,
  barItems = [],
  barLimit = 0,
  barSource = null;
// Snapshots are immutable. Compare just the fields shown in the bar instead
// of serializing every bookmark and keeping another string copy of the list.
function sameBarLinks(a, b) {
  if (a === b) return true;
  if (!a || a.length !== b.length) return false;
  return a.every((link, i) => {
    const other = b[i];
    return link.title === other.title && link.url === other.url && link.group === other.group &&
      (link.folders?.length || 0) === (other.folders?.length || 0) &&
      (!link.folders?.length || link.folders.every((part, j) => part === other.folders[j]));
  });
}
function renderBar() {
  const enabled = !!db.show_bar;
  document.body.classList.toggle("withbar", enabled);
  $("#bookmarkbar").hidden = !enabled;
  $("#pins").hidden = db.show_pins === false;
  if (!enabled) {
    if (barSource || barItems.length) {
      $("#barlinks").replaceChildren();
      barItems = [];
      barLimit = 0;
      barSource = null;
    }
    return;
  }
  if (sameBarLinks(barSource, db.stars)) return;
  barSource = db.stars;
  barItems = [];
  const folders = new Map();
  for (const l of db.stars) {
    if (l.group && l.group !== "bookmark_bar") continue;
    if (l.folders?.length) {
      const title = l.folders[0];
      let item = folders.get(title);
      if (!item) {
        item = { title, children: [], index: barItems.length };
        folders.set(title, item);
        barItems.push(item);
      }
      item.children.push(l);
    } else barItems.push(l);
  }
  $("#barlinks").replaceChildren();
  $("#allstars").innerHTML = folderMark + tr("All bookmarks");
  fitBar();
}
function fitBar() {
  if (!db.show_bar) return;
  const wrap = $("#barlinks"),
    more = $("#overflow");
  // A button is at least 34 CSS pixels wide. Keep overflow entries in data
  // until the user opens the menu or grows the window.
  const start = wrap.childElementCount;
  const end = Math.min(barItems.length, Math.ceil(innerWidth / 34) + 1);
  if (start < end) {
    const html = barItems.slice(start, end)
      .map((l) =>
        `<button title="${esc(l.title)}" ${l.children ? `data-folder="${l.index}"` : `data-go="${esc(l.url)}"`}>${l.children ? folderMark : prettyIcon(l)}<span class="ellipsis">${esc(l.title)}</span></button>`,
      )
      .join("");
    wrap.insertAdjacentHTML("beforeend", html);
  }
  const all = [...wrap.children];
  all.forEach((b) => (b.hidden = false));
  more.hidden = true;
  if (all.length === barItems.length && wrap.scrollWidth <= wrap.clientWidth) {
    barLimit = all.length;
    return;
  }
  more.hidden = false;
  const limit = wrap.getBoundingClientRect().right;
  const n = all.findIndex((b) => b.getBoundingClientRect().right > limit);
  barLimit = n === -1 ? all.length : n;
  all.slice(barLimit).forEach((b) => (b.hidden = true));
}
window.addEventListener("resize", fitBar);
function barPopup(at, folder, revision = libraryRevision) {
  // Keep the entries and revision that were visible when the popup opened.
  const items = folder ? folder.children : barItems;
  let cursor = folder ? 0 : barLimit;
  function batch() {
    const html = [], end = Math.min(cursor + bookmarkBatch, items.length);
    for (; cursor < end; cursor++) {
      const l = items[cursor];
      const label = l.folders?.length > 1 ? l.folders.slice(1).join(" / ") + " / " + l.title : l.title;
      const target = l.children ? `data-folder="${cursor}"` : `data-go="${esc(l.url)}"`;
      html.push(`<button class="row" title="${esc(label)}" ${target}>${l.children ? folderMark : icon("globe")}<span class="ellipsis">${esc(label)}</span>${l.children ? "›" : ""}</button>`);
    }
    return html.join("");
  }
  const open = folder?.title.trim() ? `<button class="row" id="openFolder" aria-haspopup="dialog">${icon("tabs")}<span>${esc(tr("Open all"))}</span>${items.length}</button><hr>` : "";
  show("folder", open + `<div id="folderRows">${batch()}</div>` +
    `<button class="moreBookmarks" id="moreFolder" ${cursor === items.length ? "hidden" : ""}>${esc(tr("Show more bookmarks"))}</button>`,
    { left: at, top: 119, width: 328 });
  const rows = $("#folderRows"), more = $("#moreFolder");
  if (open) $("#openFolder").onclick = () => confirmFolder(
    { group: "bookmark_bar", folders: [folder.title] }, items.length, revision);
  rows.onclick = (e) => {
    const child = e.target.closest("[data-folder]");
    if (child) barPopup(child.getBoundingClientRect().left, items[+child.dataset.folder], revision);
  };
  more.onclick = () => {
    const previous = rows.lastElementChild;
    rows.insertAdjacentHTML("beforeend", batch());
    more.hidden = cursor === items.length;
    previous?.nextElementSibling?.focus();
    bounds();
  };
  ($("#openFolder") || rows.firstElementChild)?.focus({ preventScroll: true });
}
document.addEventListener("click", (e) => {
  const el = e.target.closest("#barlinks [data-folder],#overflow");
  if (!el) return;
  barPopup(el.getBoundingClientRect().left, el.id === "overflow" ? null : barItems[+el.dataset.folder]);
});
function optionSwitch(command, label, on) {
  return `<label class="switch">${label}<input type="checkbox" data-switch="${command}" ${on ? "checked" : ""}></label>`;
}
document.addEventListener("change", (e) => {
  const key = e.target.dataset.switch;
  if (key) send(key);
});

function library() {
  theme();
  renderBar();
  const q = tr("Search {engine} or type a URL", { engine: tr(db.engine) });
  addr.placeholder = q;
  query.placeholder = q;
  const key = JSON.stringify([db.pins, db.engine]);
  if (key !== lastLib) {
    lastLib = key;
    $("#logo").innerHTML = db.engine === "Google" ? img("google") : esc(db.engine);
    $("#pins").innerHTML =
      db.pins
        .map(
          (l, i) =>
            `<div class="pin"><button data-go="${esc(l.url)}" title="${esc(l.url)}"><span class="orb">${symbol(l)}</span><span>${esc(pinTitle(l))}</span></button><button data-edit="${i}" class="pinopts" title="${esc(tr("Edit shortcut"))}">${icon("dots")}</button></div>`,
        )
        .join("") +
      (db.pins.length < 10
        ? `<div class="pin"><button data-action="pin"><span class="orb add">${icon("plus")}</span><span>${esc(tr("Add shortcut"))}</span></button></div>`
        : "");
  }
  if (panel === "stars") list(panel);
  if (panel === "history") refreshHistory();
}
function updateStar() {
  const url = current().url;
  const saved = !state.home && db.stars.some((l) => l.url === url),
    star = $("#star");
  star.classList.toggle("saved", saved);
  star.title = (saved ? tr("Remove bookmark") : tr("Bookmark this tab")) + " (Ctrl+D)";
  if (isMac) star.title = star.title.replace("Ctrl+D", "⌘D");
  star.setAttribute("aria-label", star.title);
  star.hidden = state.home;
}
// Keep a stable element for each rendered tab. A background title or icon
// update should leave the other tabs, their images and keyboard focus alone.
const tabNodes = new Map();
let strip = null;

function updateTab(tab, index) {
  let node = tabNodes.get(tab.id);
  if (!node) {
    node = document.createElement("div");
    node.dataset.tab = tab.id;
    node.draggable = true;
    node.setAttribute("role", "tab");
    node.setAttribute("aria-haspopup", "menu");
    tabNodes.set(tab.id, node);
  }
  const old = node.summary;
  if (!old || old.title !== tab.title || old.pinned !== tab.pinned ||
      old.sleeping !== tab.sleeping || old.busy !== tab.busy || old.mute !== tab.mute ||
      old.icon !== tab.icon || old.url !== tab.url) {
    node.summary = { ...tab };
    node.title = tab.title + (tab.pinned ? tr(" · Pinned") : "") +
      (tab.sleeping ? tr(" · Loads when selected") : "");
    node.setAttribute("aria-label", node.title);
    node.className = "tab" + (tab.sleeping ? " sleeping" : "") + (tab.pinned ? " pinned" : "");
    const close = tab.pinned ? "" :
      `<button class="close" title="${esc(tr("Close tab (Ctrl+W)"))}" data-close="${tab.id}">${icon("cross")}</button>`;
    node.innerHTML = favicon(tab) + (tab.pinned ? "" : `<span dir="auto">${esc(tab.title)}</span>`) +
      (tab.mute ? icon("mute") : "") + close;
  }
  const active = index === strip.selected;
  if (node.selectedTab !== active) {
    node.selectedTab = active;
    node.setAttribute("aria-selected", active);
    node.tabIndex = active ? 0 : -1;
  }
  if (node.ordinal !== index) {
    node.ordinal = index;
    node.setAttribute("aria-posinset", index + 1);
  }
  if (node.total !== strip.count) {
    node.total = strip.count;
    node.setAttribute("aria-setsize", strip.count);
  }
  const left = strip.windowed ? tabLeft(index) : null;
  if (node.position !== left) {
    node.position = left;
    node.style.left = left == null ? "" : left + "px";
  }
  return node;
}

// Pinned tabs form a prefix. In compact mode only the active regular tab
// is wider, so we can position any tab without measuring its predecessors.
function tabLeft(index) {
  const { pinned, selected } = strip;
  return Math.min(index, pinned) * 42 + Math.max(0, index - pinned) * 76 +
    (selected >= pinned && selected < index ? 32 : 0);
}
function tabAt(x) {
  let lo = 0, hi = strip.count;
  while (lo + 1 < hi) {
    const mid = Math.floor((lo + hi) / 2);
    if (tabLeft(mid) <= x) lo = mid;
    else hi = mid;
  }
  return lo;
}
function revealTab(left, right, width) {
  if (left < tablist.scrollLeft) tablist.scrollLeft = left;
  else if (right > tablist.scrollLeft + width) tablist.scrollLeft = right - width;
}
function renderStrip(reveal = -1) {
  const { count, selected, windowed, tabs } = strip;
  let start = 0, end = count;
  const focused = +document.activeElement?.closest("[data-tab]")?.dataset.tab;
  const indices = [];
  if (windowed) {
    const width = tablist.clientWidth;
    if (reveal >= 0) revealTab(tabLeft(reveal), tabLeft(reveal + 1), width);
    const scroll = tablist.scrollLeft;
    start = Math.max(0, tabAt(scroll) - 5);
    end = Math.min(count, tabAt(scroll + width) + 6);
    // Keyboard focus, selection and a drag can each be outside the viewport.
    for (const i of [selected, focused && tabs.findIndex(t => t.id === focused),
      dragging ? tabs.findIndex(t => t.id === dragging) : -1]) {
      if (Number.isInteger(i) && i >= 0 && (i < start || i >= end) && !indices.includes(i)) indices.push(i);
    }
  }
  for (let i = start; i < end; i++) indices.push(i);
  if (indices.length !== end - start) indices.sort((a, b) => a - b);

  const keep = new Set(indices.map(i => tabs[i].id));
  for (const [id, node] of tabNodes) {
    if (!keep.has(id)) {
      node.remove();
      tabNodes.delete(id);
    }
  }
  let next = tablist.firstElementChild;
  for (const i of indices) {
    const node = updateTab(tabs[i], i);
    if (node !== next) tablist.insertBefore(node, next);
    next = node.nextElementSibling;
  }
}
function refreshTabs() {
  if (dragging) return;
  const { tabs, active } = state;
  const count = tabs.length, windowed = count > 128;
  const selected = tabs.findIndex(t => t.id === active);
  let pinned = 0;
  while (pinned < count && tabs[pinned].pinned) pinned++;
  const switched = strip?.active !== active;
  const moved = switched || selected !== strip.selected || pinned !== strip.pinned;
  const resize = moved || strip.count !== count;
  const focused = +document.activeElement?.dataset.tab;
  strip = { tabs, active, count, selected, pinned, windowed };
  if (resize) {
    tablist.classList.toggle("windowed", windowed);
    if (windowed) {
      tablist.classList.add("tiny");
      tablist.style.setProperty("--extent", tabLeft(count) + "px");
    } else tablist.style.removeProperty("--extent");
  }
  renderStrip(moved ? selected : -1);
  if (focused) (tabNodes.get(switched ? active : focused) || tabNodes.get(active))?.focus({ preventScroll: true });
  if (resize && !windowed) tabSize();
}
function refresh() {
  const t = current();
  refreshTabs();
  $("#max").innerHTML = icon(state.max ? "restore" : "max");
  $("#max").title = state.max ? tr("Restore") : tr("Maximize");
  $("#home").hidden = !state.home;
  document.body.classList.toggle("browsing", !state.home);
  $("#back").disabled = !state.back;
  $("#forward").disabled = !state.forward;
  $("#reload").dataset.action = t.busy ? "stop" : "reload";
  $("#reload").innerHTML = icon(t.busy ? "cross" : "reload");
  $("#reload").title = t.busy ? tr("Stop") : tr("Reload (Ctrl+R)");
  for (const el of [$("#reload"), $("#max"), $("#star")]) el.setAttribute("aria-label", el.title);
  $("#site").innerHTML = state.home
    ? db.engine === "Google"
      ? img("g")
      : icon("search")
    : icon("sliders");
  $("#site").classList.toggle("empty", state.home);
  if (!editing || priorAddress !== state.active) {
    addr.value = t.url || "";
    priorAddress = state.active;
    editing = false;
  }
  if (!state.home) {
    query.value = "";
    $("#qclear").hidden = true;
  }
  updateStar();
  if (panel === "tabs") refreshTabSearch();
  if (panel === "menu" && $("#percent")) $("#percent").textContent = state.zoom + "%";
}
function tabSize() {
  if (!strip) return;
  if (strip.windowed) {
    renderStrip(strip.selected);
    return;
  }
  const width = tablist.clientWidth;
  const tiny = width / strip.count < 86;
  tablist.classList.toggle("tiny", tiny);
  const active = tabNodes.get(strip.active);
  if (tiny && active) revealTab(active.offsetLeft, active.offsetLeft + active.offsetWidth, width);
}
tablist.addEventListener("scroll", () => {
  if (strip?.windowed) renderStrip();
});
tablist.addEventListener("wheel", (event) => {
  if (!event.deltaY || event.ctrlKey || tablist.scrollWidth <= tablist.clientWidth) return;
  event.preventDefault();
  tablist.scrollLeft += event.deltaY * (event.deltaMode === 1 ? 20 : 1);
}, { passive: false });
window.addEventListener("resize", () => {
  tabSize();
  if (panel && isWindows) hide();
  else if (panel) bounds();
});
function bounds() {
  const el = !pop.hidden ? pop : !toast.hidden ? toast : null;
  const r = el?.getBoundingClientRect(),
    rect = r ? [Math.floor(r.left), Math.floor(r.top), Math.ceil(r.right), Math.ceil(r.bottom)] : null;
  const code = String(rect);
  if (stamp !== code) {
    stamp = code;
    send("panel", { rect });
  }
}
new ResizeObserver(bounds).observe(pop);
function hide() {
  if (panel === "confirmUnload") {
    tabNodes.get(+$("#panel [data-unload]").dataset.unload)?.focus({ preventScroll: true });
  }
  if (panel === "find") {
    clearTimeout(findTimer);
    send("endFind", { id: findTab });
    findTab = 0;
  }
  pop.hidden = true;
  panel = "";
  pop.replaceChildren();
  marked = -1;
  bounds();
}
function notify(s) {
  clearTimeout(toastTimer);
  toast.hidden = false;
  toast.textContent = s;
  bounds();
  toastTimer = setTimeout(() => {
    toast.hidden = true;
    bounds();
  }, 1900);
}
function show(type, html, { left, right = 9, top = 85, width = 315 } = {}) {
  if (panel === "find" && type !== "find") hide();
  panel = type;
  pop.hidden = false;
  pop.style.width = width + "px";
  pop.style.left = left == null ? "auto" : Math.max(6, Math.min(innerWidth - width - 6, left)) + "px";
  pop.style.right = left == null ? right + "px" : "auto";
  pop.style.top = top + "px";
  pop.innerHTML = html;
  if (isMac) for (const hint of pop.querySelectorAll("kbd")) {
    const macKeys = { "Ctrl+H": "⌘Y", "Ctrl+J": "⇧⌘J", "Alt+F4": "⌘Q" };
    hint.textContent = macKeys[hint.textContent] ??
      hint.textContent.replace("Ctrl+Shift+", "⇧⌘").replace("Ctrl+", "⌘");
  }
  pop.scrollTop = 0;
  const space = Math.max(5, Math.min(innerHeight - pop.offsetHeight - 8, top));
  pop.style.top = space + "px";
  bounds();
}
const heading = (title) =>
  `<h3>${esc(title)}<button class="icon" title="${esc(tr("Close"))}" data-action="hide">${icon("cross")}</button></h3>`;
const item = (pic, text, cmd, hot = "", extra = "") =>
  `<button class="row" data-action="${cmd}" ${extra}>${icon(pic)}<span>${esc(text)}</span><kbd>${esc(hot)}</kbd></button>`;
document.addEventListener("contextmenu", (e) => {
  const target = e.target.closest("[data-go]");
  if (!target) return;
  const url = target.dataset.go;
  if (![...db.stars, ...db.pins].some((l) => l.url === url)) return;
  e.preventDefault();
  show(
    "shortcutMenu",
    heading(urlHost(url)) +
      '<button id="here" class="row">' +
      icon("tabs") +
      esc(tr("Open in Luma")) + "</button>" +
      '<button id="originalBrowser" class="row">' +
      icon("external") +
      esc(tr("Open in Chrome")) + "</button>",
    { left: e.clientX, top: e.clientY, width: 288 },
  );
  $("#here").onclick = () => go(url);
  $("#originalBrowser").onclick = () => {
    hide();
    send("chromeBookmark", { url });
  };
});
function menu() {
  const disabled = state.home ? "disabled" : "";
  show(
    "menu",
    item("plus", tr("New tab"), "new", "Ctrl+T") +
      (state.recovery ? item("restore", tr("Restore tabs"), "recovery", String(state.recovery)) : "") +
      item(
        "history",
        tr("Reopen closed tab"),
        "reopen",
        "Ctrl+Shift+T",
        state.reopen ? "" : "disabled",
      ) +
      "<hr>" +
      item("external", tr("Open in Chrome"), "openChrome") +
      item("key", tr("Passwords and import"), "vault") +
      item("history", tr("History"), "history", "Ctrl+H") +
      item("download", tr("Downloads"), "downloads", "Ctrl+J") +
      item("star", tr("Bookmarks"), "stars", "Ctrl+Shift+O") +
      item("tabs", tr("Bookmark all tabs"), "bookmarkAll", "Ctrl+Shift+D", state.tabs.some(t => t.url) ? "" : "disabled") +
      `<hr><div class="zoom"><span>${esc(tr("Zoom"))}</span><button class="icon" data-action="out" title="${esc(tr("Zoom out"))}" ${disabled}>${icon("min")}</button><button id="percent" data-action="reset" ${disabled}>${state.zoom}%</button><button class="icon" data-action="in" title="${esc(tr("Zoom in"))}" ${disabled}>${icon("plus")}</button><button class="icon" title="${esc(tr("Full screen (F11)"))}" data-action="fullscreen" ${disabled}>${icon("full")}</button></div><hr>` +
      item("reload", tr("Reload without cache"), "reloadBypass", isMac ? "⇧⌘R" : "Ctrl+Shift+R", disabled) +
      item("search", tr("Find in page"), "find", "Ctrl+F", disabled) +
      item("print", tr("Print…"), "print", "Ctrl+P", disabled) +
      item("code", tr("Developer tools"), "devtools", "F12", disabled) +
      item("settings", tr("Settings"), "settings") +
      item("info", tr("About Luma"), "about") +
      "<hr>" +
      item("cross", tr("Exit"), "closeWindow", "Alt+F4"),
    { width: 344 },
  );
}
function historyFilters() {
  return `<div class="historyFilters">
    <select id="historyHost" aria-label="${esc(tr("Filter by site"))}"></select>
    <select id="historyRange" aria-label="${esc(tr("Filter by date"))}">
      <option value="">${esc(tr("All dates"))}</option>
      <option value="1">${esc(tr("Today"))}</option>
      <option value="7">${esc(tr("Last 7 days"))}</option>
      <option value="30">${esc(tr("Last 30 days"))}</option>
    </select></div>`;
}
function historySites(select, hosts) {
  const selected = select.value, names = new Set(hosts.filter(Boolean));
  // Removing the last visit to the selected site must not broaden the search.
  if (selected) names.add(selected);
  const sorted = [...names].sort();
  if (select.length === sorted.length + 1 && sorted.every((h, i) => select.options[i + 1].value === h)) return;
  select.replaceChildren(new Option(tr("All sites"), ""), ...sorted.map(h => new Option(h, h)));
  select.value = selected;
}
function historyDates(days) {
  const now = new Date(), y = now.getFullYear(), m = now.getMonth(), d = now.getDate();
  // Local calendar days can be shorter or longer than 24 hours.
  return [new Date(y, m, d + 1 - days) / 1000, new Date(y, m, d + 1) / 1000];
}
function refreshHistory() {
  // Keep the live search input (including its selection) and any focused result.
  const focus = document.activeElement, row = focus?.closest("#rows [data-go]");
  const scroll = pop.scrollTop;
  list("history", true);
  if (row) {
    const next = $$("#rows [data-go]").find(el => el.dataset.go === row.dataset.go);
    const target = focus === row ? next : next?.querySelector("[data-remove]");
    (target || $("#filter")).focus({ preventScroll: true });
  }
  pop.scrollTop = scroll;
}
function refreshTabSearch() {
  // Reuse the input so native state events cannot interrupt typing or composition.
  const focus = document.activeElement, row = focus?.closest("#rows .tabChoice");
  const scroll = pop.scrollTop, id = row?.querySelector("[data-select]").dataset.select;
  const index = row && [...row.parentNode.children].indexOf(row);
  list("tabs", true);
  if (row || (focus === $("#moreTabs") && focus.hidden)) {
    const items = $$("#rows .tabChoice");
    const target = items.find(item => item.querySelector("[data-select]").dataset.select === id) ||
      items[Math.min(index ?? items.length, items.length - 1)];
    const control = target?.querySelector(focus.hasAttribute("data-close") ? "[data-close]" : "[data-select]");
    (control || $("#filter")).focus({ preventScroll: true });
  }
  pop.scrollTop = scroll;
}
function tabSearchKeys(field, rows, more) {
  field.onkeydown = rows.onkeydown = more.onkeydown = (e) => {
    if (e.isComposing || e.altKey || e.ctrlKey || e.metaKey || e.shiftKey) return;
    if (e.key === "Enter" && e.target === field) {
      e.preventDefault();
      rows.querySelector("[data-select]")?.click();
      return;
    }
    if (e.key !== "ArrowDown" && e.key !== "ArrowUp") return;
    e.preventDefault();
    const down = e.key === "ArrowDown", row = e.target.closest(".tabChoice");
    if (down && !more.hidden && (e.target === more || row === rows.lastElementChild)) {
      more.click();
      return;
    }
    const next = row ? (down ? row.nextElementSibling : row.previousElementSibling) :
      (down ? rows.firstElementChild : rows.lastElementChild);
    const result = next?.querySelector("[data-select]");
    if (result) result.focus();
    else {
      field.focus({ preventScroll: true });
      pop.scrollTop = 0;
    }
  };
}
function list(which, reuse = false) {
  const tabs = which === "tabs", hist = which === "history", stars = which === "stars";
  const title = tabs ? tr("Search tabs") : hist ? tr("History") : tr("Bookmarks");
  const a = tabs ? state.tabs : hist ? db.history : db.stars;
  const old = panel === which ? $("#filter")?.value || "" : "";
  const tools = stars ? '<div class="bookmarkTools">' +
    '<button data-action="addBookmark">' + icon("plus") + esc(tr("Add bookmark")) + '</button>' +
    '<button data-action="bookmarkAll">' + esc(tr("Bookmark all tabs")) + '</button>' +
    (a.some(l => l.folders?.[0]?.trim()) ? '<button id="chooseFolder" data-action="chooseFolder" aria-haspopup="dialog">' +
      folderMark + esc(tr("Open folder")) + '</button>' : "") + '</div>' : "";
  if (!reuse) show(
    which,
    heading(title) + tools +
      `<input class="input" id="filter" placeholder="${esc(tr("Search"))}" value="${esc(old)}" aria-label="${esc(tabs ? title : tr("Search"))}" aria-controls="rows">` +
      (hist ? historyFilters() : "") + '<div id="rows"></div>' +
      (tabs ? '<button class="moreBookmarks" id="moreTabs" aria-controls="rows" hidden>' + esc(tr("Show more tabs")) + '</button>' : "") +
      (stars ? '<button class="moreBookmarks" id="moreBookmarks" hidden>' + esc(tr("Show more bookmarks")) + '</button>' : "") +
      (hist ? '<div id="historyTools" hidden><hr>' + item("bin", tr("Clear history"), "clear") + "</div>" : ""),
    tabs ? { top: 40, left: 7, width: 370 } : { width: stars ? 434 : 416 },
  );
  const field = $("#filter"), rows = $("#rows"), more = $(tabs ? "#moreTabs" : "#moreBookmarks");
  const site = hist && $("#historyHost"), range = hist && $("#historyRange");
  const hosts = hist && a.map(l => exactHost(l.url));
  if (hist) {
    historySites(site, hosts);
    $("#historyTools").hidden = !a.length;
    site.onchange = () => {
      historySites(site, hosts);
      fill();
    };
    range.onchange = () => fill();
  }
  const date = hist && new Intl.DateTimeFormat(locale, {day:"numeric", month:"short"});
  // Keep the original library index. A search can return several entries with the same URL.
  let cursor = 0;
  function fill(append = false, limit = bookmarkBatch) {
    const q = field.value.toLowerCase();
    const host = site && site.value, days = range && Number(range.value);
    const filtered = q || host || days;
    const dates = days && historyDates(days);
    if (hist) {
      site.title = host || tr("All sites");
      $("#historyTools [data-action=clear] span").textContent = filtered ? tr("Clear all history") : tr("Clear history");
    }
    if (!append) {
      rows.replaceChildren();
      cursor = 0;
    }
    if (tabs) rows.dataset.limit = append ? Number(rows.dataset.limit) + limit : limit;
    const previous = rows.lastElementChild;
    const html = [];
    for (; cursor < a.length; cursor++) {
      const l = a[cursor];
      if (host && hosts[cursor] !== host) continue;
      if (dates && !(l.time >= dates[0] && l.time < dates[1])) continue;
      if (q && ![l.title, l.url, stars ? pathOf(l) : ""].join(" ").toLowerCase().includes(q)) continue;
      if (more && html.length === limit) break;
      if (tabs) {
        const close = esc(tr("Close tab") + " · " + l.title);
        html.push(`<div class="tabChoice">` +
          `<button class="row" data-select="${esc(l.id)}" title="${esc(l.url)}">` +
          `${favicon(l)}<span class="ellipsis">${esc(l.title)}<small>${esc(urlHost(l.url))}</small></span></button>` +
          `<button class="icon" data-close="${esc(l.id)}" title="${close}" aria-label="${close}">${icon("cross")}</button></div>`);
        continue;
      }
      const id = `data-go="${esc(l.url)}"`;
      const remove = `data-remove="${hist ? "forget" : "unstar"}" data-target="${esc(l.url)}" data-index="${hist ? -1 : cursor}"`;
      const when = hist && Number.isFinite(l.time) && Math.abs(l.time) < 8.64e12 ? date.format(l.time * 1000) + " · " : "";
      const edit = stars ? `<button class="icon" title="${esc(tr("Edit bookmark"))}" data-action="editBookmark" data-onid="${cursor}">${icon("edit")}</button>` : "";
      const hostname = hist ? hosts[cursor] : urlHost(l.url);
      html.push(`<div class="row" role="button" tabindex="0" ${id} title="${esc(l.url)}">${icon(hist ? "history" : "star")}<span class="ellipsis">${esc(l.title)}<small>${stars ? esc(pathOf(l)) + " · " : ""}${when}${esc(hostname)}</small></span>${edit}<button class="icon" title="${esc(tr("Remove"))}" ${remove}>${icon("cross")}</button></div>`);
    }
    if (more) more.hidden = cursor >= a.length;
    if (!append && !html.length)
      html.push(`<p>${esc(filtered ? tr("No matches") : hist ? tr("No browsing history yet") : tr("Press Ctrl+D to bookmark a page."))}</p>`);
    rows.insertAdjacentHTML("beforeend", html.join(""));
    if (append) {
      const next = previous?.nextElementSibling;
      (tabs ? next?.querySelector("[data-select]") : next)?.focus();
    }
    bounds();
  }
  field.oninput = () => {
    if (tabs) pop.scrollTop = 0;
    fill();
  };
  if (more) more.onclick = () => fill(true);
  if (tabs) tabSearchKeys(field, rows, more);
  fill(false, tabs && reuse ? Number(rows.dataset.limit) : bookmarkBatch);
  if (!reuse) field.focus();
}
// Keep original paths separate from the localized option text. Imported names can
// contain slashes and other characters that must not be parsed as separators.
function bookmarkFolders() {
  const found = new Map();
  for (const link of db.stars) {
    const group = link.group || "bookmark_bar", path = link.folders || [];
    for (let depth = group === "bookmark_bar" ? 1 : 0; depth <= path.length; depth++) {
      const entry = {group, folders: path.slice(0, depth)};
      const key = JSON.stringify(entry);
      if (found.has(key)) continue;
      found.set(key, entry);
    }
  }
  return [...found.values()];
}
function chooseFolder() {
  const revision = libraryRevision, stars = db.stars;
  const folders = bookmarkFolders().filter(folder => folder.folders.length && folder.folders.every(part => part.trim()));
  if (!folders.length) return;
  const title = tr("Open folder");
  show("folderChoice", `<div role="dialog" aria-label="${esc(title)}">` + heading(title) +
    `<label for="folderChoice">${esc(tr("Folder"))}</label><select id="folderChoice">` +
    folders.map((folder, i) => `<option value="${i}">${esc(pathOf(folder))}</option>`).join("") +
    `</select><div class="actions"><button data-action="hide">${esc(tr("Cancel"))}</button>` +
    `<button class="primary" id="openFolder" aria-haspopup="dialog">${esc(tr("Open all"))}</button></div></div>`,
    { width: 420 });
  const picker = $("#folderChoice");
  picker.focus();
  $("#openFolder").onclick = () => {
    const folder = folders[picker.selectedIndex];
    if (!folder) return;
    let count = 0;
    for (const link of stars) {
      if ((link.group || "bookmark_bar") === folder.group &&
          folder.folders.every((part, i) => link.folders?.[i] === part)) count++;
    }
    confirmFolder(folder, count, revision);
  };
}
function confirmFolder(folder, count, revision) {
  if (!count) return;
  const title = tr("Open folder?");
  const loading = count === 1 ? tr("The page loads in a new tab.") :
    tr("The first tab loads now. Other tabs load when selected.");
  show("confirmFolder", `<div role="dialog" aria-label="${esc(title)}" aria-describedby="folderPath folderSummary">` +
    heading(title) + `<p id="folderPath" dir="auto">${esc(pathOf(folder))}</p>` +
    `<p id="folderSummary">${esc(tr("Tabs to open"))} <strong id="folderCount">${count}</strong><br>${esc(loading)}</p>` +
    `<div class="actions"><button data-action="hide">${esc(tr("Cancel"))}</button>` +
    `<button class="primary" id="confirmFolder">${esc(tr("Open all"))}</button></div></div>`,
    { width: 402 });
  $("#panel .actions [data-action=hide]").focus();
  $("#confirmFolder").onclick = () => {
    hide();
    if (!Number.isSafeInteger(revision) || revision <= 0) return notify(tr("This folder no longer exists"));
    const payload = {revision, folder, count};
    if (new TextEncoder().encode(JSON.stringify({cmd: "openFolder", ...payload})).length >= 32768)
      return notify(tr("This folder path is too long to open"));
    send("openFolder", payload);
  };
}
function bookmarkForm(all, index) {
  const original = index == null ? null : db.stars[index];
  if (index != null && !original) return;
  const urls = all ? state.tabs.map(tab => tab.url).filter(Boolean) : [];
  if (all && !urls.length) return notify(tr("No open pages to bookmark"));
  const folders = all ? [] : bookmarkFolders();
  const title = tr(all ? "Bookmark all tabs" : original ? "Edit bookmark" : "Add bookmark");
  const option = (value, text) => `<option value="${value}">${esc(text)}</option>`;
  const options = [
    original ? option("keep", pathOf(original)) : "",
    option("bar", tr("Bookmarks bar")),
    ...folders.map((folder, id) => option(id, pathOf(folder))),
    option("new", tr("New folder on bookmarks bar")),
  ].join("");
  const input = (id, label, value = "") =>
    `<label for="${id}">${esc(tr(label))}</label><input id="${id}" class="input" value="${esc(value)}" autocomplete="off">`;
  const fields = all ? `<p>${esc(tr("Open pages to save: {count}", {count: urls.length}))}</p>` :
    input("bookmarkTitle", "Name", original?.title || "") +
    input("bookmarkUrl", "URL", original?.url || "") +
    `<label for="bookmarkFolder">${esc(tr("Folder"))}</label><select id="bookmarkFolder">${options}</select>`;
  show("bookmarkEditor", heading(title) +
    `<form id="bookmarkForm">${fields}<div id="folderFields" ${all ? "" : "hidden"}>` +
    input("newFolder", "Folder name") +
    `</div><p role="alert" id="bookmarkError" hidden></p><div class="actions">` +
    `<button type="button" data-action="hide">${esc(tr("Cancel"))}</button>` +
    `<button type="submit" id="saveBookmark" class="primary">${esc(tr("Save"))}</button></div></form>`,
    { width: 406 });
  const picker = $("#bookmarkFolder"), save = $("#saveBookmark");
  if (picker) picker.onchange = () => {
    $("#folderFields").hidden = picker.value !== "new";
    if (picker.value === "new") $("#newFolder").focus();
  };
  $("#bookmarkForm").onsubmit = event => {
    event.preventDefault();
    if (save.disabled) return;
    save.disabled = true;
    $("#bookmarkError").hidden = true;
    if (all) return send("saveAllBookmarks", {folder: $("#newFolder").value, urls});
    const fields = {title: $("#bookmarkTitle").value, url: $("#bookmarkUrl").value};
    if (original) Object.assign(fields, {index, original});
    const dest = picker.value;
    if (dest === "bar") fields.folder = "";
    else if (dest === "new") {
      fields.folder = $("#newFolder").value;
      if (!fields.folder.trim()) return bookmarkResult({ok:false, error:tr("Enter a folder name of up to 80 characters")});
    } else if (dest !== "keep") fields.folder = folders[Number(dest)];
    send("saveBookmark", fields);
  };
  const first = $(all ? "#newFolder" : "#bookmarkTitle");
  first.focus();
  first.select();
}
function bookmarkResult(m) {
  if (!m.ok) {
    if (panel !== "bookmarkEditor") return notify(m.error);
    $("#bookmarkError").textContent = m.error;
    $("#bookmarkError").hidden = false;
    $("#saveBookmark").disabled = false;
    return;
  }
  if (panel === "bookmarkEditor") hide();
  notify(m.backup === false ? tr("Bookmarks saved. Could not update the backup.") :
    tr("Bookmarks saved: {count}", { count: m.count || 1 }));
}
function recovery() {
  const n = state.recovery;
  if (!n) return;
  const form = new Intl.PluralRules(locale).select(n);
  show(
    "recovery",
    heading(tr(form === "one" ? "Restore {count} tab?" : "Restore {count} tabs?", { count: n }, form)) +
      `<p>${esc(tr("Luma closed unexpectedly. Background tabs will load when you select them."))}</p>` +
      `<div class="actions"><button data-action="discardTabs">${esc(tr("Discard"))}</button>` +
      `<button class="primary" data-action="restoreTabs">${esc(tr("Restore"))}</button></div>`,
    { width: 354, top: db.show_bar ? 125 : 91 },
  );
  $("#panel [data-action=restoreTabs]").focus();
}
function prefs() {
  const themes = [
    ["system", tr("System default"), "linear-gradient(90deg,#eee 50%,#222 50%)"],
    ["light", tr("Light"), "#fff"],
    ["dark", tr("Dark"), "#28282c"],
    ["blue", tr("Blue"), "#4879b6"],
    ["green", tr("Green"), "#389682"],
    ["violet", tr("Violet"), "#9978c7"],
  ];
  show(
    "settings",
    heading(tr("Customize Luma")) +
      `<label for="language">${esc(tr("Language"))}</label><select id="language" aria-describedby="languageNote">` +
      `<option value="en">English</option><option value="es">Español</option><option value="ru">${esc(tr("Russian"))}</option></select>` +
      `<p class="note" id="languageNote">${esc(tr("Restart Luma to change the language of web content and WebView2 menus."))}</p>` +
      `<label>${esc(tr("Theme"))}</label><div class="themes">` +
      themes
        .map(
          ([k, n, c]) =>
            `<button title="${n}" aria-label="${n}" data-themeid="${k}" style="background:${c}" class="${k === db.theme ? "on" : ""}"></button>`,
        )
        .join("") +
      `</div><label for="engine">${esc(tr("Search engine"))}</label><select id="engine">` +
      ["Google", "Yandex", "DuckDuckGo"]
        .map((e) => `<option value="${e}" ${db.engine === e ? "selected" : ""}>${esc(tr(e))}</option>`)
        .join("") +
      `</select><label for="startup">${esc(tr("On startup"))}</label><select id="startup">` +
      `<option value="new">${esc(tr("New tab"))}</option>` +
      `<option value="recover">${esc(tr("Offer to restore tabs after a crash"))}</option>` +
      `<option value="continue">${esc(tr("Continue where you left off"))}</option></select>` +
      `<p id="startupNote" class="note">${esc(tr("Luma saves up to 64 eligible HTTPS addresses locally. After a crash, it asks before reopening them."))}</p><hr>` +
      optionSwitch("toggleBar", tr("Bookmarks bar"), db.show_bar) +
      optionSwitch("togglePins", tr("New tab shortcuts"), db.show_pins !== false) +
      optionSwitch("toggleSave", tr("Offer to save passwords"), db.save_passwords) +
      `<p class="note">${esc(tr("WebView2 saves passwords in your Luma profile with your permission. Turning this off keeps existing passwords."))}</p><hr>` +
      item("key", tr("Passwords and import"), "vault") +
      item("history", tr("Browsing history"), "history") +
      item("star", tr("Bookmarks"), "stars") +
      item("info", tr("About Luma"), "about"),
    { width: 341 },
  );
  if (!isWindows) {
    const form = $("#panel [data-switch=toggleSave]")?.closest("label");
    form?.nextElementSibling?.remove();
    form?.remove();
    $("#languageNote").textContent = tr("Some changes take effect when you restart Luma.");
  }
  $("#language").value = locale;
  $("#language").onchange = (e) => send("language", { value: e.target.value });
  $("#engine").onchange = (e) => send("engine", { value: e.target.value });
  const startup = $("#startup");
  startup.value = db.startup || "new";
  startup.setAttribute("aria-describedby", "startupNote");
  startup.onchange = () => send("startup", { value: startup.value });
}
function pinEditor(index) {
  const link = db.pins[index];
  show(
    "pin",
    heading(link ? tr("Edit shortcut") : tr("Add shortcut")) +
      `<label for="pname">${esc(tr("Name"))}</label><input id="pname" class="input" maxlength="50" value="${esc(link?.title)}"><label for="purl">${esc(tr("URL"))}</label><input id="purl" class="input" placeholder="example.com" value="${esc(link?.url)}"><div class="actions">${link ? `<button id="del">${esc(tr("Delete"))}</button>` : ""}<button data-action="hide">${esc(tr("Cancel"))}</button><button class="primary" id="save">${esc(tr("Done"))}</button></div>`,
    { top: innerHeight / 2 - 127, left: innerWidth / 2 - 185, width: 370 },
  );
  if (link)
    $("#del").onclick = () => {
      send("unpin", { url: link.url });
      hide();
    };
  $("#save").onclick = () => {
    const url = $("#purl").value.trim();
    if (!url) return $("#purl").focus();
    send("pin", { url, title: $("#pname").value.trim() || url, old: link?.url });
    hide();
  };
  $("#pname").focus();
}
function go(url, other = false) {
  if (!url.trim()) return;
  hide();
  editing = false;
  document.activeElement?.blur();
  send(other ? "open" : "go", { url });
}
let frameValid = false;
function passwords(m) {
  const info = m.total
    ? `<div class="vaultlead">${icon("key")}<span>${esc(tr("Luma passwords"))}</span><strong>${m.total}</strong></div>`
    : "";
  const matching = m.accounts
    .map(
      (a) => `<div class="acc"><span class="ellipsis">${esc(a.label)}</span>
  ${a.hasLogin ? `<button data-entry="${a.index}" data-what="copyLogin">${esc(tr("Username"))}</button>` : ""}
  <button data-entry="${a.index}" data-what="copySecret">${esc(tr("Password"))}</button></div>`,
    )
    .join("");
  const atSite = m.site
    ? `<p class="sitename">${esc(m.site)}</p>` +
      (matching
        ? matching +
          `<p class="note">${esc(tr("Select a field to copy it for 30 seconds. Paste with Ctrl+V."))}</p>`
        : `<p>${esc(tr("No imported entries for this site."))}</p>`)
    : `<p>${esc(tr("Open the HTTPS site, then select the key icon to choose a username and password."))}</p>`;
  const all = m.total
    ? `<hr><input class="input" id="vaultFilter" placeholder="${esc(tr("Find a site"))}" aria-label="${esc(tr("Search sites"))}"><div id="siteRows"></div>`
    : "";
  show(
    "vault",
    heading(tr("Passwords and import")) +
      info +
      '<div id="importResult" role="status" hidden></div>' +
      (m.total
        ? atSite
        : `<p>${esc(tr("Import a CSV exported from Chrome. Windows protects the imported entries for your user account."))}</p>`) +
      `<div class="actions"><button class="primary" data-action="importGuide">${esc(tr("Import from Chrome"))}</button></div>` +
      "<hr>" +
      item("external", tr("Open in Chrome"), "openChrome") +
      `<p class="note">${esc(tr("Existing sign-ins stay in Chrome. Imported passwords are separate from WebView2 autofill."))}</p>` +
      all +
      (m.total ? "<hr>" + item("bin", tr("Delete imported passwords"), "deleteImported") : ""),
    { width: 392 },
  );
  const field = $("#vaultFilter");
  if (field) {
    function sites() {
      const q = field.value.trim().toLowerCase();
      const hits = Object.entries(m.sites).filter(([s]) => s.toLowerCase().includes(q));
      $("#siteRows").innerHTML =
        hits
          .slice(0, 60)
          .map(
            ([s, n]) =>
              `<button class="row" title="${esc(s)}" data-go="${esc(s)}">${icon("globe")}<span class="ellipsis">${esc(s.slice(8))}</span><kbd>${n}</kbd></button>`,
          )
          .join("") || (q ? `<p>${esc(tr("No matches"))}</p>` : "");
      if (hits.length > 60)
        $("#siteRows").insertAdjacentHTML(
          "beforeend",
          `<p class="note">${esc(tr("Showing the first 60 sites. Type part of an address to narrow the results."))}</p>`,
        );
      bounds();
    }
    field.oninput = sites;
    sites();
  }
  $$("[data-entry]").forEach(
    (b) =>
      (b.onclick = () => {
        hide();
        send(b.dataset.what, { id: state.active, index: +b.dataset.entry });
      }),
  );
}
function importGuide(message = "") {
  show(
    "importGuide",
    heading(tr("Import from Chrome")) +
      (message ? `<p class="vaultError" role="alert">${esc(message)}</p>` : "") +
      `<div class="guide"><b>${esc(tr("1. Export a CSV"))}</b><p>${esc(tr("Choose Export passwords in Google Password Manager and confirm in Windows."))}</p>` +
      `<button data-action="chromePasswords" class="link">${esc(tr("Open Chrome settings"))}</button>` +
      `<b>${esc(tr("2. Choose the file in Luma"))}</b><p>${esc(tr("Review the entry count and confirm the import. Existing usernames for the same site are kept."))}</p>` +
      `<b>${esc(tr("3. Check your entries and delete the CSV"))}</b><p>${esc(tr("The file contains plain-text passwords. Keep it local and never send it in chat."))}</p></div>` +
      `<div class="actions"><button data-action="vault">${esc(tr("Back"))}</button><button data-action="importCSV" class="primary">${esc(tr("Choose CSV…"))}</button></div>`,
    { width: 374 },
  );
}

let findTab = 0;
let findTimer;
function closeFind() {
  const id = findTab;
  hide();
  if (id === state.active) send("focusPage", { id });
}
function findInPage() {
  if (state.home) return;
  if (panel === "find") {
    $("#findTerm").focus();
    $("#findTerm").select();
    return;
  }
  hide();
  findTab = state.active;
  const label = esc(tr("Find in page"));
  const control = (id, text, glyph) =>
    `<button class="icon" id="${id}" title="${esc(text)}" aria-label="${esc(text)}">${icon(glyph)}</button>`;
  show("find",
    `<div id="findBar" role="search" aria-label="${label}">${icon("search")}` +
    `<input id="findTerm" placeholder="${label}" aria-label="${label}" autocomplete="off" spellcheck="false" maxlength="512">` +
    '<span id="findStatus" role="status" aria-live="polite"></span>' +
    control("findPrev", tr("Previous match (Shift+Enter)"), "up") +
    control("findNext", tr("Next match (Enter)"), "down") +
    control("findClose", tr("Close"), "cross") + "</div>",
    { width: 428, top: db.show_bar ? 118 : 86, right: 16 });
  const field = $("#findTerm");
  const status = $("#findStatus");
  function search(previous) {
    clearTimeout(findTimer);
    if (panel !== "find" || findTab !== state.active || !field.value) return;
    send(previous ? "findPrevious" : "findNext", { id: findTab, query: field.value });
  }
  field.oninput = (event) => {
    clearTimeout(findTimer);
    status.textContent = "";
    status.removeAttribute("data-result");
    $("#findPrev").disabled = $("#findNext").disabled = !field.value;
    if (!field.value) send("endFind", { id: findTab });
    else if (!event.isComposing) findTimer = setTimeout(() => search(false), 110);
  };
  field.onkeydown = (e) => {
    if (e.isComposing) return;
    if (e.key === "Enter" || e.key === "F3") {
      e.preventDefault();
      search(e.shiftKey);
    }
  };
  $("#findPrev").disabled = $("#findNext").disabled = true;
  for (const button of [$("#findPrev"), $("#findNext")]) {
    button.onclick = () => {
      search(button.id === "findPrev");
      field.focus();
    };
  }
  $("#findClose").onclick = closeFind;
  field.focus();
}
function showFindResult(m) {
  if (panel !== "find" || findTab !== m.id || state.active !== m.id ||
      $("#findTerm").value !== m.query) return;
  const el = $("#findStatus");
  el.dataset.result = m.failed ? "failed" : m.found ? "found" : "empty";
  el.textContent = m.failed ? tr("Unavailable") : !m.found ? tr("No matches")
    : m.count ? String(m.count) : tr("Found");
}
function tabTargets(cmd, id) {
  const index = state.tabs.findIndex((tab) => tab.id === id);
  if (index < 0) return [];
  return state.tabs.filter((tab, i) => i !== index && !tab.pinned && (cmd !== "closeRight" || i > index))
    .map((tab) => tab.id);
}
function canUnload(tab) {
  if (!tab || tab.id === state.active || tab.pinned || tab.busy || tab.sleeping ||
      !/^https?:\/\/[^/\\\s]/i.test(tab.url) || tab.url.length > 8192) return false;
  try {
    const url = new URL(tab.url);
    return !url.username && !url.password && !/[\s\\]/.test(tab.url) &&
      new TextEncoder().encode(tab.url).length <= 8192;
  } catch {
    return false;
  }
}
function confirmUnload(id) {
  const tab = state.tabs.find(t => t.id === id);
  if (!canUnload(tab)) return;
  const url = tab.url;
  show("confirmUnload",
    `<div role="alertdialog" aria-labelledby="unloadTitle" aria-describedby="unloadPage unloadWarning">
      <h3 id="unloadTitle">${esc(tr("Unload this tab?"))}</h3>
      <p id="unloadPage" dir="auto">${esc(tab.title || url)}</p>
      <p id="unloadWarning">${esc(tr("The page will reload when you select it. Unsaved changes, playback and this tab’s back and forward history will be lost."))}</p>
      <div class="actions"><button data-action="hide">${esc(tr("Cancel"))}</button>
      <button id="confirmUnload" data-unload="${id}" class="primary">${esc(tr("Unload tab"))}</button></div>
    </div>`, { width: 388, top: 45 });
  $("#panel .actions [data-action=hide]").focus();
  $("#confirmUnload").onclick = () => {
    const current = state.tabs.find(t => t.id === id);
    hide();
    if (canUnload(current) && current.url === url) send("unloadTab", { id, url });
  };
}
function backgroundTargets(id) {
  const targets = [], encoder = new TextEncoder();
  // Include the envelope, commas and JSON escaping, stopping at the bridge limit.
  let bytes = encoder.encode(JSON.stringify({ cmd: "unloadBackground", id, targets })).length;
  for (const tab of state.tabs) {
    if (!canUnload(tab)) continue;
    const target = { id: tab.id, url: tab.url };
    bytes += (targets.length ? 1 : 0) + encoder.encode(JSON.stringify(target)).length;
    if (bytes >= 32768) return null;
    targets.push(target);
  }
  return targets;
}
function confirmUnloadBackground(id) {
  if (state.active !== id) return;
  const url = current().url, targets = backgroundTargets(id);
  if (!targets) {
    tabNodes.get(id)?.focus({ preventScroll: true });
    return notify(tr("Too many tab addresses. Unload tabs one at a time."));
  }
  if (!targets.length) return;
  show("confirmUnload",
    `<div role="alertdialog" aria-labelledby="unloadTitle" aria-describedby="unloadSummary unloadWarning">
      <h3 id="unloadTitle">${esc(tr("Unload background tabs?"))}</h3>
      <p id="unloadSummary">${esc(tr("Tabs to unload"))} <strong id="unloadBackgroundCount">${targets.length}</strong></p>
      <p id="unloadWarning">${esc(tr("Active and pinned tabs stay open. Unloaded tabs reload when selected. Playback stops. Unsaved changes and each unloaded tab’s back and forward history are lost."))}</p>
      <div class="actions"><button data-action="hide">${esc(tr("Cancel"))}</button>
      <button id="confirmUnloadBackground" data-unload="${id}" class="primary">${esc(tr("Unload tabs"))}</button></div>
    </div>`, { width: 408, top: 45 });
  $("#panel .actions [data-action=hide]").focus();
  $("#confirmUnloadBackground").onclick = () => {
    hide();
    const now = state.active === id && current().url === url && backgroundTargets(id);
    if (!now || now.length !== targets.length ||
        now.some((t, i) => t.id !== targets[i].id || t.url !== targets[i].url))
      return notify(tr("Tabs changed. No tabs were unloaded."));
    send("unloadBackground", { id, targets });
  };
}
function confirmTabClose(cmd, id) {
  const targets = tabTargets(cmd, id);
  if (!targets.length) return;
  const label = tr(cmd === "closeRight" ? "Close tabs to the right" : "Close other tabs");
  show("confirmTabs", heading(label) +
    `<p>${esc(tr("Tabs to close: {count}. Pinned tabs stay open. Unsaved changes may be lost.", {count: targets.length}))}</p>` +
    `<div class="actions"><button data-action="hide">${esc(tr("Cancel"))}</button><button id="confirmTabs" class="primary">${esc(tr("Close tabs"))}</button></div>`,
    { width: 368, top: 45 });
  $("#panel .actions [data-action=hide]").focus();
  $("#confirmTabs").onclick = () => {
    hide();
    send(cmd, { id, targets });
  };
}
// Downloads are session-only. Keep active transfers and the last 100 outcomes.
// The host owns paths and file operations. The shell only sees a display name.
const transfers = new Map(), outcomes = [];
const downloadStates = {active: "Downloading", done: "Completed", error: "Failed", cancelled: "Cancelled"};
const forgottenIds = new Set();
function discardTransfer(id) {
  if (transfers.get(id)?.state === "done") send("forgetDownload", { id });
  transfers.delete(id);
  forgottenIds.add(id);
  if (forgottenIds.size > 200) forgottenIds.delete(forgottenIds.values().next().value);
  $('#downloadsPanel [data-download-id="' + id + '"]')?.remove();
}
function sizeLabel(bytes) {
  const i = Math.min(4, Math.floor(Math.log2(Math.max(bytes, 1)) / 10));
  return (bytes / (1024 ** i)).toLocaleString(locale, {maximumFractionDigits: 1}) +
    " " + ["B", "KiB", "MiB", "GiB", "TiB"][i];
}
function drawTransfer(m) {
  let row = $('#downloadsPanel [data-download-id="' + m.id + '"]');
  const active = m.state === "active";
  if (!row) {
    row = document.createElement("li");
    row.dataset.downloadId = m.id;
    $("#downloadsPanel ol").prepend(row);
  }
  if (row.dataset.state !== m.state) {
    const hadFocus = row.contains(document.activeElement);
    row.dataset.state = m.state;
    row.innerHTML = '<div><bdi dir="auto"></bdi><small></small></div>';
    if (active) row.firstChild.append(document.createElement("progress"));
    if (active || m.state === "done") {
      const button = document.createElement("button");
      button.dataset.action = active ? "cancelDownload" : "revealDownload";
      button.dataset.onid = m.id;
      button.textContent = active ? tr("Cancel") : tr("Show in folder");
      row.append(button);
    }
    if (hadFocus) $("#downloadsPanel h3 button").focus({preventScroll:true});
  }
  const display = m.name.replace(/[\u0000-\u001f\u007f\u202a-\u202e\u2066-\u2069]/g, "�");
  row.querySelector("bdi").textContent = display;
  const known = active && m.total > 0;
  row.querySelector("small").textContent = tr(downloadStates[m.state]) + " · " +
    sizeLabel(m.received) + (known ? " / " + sizeLabel(m.total) : "");
  const button = row.querySelector("button");
  if (button) button.setAttribute("aria-label", button.textContent + " · " + display);
  if (active) {
    const progress = row.querySelector("progress");
    progress.setAttribute("aria-label", display);
    if (known) {
      progress.max = Math.max(m.received, m.total);
      progress.value = m.received;
    } else progress.removeAttribute("value");
  }
}
function downloadStatus() {
  $("#downloadsPanel p").hidden = transfers.size !== 0;
  $("#downloadsPanel [data-action=clearDownloads]").disabled = !outcomes.length;
}
function reportTransfer(m) {
  const previous = transfers.get(m.id);
  if (isWindows || !Number.isSafeInteger(m.id) || m.id <= 0 || forgottenIds.has(m.id) ||
      !Object.prototype.hasOwnProperty.call(downloadStates, m.state) ||
      typeof m.name !== "string" || !m.name || ![m.received, m.total].every(
        n => Number.isFinite(n) && n >= 0) || (previous && previous.state !== "active")) return;
  if (previous && m.state === "active" && previous.received > m.received) return;
  transfers.set(m.id, m);
  if (m.state !== "active") {
    outcomes.push(m.id);
    if (outcomes.length > 100) discardTransfer(outcomes.shift());
  }
  const toolbar = $('nav [data-action="downloads"]');
  if (toolbar) toolbar.classList.toggle("transferring", outcomes.length < transfers.size);
  if (panel === "downloads") {
    drawTransfer(m);
    downloadStatus();
  } else if (m.state === "error") notify(tr("Download failed"));
}
function downloads() {
  show("downloads", '<section id="downloadsPanel">' + heading(tr("Downloads")) +
    '<p>' + esc(tr("No downloads this session")) + '</p><ol></ol>' +
    '<div class="actions"><button data-action="clearDownloads">' +
    esc(tr("Clear list")) + '</button></div></section>', {width: 412});
  transfers.forEach(drawTransfer);
  downloadStatus();
  $("#downloadsPanel h3 button").focus({preventScroll:true});
  bounds();
}
function action(cmd, id) {
  if (panel === "downloads") {
    if (cmd === "clearDownloads") {
      outcomes.splice(0).forEach(discardTransfer);
      downloadStatus();
      $("#downloadsPanel h3 button").focus();
      return;
    }
    if (cmd === "cancelDownload" || cmd === "revealDownload") {
      if (transfers.get(id)?.state === (cmd === "cancelDownload" ? "active" : "done"))
        send(cmd, { id });
      return;
    }
  }
  if (cmd === "find") return findInPage();
  if (cmd === "copySupport" && panel === "support") {
    const input = $("#supportAddress");
    input.focus();
    input.select();
    const copied = document.execCommand("copy");
    if (copied) hide();
    notify(copied ? tr("Address copied") : tr("Select and copy the address."));
    return;
  }
  if (["in", "out", "reset"].includes(cmd)) {
    const steps = [25, 33, 50, 67, 75, 80, 90, 100, 110, 125, 150, 175, 200, 250, 300, 400, 500];
    const z =
      cmd === "in"
        ? steps.find((s) => s > state.zoom) || 500
        : cmd === "out"
          ? steps.reverse().find((s) => s < state.zoom) || 25
          : 100;
    send("zoom", { value: z / 100 });
    return;
  }
  if (panel && panel === cmd) {
    hide();
    return;
  }
  hide();
  switch (cmd) {
    case "hide":
      break;
    case "downloads":
      if (isWindows) send(cmd);
      else downloads();
      break;
    case "menu":
      menu();
      break;
    case "tabs":
    case "history":
    case "stars":
      list(cmd);
      break;
    case "address":
      addr.focus();
      addr.select();
      break;
    case "bookmarkAll":
    case "addBookmark":
    case "editBookmark":
      bookmarkForm(cmd === "bookmarkAll", id);
      break;
    case "chooseFolder":
      chooseFolder();
      break;
    case "pin":
      pinEditor(-1);
      break;
    case "importGuide":
      importGuide();
      break;
    case "chromePasswords":
      importGuide();
      send(cmd);
      break;
    case "recovery":
      recovery();
      break;
    case "settings":
      prefs();
      break;
    case "clear":
      show(
        "clear",
        heading(tr("Clear history?")) +
          `<p>${esc(tr("Luma will clear browsing history and the tab recovery list. Open tabs, bookmarks and site data will stay."))}</p><div class="actions"><button data-action="hide">${esc(tr("Cancel"))}</button><button class="primary" data-action="clearHistory">${esc(tr("Clear"))}</button></div>`,
      );
      break;
    case "about":
      show(
        "about",
        heading("Luma") +
          `<p>${esc(tr("Version"))} LUMA_BUILD_VERSION · ${isWindows ? "Windows x64" : isMac ? "macOS" : "Linux"}</p><p>${esc(tr(isWindows ? "Rust manages the tabs. Microsoft Edge WebView2 renders pages." : "Rust manages the tabs. WebKit renders pages."))}</p><p>${esc(tr("Preview build with a separate local profile. Chrome sync and the extension store are unavailable."))}</p>` +
          (isWindows ? `<div class="guide"><button data-action="licenses" class="link">${esc(tr("Open-source licenses"))}</button></div>` : "") +
          `<div class="guide"><button data-action="support" class="link">${esc(tr("Support Luma"))}</button></div>`,
      );
      break;
    case "licenses":
      if (!isWindows) break;
      show("licenses", heading(tr("Open-source licenses")) + '<pre id="notices" tabindex="0"></pre>', { width: 680 });
      send("licenses");
      break;
    case "support":
      show(
        "support",
        heading(tr("Support Luma")) +
          `<label for="supportAddress">${esc(tr("TRON address"))}</label>` +
          `<input class="input" readonly id="supportAddress" value="${supportAddress}" spellcheck="false">` +
          item("duplicate", tr("Copy address"), "copySupport") +
          item("external", tr("Open in TRONSCAN"), "openSupport"),
        { width: 395 },
      );
      $("#supportAddress").onclick = (e) => e.target.select();
      break;
    case "openSupport":
      go(supportUrl, true);
      break;
    case "profile":
      show(
        "profile",
        `<div class="profile"><span class="avatar">L</span><div>${esc(tr("Local profile"))}<small>${esc(tr("Luma · On this computer"))}</small></div></div><hr>` +
          item("star", tr("Bookmarks"), "stars", String(db.stars.length)) +
          item("history", tr("History"), "history", String(db.history.length)) +
          item("settings", tr("Settings"), "settings"),
      );
      break;
    case "apps":
      show(
        "apps",
        Object.entries({
          [tr("Search")]: "https://google.com",
          Gmail: "https://mail.google.com",
          YouTube: "https://www.youtube.com/",
          [tr("Maps")]: "https://www.google.com/maps",
          [tr("Drive")]: "https://drive.google.com/",
          [tr("Calendar")]: "https://calendar.google.com/",
        })
          .map(([t, url]) => `<button class="row" data-go="${url}">${esc(t)}</button>`)
          .join(""),
        { width: 205, top: 141, right: 15 },
      );
      break;
    case "unloadTab":
      confirmUnload(id);
      break;
    case "unloadBackground":
      confirmUnloadBackground(id);
      break;
    case "closeOthers":
    case "closeRight":
      confirmTabClose(cmd, id);
      break;
    case "moveLeft":
    case "moveRight":
      tablist.querySelector(`[data-tab="${id}"]`)?.focus({ preventScroll: true });
      send(cmd, { id });
      break;
    case "reload":
      if (state.home) {
        addr.value = "";
        query.value = "";
        $("#qclear").hidden = true;
        addr.focus();
        break;
      }
    default:
      send(cmd, { id });
  }
}
function suggestions(input) {
  marked = -1;
  const q = input.value.trim().toLowerCase();
  if (!q) {
    hide();
    return;
  }
  const seen = new Set();
  const rows = [];
  for (const source of [db.stars, db.history]) {
    for (const l of source) {
      if (seen.has(l.url) || !(l.title + " " + l.url).toLowerCase().includes(q)) continue;
      seen.add(l.url);
      rows.push(l);
      if (rows.length === 6) break;
    }
    if (rows.length === 6) break;
  }
  const r = (input === addr ? $("#omni") : $("#search")).getBoundingClientRect();
  show(
    "suggest",
    `<button class="row" data-go="${esc(input.value)}">${icon("search")}<span class="ellipsis">${esc(input.value)} — ${db.engine}</span></button>` +
      rows
        .map(
          (l) =>
            `<button class="row" data-go="${esc(l.url)}">${icon("history")}<span class="ellipsis">${esc(l.title)}<small>${esc(l.url)}</small></span></button>`,
        )
        .join(""),
    { left: r.left, width: r.width, top: r.bottom + 3 },
  );
}
for (const field of [addr, query]) {
  field.onfocus = () => {
    if (field === addr) editing = true;
  };
  field.oninput = () => {
    $("#qclear").hidden = !query.value;
    suggestions(field);
  };
  field.onkeydown = (e) => {
    const rows = $$("#panel [data-go]");
    if (["ArrowDown", "ArrowUp"].includes(e.key) && panel === "suggest") {
      e.preventDefault();
      marked = (marked + (e.key === "ArrowDown" ? 1 : -1) + rows.length) % rows.length;
      rows.forEach((x, i) => x.classList.toggle("chosen", i === marked));
      rows[marked]?.scrollIntoView({ block: "nearest" });
      return;
    }
    if (e.key === "Enter" && !e.isComposing) {
      e.preventDefault();
      go(marked >= 0 ? rows[marked]?.dataset.go || field.value : field.value, e.altKey);
    }
  };
}
addr.onmousedown = () => {
  if (document.activeElement !== addr) addr.dataset.select = "1";
};
addr.onmouseup = () => {
  if (addr.dataset.select && addr.selectionStart === addr.selectionEnd) addr.select();
  delete addr.dataset.select;
};
addr.onblur = () => {
  editing = false;
};
$("#qgo").onclick = () => go(query.value);
$("#qclear").onclick = () => {
  query.value = "";
  $("#qclear").hidden = true;
  hide();
  query.focus();
};
$("#site").onclick = () => {
  if (state.home) {
    addr.focus();
    addr.select();
    return;
  }
  const u = current().url;
  show(
    "site",
    heading(tr("Page address")) +
      `<p>${esc(u.split("/").slice(0, 3).join("/"))}</p>` +
      item("duplicate", tr("Copy address"), "copy"),
    { left: $("#omni").offsetLeft },
  );
  pop.querySelector("[data-action=copy]").onclick = () => {
    addr.focus();
    addr.select();
    document.execCommand("copy");
    hide();
  };
};
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape" && !e.isComposing) {
    if (panel === "find") closeFind();
    else if (panel) hide();
    else if (e.target === addr) {
      addr.value = current().url;
      addr.select();
    } else if (current().busy) send("stop");
  }
  if (e.key === "Enter" && panel === "pin" && e.target.tagName === "INPUT") $("#save").click();
  if (e.key === "Enter" && e.target.getAttribute("role") === "button") e.target.click();
});
document.addEventListener("mousedown", (e) => {
  const item = e.target.closest("[data-tab]");
  if (e.button === 1 && item) {
    e.preventDefault();
    send("close", { id: +item.dataset.tab });
    return;
  }
  if (e.button !== 0 || (item && isMac && e.ctrlKey)) return;
  if (panel && !e.target.closest("#panel,[data-action],#omni,#search")) hide();
  if (e.target.closest("#drag") || e.target.id === "strip") {
    if (e.detail === 2) send("maximize");
    else send(e.clientY < 5 && !state.max ? "topResize" : "drag");
  } else if (item && !e.target.closest("[data-close]") && +item.dataset.tab !== state.active) {
    send("select", { id: +item.dataset.tab });
  }
});
document.addEventListener("click", (e) => {
  const target = e.target.closest(
    "[data-action],[data-remove],[data-edit],[data-go],[data-select],[data-themeid],[data-close]",
  );
  if (!target || target.disabled) return;
  const data = target.dataset;
  if (data.remove) {
    e.stopPropagation();
    send(data.remove, { url: data.target, index: Number(data.index) });
    return;
  }
  if (data.close) {
    send("close", { id: +data.close });
    return;
  }
  if (data.select) {
    hide();
    send("select", { id: +data.select });
    return;
  }
  if (data.go) {
    go(data.go, e.ctrlKey);
    return;
  }
  if (data.edit != null) {
    pinEditor(+data.edit);
    return;
  }
  if (data.themeid) {
    send("theme", { value: data.themeid });
    db.theme = data.themeid;
    theme();
    prefs();
    return;
  }
  if (data.action === "reload" && e.shiftKey && !state.home) {
    action("reloadBypass");
    return;
  }
  if (data.action) action(data.action, data.onid ? +data.onid : undefined);
});
document.addEventListener("auxclick", (e) => {
  const el = e.target.closest("[data-go]");
  if (el && e.button === 1) go(el.dataset.go, true);
});
tablist.ondragstart = (e) => {
  const t = e.target.closest("[data-tab]");
  if (!t) return;
  dragging = +t.dataset.tab;
  e.dataTransfer.setData("text/plain", String(dragging));
  e.dataTransfer.effectAllowed = "move";
};
tablist.ondragover = (e) => {
  if (!dragging) return;
  e.preventDefault();
  const t = e.target.closest("[data-tab]");
  $$(".tab").forEach((x) => x.classList.toggle("dragover", x === t));
};
tablist.ondrop = (e) => {
  e.preventDefault();
  const t = e.target.closest("[data-tab]");
  if (t && dragging) send("move", { id: dragging, to: +t.dataset.tab });
};
tablist.ondragend = () => {
  dragging = 0;
  for (const node of tabNodes.values()) node.classList.remove("dragover");
  refresh();
};
function tabContext(el, left, top) {
  const index = state.tabs.findIndex(t => t.id === +el.dataset.tab), t = state.tabs[index];
  if (!t) return;
  // A prior warning must not cover commands when the user tries again.
  clearTimeout(toastTimer);
  toast.hidden = true;
  const active = t.id === state.active;
  const canMove = step => {
    const neighbor = state.tabs[index + step];
    return neighbor && !!neighbor.pinned === !!t.pinned;
  };
  const entry = (pic, label, cmd, hot = "", disabled = false) =>
    item(pic, label, cmd, hot, 'role="menuitem" tabindex="-1"' +
      (cmd === "new" ? "" : ` data-onid="${t.id}"`) + (disabled ? " disabled" : ""));
  const hints = active && !isMac;
  show(
    "context",
    `<div id="tabContext" role="menu" aria-label="${esc(t.title || tr("New tab"))}">` +
      entry("plus", tr("New tab"), "new", "Ctrl+T") +
      entry("tabs", tr("New tab to the right"), "newRight") +
      entry("duplicate", tr("Duplicate"), "duplicate") +
      entry("pin", t.pinned ? tr("Unpin tab") : tr("Pin tab"), "togglePinned") +
      (t.url && !isMac
        ? entry(t.mute ? "speaker" : "mute", t.mute ? tr("Unmute tab") : tr("Mute tab"), "mute")
        : "") +
      (active && state.tabs.some(canUnload)
        ? entry("sleep", tr("Unload background tabs"), "unloadBackground")
        : canUnload(t) ? entry("sleep", tr("Unload tab"), "unloadTab") : "") +
      (canMove(-1) ? entry("back", tr("Move tab left"), "moveLeft", hints ? "Ctrl+Shift+PageUp" : "") : "") +
      (canMove(1) ? entry("forward", tr("Move tab right"), "moveRight", hints ? "Ctrl+Shift+PageDown" : "") : "") +
      "<hr>" +
      entry("cross", tr("Close tab"), "close", active ? "Ctrl+W" : "") +
      entry("tabs", tr("Close other tabs"), "closeOthers", "", !tabTargets("closeOthers", t.id).length) +
      entry("forward", tr("Close tabs to the right"), "closeRight", "", !tabTargets("closeRight", t.id).length) +
      "</div>",
    { left, top, width: hints && (canMove(-1) || canMove(1)) ? 408 : 308 },
  );
  const menu = $("#tabContext"), options = [...menu.querySelectorAll("button:enabled")];
  options[0].focus({ preventScroll: true });
  menu.onkeydown = (e) => {
    if (e.key === "Escape" || e.key === "Tab") {
      e.preventDefault();
      e.stopPropagation();
      hide();
      tablist.querySelector(`[data-tab="${t.id}"]`)?.focus();
      return;
    }
    const i = options.indexOf(document.activeElement);
    const next = { ArrowDown: i + 1, ArrowUp: i - 1, Home: 0, End: options.length - 1 }[e.key];
    if (next == null) return;
    e.preventDefault();
    options[next]?.focus();
  };
}
tablist.oncontextmenu = (e) => {
  e.preventDefault();
  const el = e.target.closest("[data-tab]");
  if (el) tabContext(el, e.clientX, e.clientY);
};
tablist.onkeydown = (e) => {
  const el = e.target.closest("[data-tab]");
  if (!el) return;
  if (e.key === "ContextMenu" || (e.key === "F10" && e.shiftKey)) {
    e.preventDefault();
    const r = el.getBoundingClientRect();
    tabContext(el, r.left, r.bottom);
  } else if (el === e.target && !e.altKey && !e.ctrlKey && !e.metaKey && !e.shiftKey) {
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      send("select", { id: +el.dataset.tab });
    } else {
      const i = el.ordinal;
      const next = { ArrowLeft: i - 1, ArrowRight: i + 1, Home: 0, End: strip.count - 1 }[e.key];
      const tab = strip.tabs[next];
      if (!tab) return;
      e.preventDefault();
      if (strip.windowed) renderStrip(next);
      tabNodes.get(tab.id)?.focus({ preventScroll: strip.windowed });
    }
  }
};
let captured = false,
  regionOK = false;
let saveState = null,
  sessionStatus = null;
function receive(m) {
  if (m.kind === "bookmarkResult") bookmarkResult(m);
  if (m.kind === "downloadEvent") reportTransfer(m);
  if (m.kind === "findResult") showFindResult(m);
  if (m.kind === "locale") setLocale(m);
  if (m.kind === "sessionStatus") sessionStatus = m;
  if (m.kind === "testFrame") frameValid = m.ok;
  if (m.kind === "licenses" && panel === "licenses") {
    $("#notices").textContent = m.text;
    $("#notices").focus();
    bounds();
  }
  if (m.kind === "vault") passwords(m);
  if (m.kind === "vaultError") importGuide(m.message);
  if (m.kind === "imported" && $("#importResult")) {
    const el = $("#importResult"),
      r = m.report;
    el.hidden = false;
    el.textContent = tr("Added {added}, skipped {skipped}, already saved {duplicate}. Check your entries and delete the CSV.", r);
    bounds();
  }
  if (m.kind === "saveStatus") saveState = m.value;
  if (m.kind === "captured") captured = m.ok;
  if (m.kind === "state") {
    if (panel === "find" && (m.active !== findTab || m.home ||
        m.tabs.some(t => t.id === findTab && t.busy && !current().busy))) hide();
    state = m;
    hasState = true;
    if (panel === "recovery" && !state.recovery) hide();
    refresh();
  }
  if (m.kind === "historyUpdated") {
    db.history = m.history;
    if (panel === "history") refreshHistory();
    if (panel === "profile") $("#panel [data-action=history] kbd").textContent = String(db.history.length);
  }
  if (m.kind === "library") {
    hasLibrary = true;
    libraryRevision = m.revision;
    db = m.data;
    if ($("#startup")) $("#startup").value = db.startup || "new";
    library();
    for (const [k, v] of Object.entries({
      toggleSave: db.save_passwords,
      togglePins: db.show_pins,
      toggleBar: db.show_bar,
    })) {
      const el = document.querySelector('input[data-switch="' + k + '"]');
      if (el) el.checked = !!v;
    }
    if (hasState) refresh();
  }
  if (m.kind === "dismiss") {
    editing = false;
    addr.value = current().url || "";
    hide();
  }
  if (m.kind === "notice") notify(m.text);
  if (m.kind === "action") action(m.cmd);
  if (m.kind === "region") regionOK = m.ok;
  if (m.kind === "visitCheck") {
    const ok = !state.home && state.active === m.id && state.tabs.length === 1 &&
      current().url === m.url && !current().busy && addr.value === m.url &&
      addr.offsetWidth > 0 && db.history.length === m.step + 1 &&
      db.history[0]?.url === m.url && tablist.querySelector('[aria-selected="true"]')?.dataset.tab === String(m.id);
    send("visitReady", {id: m.id, step: m.step, ok});
  }
  if (m.kind === "benchmarkShell") {
    const report = async () => {
      await document.fonts.ready;
      const selected = tablist.querySelector('[aria-selected="true"]');
      const ok = !state.home && state.active === m.id && addr.value === m.url &&
        selected?.dataset.tab === String(m.id) && selected.offsetWidth > 0 && selected.offsetHeight > 0 &&
        addr.offsetWidth > 0 && addr.offsetHeight > 0;
      send("benchmarkShellReady", { id: m.id, ok });
    };
    if (document.readyState === "complete") report();
    else window.addEventListener("load", report, { once: true });
  }
  if (m.kind === "check") check(m.url, m.online);
  if (m.kind === "desktopTest") checkDesktop(m.url);
}
// Use a temporary in-memory library in both native smoke tests.
function checkLargeLibrary() {
  const previous = db;
  const text = query.value;
  const stars = Array.from({ length: 256 }, (_, i) => ({
    title: "Example " + i, url: "https://example.test/" + i,
  }));
  stars.push({ ...stars[0], folders: ["A & B"] }, { ...stars[1], folders: ["A & B", "Nested"] });
  stars.push({ ...stars[2], group: "other" }, { ...stars[3], group: "synced" });
  try {
    db = { ...previous, stars, show_bar: true };
    renderBar();
    const rendered = $("#barlinks").childElementCount;
    if (rendered > Math.ceil(innerWidth / 34) + 1 || !barLimit || $("#overflow").hidden)
      throw Error("Bookmark bar layout");
    $("#overflow").click();
    if ($("#folderRows").childElementCount !== bookmarkBatch || $("#moreFolder").hidden)
      throw Error("Initial overflow batch");
    for (let i = 0; !$("#moreFolder").hidden && i < stars.length; i += bookmarkBatch) $("#moreFolder").click();
    const rows = $$("#folderRows .row");
    if (rows.length + barLimit !== 257 || rows[0].dataset.go !== stars[barLimit].url)
      throw Error("Bookmark overflow order");
    rows.at(-1).click();
    const nested = $$("#panel [data-go]");
    if (nested.length !== 2 || nested[1].dataset.go !== stars[1].url)
      throw Error("Bookmark folder in overflow");
    list("stars");
    if ($$("#rows .row").length !== 80 || $("#moreBookmarks").hidden)
      throw Error("Initial bookmark window");
    $("#moreBookmarks").click();
    if ($$("#rows .row").length !== 160) throw Error("Show more bookmarks");
    $("#filter").value = "nested";
    $("#filter").dispatchEvent(new Event("input"));
    if ($$("#rows .row").length !== 1 || $("#rows [data-action=editBookmark]").dataset.onid !== "257")
      throw Error("Original index after filtering");
    query.value = "example";
    suggestions(query);
    const matches = $$("#panel [data-go]");
    if (matches.length !== 7 || matches[6].dataset.go !== stars[5].url)
      throw Error("Address suggestions");
  } finally {
    hide();
    query.value = text;
    db = previous;
    renderBar();
  }
}
async function checkHistoryFilters(wait, url) {
  await wait("visit history reaches shell", () => db.history[0]?.url === url + "second" &&
    db.history[1]?.url === url);
  action("history");
  const host = $("#historyHost"), range = $("#historyRange"), filter = $("#filter");
  host.value = new URL(url).hostname;
  host.dispatchEvent(new Event("change"));
  range.value = "7";
  range.dispatchEvent(new Event("change"));
  filter.value = "second";
  filter.dispatchEvent(new Event("input"));
  await wait("combined history filters", () => host.value === "127.0.0.1" && range.value === "7" &&
    $$("#rows [data-go]").length === 1 && $("#rows [data-go]").dataset.go === url + "second" &&
    $("#historyTools [data-action=clear]").textContent.includes("Clear all history"));
  hide();
}
async function checkBookmarkEdits(wait, url) {
  action("stars");
  $("#rows [data-action=editBookmark]").click();
  $("#bookmarkTitle").value = "First page";
  $("#bookmarkFolder").value = "new";
  $("#bookmarkFolder").dispatchEvent(new Event("change"));
  $("#newFolder").value = "Saved & edited";
  $("#saveBookmark").click();
  await wait("edit bookmark", () => !panel && db.stars[0]?.title === "First page" &&
    db.stars[0].folders?.[0] === "Saved & edited" && db.stars[0].url === url);
  send("bookmarkAll");
  await wait("bookmark all dialog", () => !!$("#newFolder"));
  $("#newFolder").value = "Saved & edited";
  $("#saveBookmark").click();
  await wait("duplicate folder stays open", () => $("#bookmarkError")?.textContent === "That folder already exists");
  $("#newFolder").value = "Open pages";
  $("#saveBookmark").click();
  await wait("save tabs in order", () => !panel && db.stars.length === 2 &&
    db.stars[0].url === url && db.stars[0].folders?.[0] === "Open pages" &&
    db.stars[1].title === "First page");
  action("stars");
  $("#panel [data-action=addBookmark]").click();
  $("#bookmarkTitle").value = "On the bar";
  $("#bookmarkUrl").value = url;
  $("#saveBookmark").click();
  await wait("add a direct bookmark alongside folders", () => !panel && db.stars.length === 3 &&
    db.stars[0].url === url && !db.stars[0].folders?.length &&
    db.stars[1].folders?.[0] === "Open pages" && db.stars[2].folders?.[0] === "Saved & edited");

  const original = state.active, before = state.tabs.length, path = pathOf(db.stars[1]);
  const priorIds = state.tabs.map(tab => tab.id);
  function choose(picker) {
    const option = [...picker.options].find(o => o.textContent === path);
    if (!option) throw Error("Missing saved folder");
    picker.value = option.value;
  }
  action("addBookmark");
  $("#bookmarkTitle").value = "Folder test";
  $("#bookmarkUrl").value = url + "second";
  choose($("#bookmarkFolder"));
  $("#saveBookmark").click();
  await wait("add another page to saved folder", () => !panel && db.stars[0]?.url === url + "second" &&
    pathOf(db.stars[0]) === path);
  action("stars");
  $("#chooseFolder").click();
  choose($("#folderChoice"));
  $("#openFolder").click();
  if ($("#folderCount").textContent !== "2" || document.activeElement !== $("#panel .actions [data-action=hide]"))
    throw Error("Confirm opening the saved folder");
  $("#confirmFolder").click();
  await wait("open folder in order with the second page asleep", () => state.tabs.length === before + 2 &&
    state.tabs[before].id === state.active && current().url === url + "second" &&
    current().title === "Luma Second" && !current().busy &&
    state.tabs[before + 1].url === url && state.tabs[before + 1].sleeping);
  // Pinning and unpinning can leave the original page before another tab.
  // Close only the appended pages and preserve every pre-existing tab.
  send("select", { id: original });
  await wait("return to the page that opened the folder", () =>
    state.active === original && current().url === url && state.tabs[before + 1].sleeping);
  action("closeRight", priorIds.at(-1));
  $("#confirmTabs").click();
  await wait("keep original tabs in order after closing folder", () => state.tabs.length === before &&
    state.tabs.every((tab, i) => tab.id === priorIds[i]) &&
    state.active === original && current().url === url);
}
async function checkTabGroups(wait) {
  function choose(id, cmd, unavailable) {
    const tab = tablist.querySelector(`[data-tab="${id}"]`);
    tab.dispatchEvent(new MouseEvent("contextmenu", { bubbles: true, cancelable: true }));
    for (const direction of unavailable) {
      if ($(`#tabContext [data-action="${direction}"]:enabled`)) throw Error("Invalid tab move " + direction);
    }
    const entry = $(`#tabContext [data-action="${cmd}"]:enabled`);
    if (!entry || +entry.dataset.onid !== id) throw Error("Wrong tab target for " + cmd);
    entry.click();
  }
  const keep = state.active;
  send("togglePinned", { id: keep });
  await wait("pin first tab", () => current().pinned);
  send("new");
  await wait("add regular tab", () => state.tabs.length === 2);
  const last = state.active;
  choose(keep, "newRight", ["moveLeft", "moveRight"]);
  await wait("new tab after pinned group", () => state.tabs.length === 3 && state.tabs[0].id === keep &&
    state.tabs[1].id === state.active && !current().pinned && state.tabs[2].id === last);
  const middle = state.active;
  choose(last, "moveLeft", ["moveRight"]);
  await wait("move background tab left", () => state.active === middle &&
    state.tabs[1].id === last && state.tabs[2].id === middle);
  choose(last, "moveRight", ["moveLeft"]);
  await wait("move background tab right", () => state.active === middle &&
    state.tabs[1].id === middle && state.tabs[2].id === last);
  choose(middle, "newRight", ["moveLeft"]);
  await wait("new tab between regular tabs", () => state.tabs.length === 4 && state.tabs[1].id === middle &&
    state.tabs[2].id === state.active && !current().pinned && state.tabs[3].id === last);
  action("closeOthers", middle);
  $("#panel .actions [data-action=hide]").click();
  if (panel || state.tabs.length !== 4) throw Error("Cancel group close");
  action("closeRight", middle);
  $("#confirmTabs").click();
  await wait("close right and keep pinned tab", () =>
    state.tabs.length === 2 && state.active === middle && state.tabs[0].pinned);
  action("closeOthers", keep);
  $("#confirmTabs").click();
  await wait("close other tabs", () => state.tabs.length === 1 && state.active === keep);
  send("togglePinned", { id: keep });
  await wait("return to original tab", () => !current().pinned);
}
async function checkUnloadBackground(wait, url) {
  const original = state.active, before = state.tabs.map(t => t.id), opened = [];
  const tab = id => state.tabs.find(t => t.id === id);
  // Two matching addresses must keep their separate identities. Pin a third copy.
  for (let i = 1; i <= 3; i++) {
    send("open", { url });
    await wait("open background test page " + i, () => state.tabs.length === before.length + i &&
      current().url === url && current().title === "Luma First" && !current().busy);
    opened.push(state.active);
  }
  const [first, second, pinned] = opened;
  send("togglePinned", { id: pinned });
  await wait("pin background test page", () => tab(pinned)?.pinned);
  send("select", { id: original });
  await wait("select original before unloading", () => state.active === original &&
    canUnload(tab(first)) && canUnload(tab(second)));
  const order = state.tabs.map(t => t.id);
  tabNodes.get(original).dispatchEvent(new MouseEvent("contextmenu", { bubbles: true, cancelable: true }));
  $('#tabContext [data-action="unloadBackground"]').click();
  if ($("#unloadBackgroundCount").textContent !== "2" ||
      document.activeElement !== $("#panel .actions [data-action=hide]")) throw Error("Background unload prompt");
  $("#confirmUnloadBackground").click();
  await wait("unload both copies and protect selected and pinned tabs", () =>
    state.tabs.length === order.length && state.tabs.every((t, i) => t.id === order[i]) &&
    state.active === original && !current().sleeping && tab(pinned).pinned && !tab(pinned).sleeping &&
    [first, second].every(id => tab(id).sleeping && tab(id).url === url));
  send("select", { id: first });
  await wait("reload only the selected copy", () => state.active === first && !current().sleeping &&
    !current().busy && current().title === "Luma First" && current().url === url && tab(second).sleeping);
  send("select", { id: original });
  for (const id of opened) send("close", { id });
  await wait("restore tabs after background unload", () => state.active === original &&
    state.tabs.length === before.length && state.tabs.every((t, i) => t.id === before[i]));
}
async function checkUnloadTab(wait, url) {
  const original = state.active, count = state.tabs.length;
  send("open", { url });
  await wait("open page to unload", () => state.tabs.length === count + 1 &&
    current().url === url && !current().busy && current().title === "Luma First");
  const id = state.active;
  const target = () => state.tabs.find(t => t.id === id);
  send("select", { id: original });
  await wait("background tab can unload", () => state.active === original && canUnload(target()));
  function ask() {
    tabNodes.get(id).dispatchEvent(new MouseEvent("contextmenu", { bubbles: true, cancelable: true }));
    $('#tabContext [data-action="unloadTab"]').click();
    if (document.activeElement?.dataset.action !== "hide") throw Error("Unload cancel focus");
  }
  ask();
  $("#panel .actions [data-action=hide]").click();
  if (panel || target().sleeping) throw Error("Cancel unload");
  ask();
  $("#confirmUnload").click();
  await wait("unload keeps the tab", () => state.active === original && target()?.sleeping &&
    target().url === url && target().title === "Luma First" && state.tabs.at(-1).id === id);
  send("select", { id });
  await wait("reload discarded page", () => state.active === id && !current().sleeping &&
    !current().busy && current().url === url && current().title === "Luma First");
  send("select", { id: original });
  send("close", { id });
  await wait("close restored page", () => state.active === original && state.tabs.length === count && !target());
}
async function checkReloadBypass(wait, url) {
  const probe = url + "reload-probe", original = state.active, count = state.tabs.length;
  send("open", { url: probe });
  await wait("initial cache probe", () => state.tabs.length === count + 1 &&
    current().url === probe && !current().busy && current().title === "Luma cache 1");
  const id = state.active;
  // A second document must reuse the script before we can prove a cache bypass.
  go(probe + "-warm");
  await wait("normal navigation reuses cached script", () => state.active === id &&
    current().url === probe + "-warm" && !current().busy && current().title === "Luma warm 1");
  $("#reload").dispatchEvent(new MouseEvent("click", { shiftKey: true, bubbles: true }));
  await wait("reload bypasses cached resource", () => state.active === id &&
    current().url === probe + "-warm" && !current().busy && current().title === "Luma warm 2");
  send("select", { id: original });
  send("close", { id });
  await wait("close cache probe", () => state.active === original && state.tabs.length === count &&
    !state.tabs.some(t => t.id === id));
}
async function checkFind(wait) {
  action("menu");
  if ($("#panel [data-action=print]")?.disabled !== false) throw Error("Print action");
  $("#panel [data-action=find]").click();
  const field = $("#findTerm");
  if (!field || document.activeElement !== field) throw Error("Find field focus");
  field.value = "fIrSt";
  field.dispatchEvent(new Event("input"));
  await wait("case-insensitive find", () => $("#findStatus")?.dataset.result === "found");
  $("#findPrev").click();
  $("#findNext").click();
  field.value = 'missing "λ" & <test>';
  field.dispatchEvent(new Event("input"));
  field.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", bubbles: true }));
  await wait("find missing text", () => $("#findStatus")?.dataset.result === "empty");
  field.value = "";
  field.dispatchEvent(new Event("input"));
  if ($("#findStatus").textContent || !$("#findNext").disabled) throw Error("Clear find");
  field.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true }));
  if (panel) throw Error("Close find");
}
async function checkDesktop(url) {
  async function wait(label, condition) {
    for (let i = 0; i < 160; i++) {
      if (condition()) return;
      await new Promise((resolve) => setTimeout(resolve, 40));
    }
    throw new Error(label + " timed out");
  }
  try {
    await wait("English UI", () => state.home && current().title === "New tab" && $("#logo img")?.naturalWidth);
    checkLargeLibrary();
    await checkTabGroups(wait);
    action("settings");
    for (const code of ["es", "ru", "en"]) {
      const field = $("#language");
      field.value = code;
      field.dispatchEvent(new Event("change"));
      await wait("language " + code, () => locale === code && db.locale === code && current().title === tr("New tab"));
    }
    hide();
    action("about");
    $("#panel [data-action=support]").click();
    if ($("#supportAddress").value !== supportAddress) throw new Error("support link");
    hide();
    $("#newtab").click();
    await wait("open tab", () => state.tabs.length === 2);
    go(url);
    await wait("WebKit load", () => current().title === "Luma First" && !current().busy && db.history.length > 0);
    await checkFind(wait);
    send("togglePinned", { id: state.active });
    await wait("pin tab", () => current().pinned && state.tabs[0].id === state.active);
    send("togglePinned", { id: state.active });
    await wait("unpin tab", () => !current().pinned);
    $("#star").click();
    await wait("bookmark", () => db.stars.length === 1);
    await checkBookmarkEdits(wait, url);
    go(url + "second");
    await wait("WebKit second page", () => current().title === "Luma Second" && !current().busy);
    await checkHistoryFilters(wait, url);
    await checkReloadBypass(wait, url);
    await checkUnloadTab(wait, url);
    await checkUnloadBackground(wait, url);
    send("back");
    await wait("WebKit history", () => current().title === "Luma First" && !current().busy);
    go(url + "download");
    await wait("WebKit download", () => outcomes.length === 1);
    const saved = transfers.get(outcomes[0]);
    if (saved.state !== "done" || saved.name !== "luma-test.txt" || saved.received !== 19)
      throw new Error("Unexpected download outcome");
    action("downloads");
    if (!$("#downloadsPanel [data-action=revealDownload]")) throw new Error("Missing download");
    $("#downloadsPanel [data-action=clearDownloads]").click();
    if (transfers.size) throw new Error("Download list was not cleared");
    hide();
    send("close");
    await wait("close tab", () => state.home && state.tabs.length === 1);
    send("finishCheck", { ok: true });
  } catch (e) {
    send("finishCheck", { ok: false, error: String(e) });
  }
}
async function check(url, online) {
  const passed = [];
  try {
    async function wait(label, fn) {
      for (let j = 0; j < (label === "HTTPS" ? 335 : 120); j++) {
        if (fn()) {
          passed.push(label);
          return;
        }
        await new Promise((r) => setTimeout(r, 35));
      }
      throw Error(label + " timed out");
    }
    await wait("English default", () => locale === "en" && document.documentElement.lang === "en" &&
      current().title === "New tab" && addr.placeholder === "Search Google or type a URL" &&
      $("#theme").textContent.includes("Customize Luma") && !/\p{Script=Cyrillic}/u.test(document.body.innerText));
    await wait("new tab", () => state.home && $("#logo img").naturalWidth > 0 && $$(".pin").length > 1);
    await new Promise((r) => setTimeout(r, 240));
    send("capture");
    await wait("preview", () => captured);
    checkLargeLibrary();
    passed.push("large bookmark library");
    await checkTabGroups(wait);
    action("about");
    $("#panel [data-action=licenses]").click();
    await wait("embedded licenses", () => $("#notices")?.textContent.includes("MIT License") &&
      $("#notices").textContent.includes("Third-party notices"));
    hide();
    action("about");
    $("#panel [data-action=support]").click();
    await wait("support address", () => $("#supportAddress").value === supportAddress &&
      supportAddress.length === 34 && supportUrl.endsWith("/" + supportAddress));
    hide();
    action("settings");
    for (const code of ["ru", "es", "en"]) {
      const select = $("#language");
      select.value = code;
      select.dispatchEvent(new Event("change"));
      await wait("language " + code, () => locale === code && $("#language")?.value === code &&
        document.documentElement.lang === code && db.locale === code &&
        current().title === tr("New tab") && $("#newtab").title === tr("New tab (Ctrl+T)") &&
        (code === "en" ? $("#back").title === "Back (Alt+Left)" : $("#back").title !== "Back (Alt+Left)"));
    }
    hide();
    send("testFrame");
    await wait(
      "single Win32 title bar",
      () => frameValid && document.querySelectorAll("#win").length === 1,
    );
    $("#keyBtn").click();
    await wait("passwords menu", () => panel === "vault");
    $("#panel [data-action=importGuide]").click();
    await wait("CSV wizard", () => panel === "importGuide" && !!$("#panel [data-action=importCSV]"));
    hide();
    captured = false;
    $("#newtab").click();
    await wait("plus", () => state.tabs.length === 2);
    const last = state.active;
    addr.value = url;
    addr.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter" }));
    await wait("page", () => current().title === "Luma First" && !current().busy);
    send("testRegion");
    await wait("native view region", () => regionOK);
    send("capture", { page: true });
    await wait("page rendered", () => captured);
    await checkFind(wait);
    $("#star").click();
    await wait("bookmark", () => db.stars.some((v) => v.url === url));
    await checkBookmarkEdits(wait, url);
    go(url + "second");
    await wait("second page", () => current().title === "Luma Second" && !current().busy);
    await checkHistoryFilters(wait, url);
    await checkReloadBypass(wait, url);
    await checkUnloadTab(wait, url);
    await checkUnloadBackground(wait, url);
    $("#back").click();
    await wait("back", () => current().title === "Luma First" && !current().busy && state.forward);
    $("#forward").click();
    await wait("forward", () => current().title === "Luma Second" && !current().busy);
    $("#menu").click();
    await wait("menu", () => !!$("#panel [data-action=history]"));
    $("#panel [data-action=history]").click();
    await wait("history", () => $$("#rows .row").length >= 2);
    hide();
    send("select", { id: 1 });
    await wait("switch", () => state.home && state.active === 1);
    send("close", { id: last });
    await wait("close", () => state.tabs.length === 1 && state.reopen);
    send("reopen");
    await wait("reopen", () => current().title === "Luma Second" && !current().busy);
    send("zoom", { value: 1.25 });
    await wait("zoom", () => state.zoom === 125);
    send("zoom", { value: 1 });
    send("pin", { title: "Demo", url });
    await wait("add shortcut", () => db.pins.some((v) => v.url === url));
    send("unpin", { url });
    await wait("remove shortcut", () => !db.pins.some((v) => v.url === url));
    action("settings");
    document.querySelector('[data-switch="toggleBar"]').click();
    await wait(
      "bookmark bar",
      () => db.show_bar && !$("#bookmarkbar").hidden && $("#barlinks [data-go]") &&
        $("#barlinks [data-folder]"),
    );
    $("#barlinks [data-go]").dispatchEvent(
      new MouseEvent("contextmenu", { bubbles: true, cancelable: true, clientX: 30, clientY: 115 }),
    );
    await wait("Chrome bookmark menu", () => !!$("#originalBrowser"));
    hide();
    action("settings");
    document.querySelector('[data-switch="togglePins"]').click();
    await wait("shortcut visibility", () => !db.show_pins && $("#pins").hidden);
    document.querySelector('[data-switch="toggleSave"]').click();
    await wait("save prompt setting", () => db.save_passwords);
    send("testSave");
    await wait("WebView2 save prompt enabled", () => saveState === true);
    send("toggleSave");
    await wait("save setting off", () => !db.save_passwords);
    send("testSave");
    await wait("WebView2 save prompt disabled", () => saveState === false);
    hide();
    send("theme", { value: "blue" });
    await wait("theme", () => document.documentElement.dataset.theme === "blue");
    async function checkSession(label, views, stored) {
      sessionStatus = null;
      send("testSession");
      await wait(label, () => sessionStatus?.views === views && sessionStatus.stored === stored);
    }
    async function startupMode(mode) {
      action("settings");
      const field = $("#startup");
      field.value = mode;
      field.dispatchEvent(new Event("change"));
      await wait("startup " + mode, () => db.startup === mode && field.value === mode);
      hide();
    }
    await checkSession("default startup stores no tabs", 1, false);
    await startupMode("continue");
    send("open", { url });
    await wait("two open pages", () => current().title === "Luma First" && db.history[0]?.url === url && !current().busy);
    send("togglePinned", { id: state.active });
    await wait("pin active page", () => current().pinned && state.tabs[0].id === state.active);
    await checkSession("session saved", 2, true);
    const beforeRestart = state.active;
    send("testRestart", { clean: true });
    await wait("resume active tab", () =>
      state.active !== beforeRestart && state.tabs.length === 2 && current().title === "Luma First" &&
      !current().busy && current().pinned && !!state.tabs[1].sleeping && !state.recovery);
    await checkSession("no background controller", 1, true);
    action("bookmarkAll");
    $("#newFolder").value = "Session";
    $("#saveBookmark").click();
    await wait("bookmark a sleeping tab", () => !panel && state.tabs[1].sleeping &&
      db.stars[1]?.url === state.tabs[1].url && db.stars[1].folders?.[0] === "Session");
    await checkSession("bookmarks keep one controller", 1, true);
    send("togglePinned", { id: state.active });
    await wait("unpin after restore", () => !current().pinned && state.tabs[0].id === state.active);
    send("move", { id: state.active, to: state.tabs[1].id });
    await wait("reorder after unpin", () => state.tabs[0].sleeping && state.tabs[1].id === state.active);
    send("select", { id: state.tabs[0].id });
    await wait("wake tab on selection", () => current().title === "Luma Second" && !current().busy);
    await checkSession("both controllers active", 2, true);
    send("testRestart", { clean: false });
    await wait("crash recovery prompt", () =>
      state.home && panel === "recovery" && state.recovery === 2 && $("#panel h3").textContent.includes("2 tabs"));
    await checkSession("no requests before approval", 0, true);
    captured = false;
    send("capture", { recovery: true });
    await wait("recovery preview", () => captured);
    hide();
    $("#menu").click();
    $("#panel [data-action=recovery]").click();
    $("#panel [data-action=restoreTabs]").click();
    await wait("recover from menu", () => current().title === "Luma Second" && !current().busy &&
      state.tabs[1]?.sleeping && !state.recovery);
    send("forget", { url: url + "second" });
    await wait("forget recovered page", () => !db.history.some((v) => v.url === url + "second"));
    send("testRestart", { clean: false });
    await wait("forgotten page excluded", () =>
      panel === "recovery" && state.recovery === 1 && $("#panel h3").textContent.includes("1 tab"));
    $("#panel [data-action=discardTabs]").click();
    await wait("decline recovery", () => state.home && !state.recovery && state.tabs.length === 1);
    await checkSession("decline clears snapshot", 0, false);
    await startupMode("recover");
    go(url);
    await wait("recovery enabled", () => current().title === "Luma First" && !current().busy);
    await checkSession("recovery file exists", 1, true);
    send("open", { url: url + "second?code=example" });
    await wait("query page", () => current().title === "Luma Second" && !current().busy);
    send("testRestart", { clean: false });
    await wait("exclude query page", () => panel === "recovery" && state.recovery === 1);
    $("#panel [data-action=restoreTabs]").click();
    await wait("blank if selected URL was excluded", () =>
      state.home && !state.recovery && state.tabs.length === 2 && state.tabs[1].sleeping);
    await checkSession("no active page means no requests", 0, true);
    send("testRestart", { clean: true });
    await wait("clean exit in recovery mode", () => state.home && state.tabs.length === 1 && !state.recovery);
    await checkSession("clean exit drops snapshot", 0, false);
    go(url);
    await wait("fresh page after recovery", () => current().title === "Luma First" && !current().busy);
    await checkSession("fresh session", 1, true);
    send("clearHistory");
    await wait("history cleared", () => !db.history.length);
    await checkSession("no stale tabs after clear", 1, false);
    go(url + "second");
    await wait("store again after subsequent visit", () => db.history[0]?.url === url + "second");
    await checkSession("new address recorded", 1, true);
    await startupMode("new");
    await checkSession("disabling removes existing snapshot", 1, false);
    if (online) {
      go("https://example.com/");
      await wait(
        "HTTPS",
        () =>
          current().title.includes("Example Domain") &&
          !current().busy &&
          db.history.some((l) => l.url === "https://example.com/"),
      );
    }
    send("finishCheck", { ok: true, passed });
  } catch (e) {
    send("finishCheck", { ok: false, error: e.message, passed, task: current().title });
  }
}
bridge?.addEventListener("message", (e) => receive(e.data));
// The first native state draws the actual selected tab and toolbar.
send("ready");
