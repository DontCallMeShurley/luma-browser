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
window.addEventListener("unhandledrejection", () => send("interfaceError", { message: "Promise rejected", line: 0 }));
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
const homeKeys = isMac ? "⇧⌘H" : "Alt+Home";
const homeButton = $("#homeButton");
homeButton.setAttribute("aria-keyshortcuts", isMac ? "Meta+Shift+H" : "Alt+Home");
function homeHint() {
  homeButton.title = tr("Home") + " (" + homeKeys + ")";
}
homeHint();
labels.push(homeHint);
function setLocale(message) {
  locale = message.locale;
  translations = Object.assign(Object.create(null), message.labels);
  document.documentElement.lang = locale;
  labels.forEach((update) => update());
  for (const el of $$("[data-icon][title]")) el.setAttribute("aria-label", el.title);
  // The native hosts send the locale before the first library and tab state.
  // Apply labels immediately, without building a placeholder profile.
  if (!hasLibrary && !hasState) return;
  lastPins = "";
  barSource = null;
  for (const node of tabNodes.values()) node.summary = null;
  library();
  refresh();
  if (panel === "settings") {
    prefs();
    if (!$("#settingsSearch").value) $("#language").focus();
  }
  if (panel === "performance") showPerformance();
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
  firstPage: "M5 5v14m13-14-7 7 7 7",
  prevPage: "M15 5l-7 7 7 7",
  nextPage: "M9 5l7 7-7 7",
  lastPage: "M19 5v14M6 5l7 7-7 7",
  plus: "M12 4v16M4 12h16",
  min: "M5 12h14",
  max: "M5 5h14v14H5z",
  restore: "M8 8V4h12v12h-4 M4 8h12v12H4z",
  cross: "M5 5l14 14M19 5 5 19",
  reload: "M19 10a7.4 7.4 0 1 0 .1 5M19 4v6h-6",
  home: "M3 10.5 12 3l9 7.5M5 9v11h5v-6h4v6h5V9",
  star: "M12 2.6 15 9l7 .9-5.1 4.9 1.2 6.9-6.1-3.3-6.1 3.3 1.2-6.9L2 9.9 9 9z",
  book: "M12 6Q7 3 2 5v14q5-2 10 1 5-3 10-1V5q-5-2-10 1v14",
  check: "M5 12l4.5 4.5L19 7",
  unread: "M20 12a8 8 0 1 1-16 0 8 8 0 1 1 16 0ZM12 12h.01",
  download: "M12 3v12m-5-5 5 5 5-5M4 15v5h16v-5",
  search: "M16 10.5A6.5 6.5 0 1 1 3 10.5a6.5 6.5 0 0 1 13 0ZM14 15l6 6",
  sliders:
    "M4 7h4m4 0h8M4 17h8m4 0h4M12 7a2.3 2.3 0 1 1-4.6 0A2.3 2.3 0 0 1 12 7ZM16.6 17a2.3 2.3 0 1 1-4.6 0 2.3 2.3 0 0 1 4.6 0Z",
  pen: "M4 16 16.5 3.5a1.5 1.5 0 0 1 2 0l2 2a1.5 1.5 0 0 1 0 2L8 20l-5 1zM14 6l4 4",
  sleep: "M20.5 14A9 9 0 0 1 10 3.5 9 9 0 1 0 20.5 14Z",
  history: "M4 10a8.4 8.4 0 1 1 1 7M3 4v6h6m3-3v5l3 2",
  tabs: "M3 4h18v16H3zM3 9h18m-9-5v5",
  group: "M3 4h13v12H3zM8 20h13V9",
  globe: "M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0ZM3 12h18M12 3a15 15 0 0 0 0 18 15 15 0 0 0 0-18Z",
  settings:
    "M10 2h4l.7 2.3 2 .9 2.1-1.1 2.4 3.5-1.6 1.9.4 2.4 2 1-1.2 4.2-2.4-.2-1.6 1.8.2 2.2-4 1.1-1.2-2-2.4-.4-1.8 1.6-3.5-2.5 1-2.2-.9-2L2 14v-4l2.3-.7.9-2-1-2L7.6 3l1.8 1.5ZM15.5 12a3.5 3.5 0 1 1-7 0 3.5 3.5 0 1 1 7 0Z",
  full: "M4 9V4h5m6 0h5v5m0 6v5h-5m-6 0H4v-5",
  pin: "M8 3h8m-7 0v6l-4 5v1h14v-1l-4-5V3m-3 12v6",
  edit: "M4 16L16 4l4 4L8 20H4zM14 6l4 4",
  duplicate: "M8 8h12v12H8zM4 16V4h12",
  qr: "M3 3h6v6H3zM15 3h6v6h-6zM3 15h6v6H3zM14 14h3v3h4m-7 4h3m4 0h.1m0-7h.1",
  speaker: "M3 9h4l5-4v14l-5-4H3zM16 8a6 6 0 0 1 0 8m3-11a10 10 0 0 1 0 14",
  mute: "M3 9h4l5-4v14l-5-4H3zM16 9l6 6m-6 0 6-6",
  bin: "M3 6h18m-16 0 1 15h12l1-15M9 6V3h6v3m-5 4v7m4-7v7",
  code: "M8 6 2 12l6 6m8-12 6 6-6 6m-2-15-4 18",
  gauge: "M3.3 18a10 10 0 1 1 17.4 0H3.3ZM12 14l5-6M6 12h1m5-6v1m5 5h1",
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
// Only the last selected tab ID survives the search popup. No titles,
// addresses or references to closed pages are retained for this shortcut.
let previousTabId = 0;
let hasLibrary = false, hasState = false;
let db = { stars: [], history: [], pins: [], theme: "system", engine: "Google" },
  state = { active: 1, tabs: [{ id: 1, title: tr("New tab"), url: "" }], home: true, zoom: 100 },
  panel = "",
  editing = false,
  marked = -1,
  dragging = 0,
  toastTimer,
  homeDirty = false,
  searchEngine = {value:"Google", label:"Google"},
  lastEngine = null,
  lastPins = "",
  priorAddress = "",
  stamp = "";
// A versioned snapshot can serve many selections. Index long strips once,
// keeping the small and legacy snapshots on the allocation-free path.
let tabPositions = null;
function indexTabs(tabs, start = 0) {
  if (tabs.length <= 128) {
    tabPositions = null;
    return;
  }
  if (!tabPositions) {
    tabPositions = new Map();
    start = 0;
  }
  for (let i = start; i < tabs.length; i++) tabPositions.set(tabs[i].id, i);
}
function tabIndex(id, tabs = state.tabs) {
  if (tabPositions && tabs === state.tabs) return tabPositions.get(id) ?? -1;
  if (tabs === strip?.tabs && strip.positions) return strip.positions.get(id) ?? -1;
  return tabs.findIndex(t => t.id === id);
}
const current = () => state.tabs[tabIndex(state.active)] || state.tabs[0];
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
  historyRevision = 0,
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
  if (!db.show_bar || !hasState) return;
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
  const paged = folder && items.length > bookmarkBatch;
  let visible = items, start = folder ? 0 : barLimit, cursor = start;
  const labelOf = l => l.folders?.length > 1 ? l.folders.slice(1).join(" / ") + " / " + l.title : l.title;
  const globe = icon("globe");
  function batch() {
    const html = [], end = Math.min(cursor + bookmarkBatch, visible.length);
    for (; cursor < end; cursor++) {
      const l = visible[cursor], label = esc(labelOf(l));
      const target = l.children ? `data-folder="${cursor}"` : `data-go="${esc(l.url)}"`;
      html.push(`<button class="row" title="${label}" ${target}>${l.children ? folderMark : globe}<span class="ellipsis">${label}</span>${l.children ? "›" : ""}</button>`);
    }
    return html.join("");
  }
  const open = folder?.title.trim() ?
    `<button class="row" id="openFolder" aria-haspopup="dialog">${icon("tabs")}<span>${esc(tr("Open all"))}</span>${items.length}</button>` +
    `<button class="row" id="renameFolder" aria-haspopup="dialog">${icon("edit")}<span>${esc(tr("Rename folder"))}</span></button><hr>` : "";
  const control = (id, pic, label, disabled = false) =>
    `<button class="icon" id="${id}Folder" title="${esc(tr(label))}" aria-label="${esc(tr(label))}" aria-controls="folderRows"${disabled ? " disabled" : ""}>${icon(pic)}</button>`;
  const range = () => visible.length
    ? tr("{first}–{last} of {total}", {first:start + 1, last:cursor, total:visible.length})
    : tr("No matches");
  const initial = batch();
  const search = esc(tr("Search this folder"));
  const tools = paged ? `<div id="folderActions">${open}</div>` +
    `<input class="input" id="filterFolder" placeholder="${search}" aria-label="${search}" aria-controls="folderRows">` +
    '<div id="folderPages">' + control("first", "firstPage", "First page", true) +
    control("prev", "prevPage", "Previous page", true) + `<span id="folderRange" role="status">${esc(range())}</span>` +
    control("next", "nextPage", "Next page") + control("last", "lastPage", "Last page") + '</div>' : open;
  show("folder", tools + `<div id="folderRows">${initial}</div>` +
    `<button class="moreBookmarks" id="moreFolder" ${cursor === items.length ? "hidden" : ""}>${esc(tr("Show more bookmarks"))}</button>`,
    { left: at, top: 119, width: 328 });
  const rows = $("#folderRows"), more = $("#moreFolder");
  if (open) {
    const target = {group: "bookmark_bar", folders: [folder.title]};
    $("#openFolder").onclick = () => confirmFolder(target, items.length, revision);
    $("#renameFolder").onclick = () => renameFolder(target, items.length, revision);
  }
  rows.onclick = (e) => {
    const child = e.target.closest("[data-folder]");
    if (child) barPopup(child.getBoundingClientRect().left, items[+child.dataset.folder], revision);
  };
  function updatePage() {
    more.hidden = cursor === visible.length;
    if (!paged) return;
    $("#firstFolder").disabled = $("#prevFolder").disabled = start === 0;
    $("#lastFolder").disabled = $("#nextFolder").disabled = more.hidden;
    const status = $("#folderRange"), label = range();
    if (status.textContent !== label) status.textContent = label;
  }
  more.onclick = () => {
    const previous = rows.lastElementChild;
    rows.insertAdjacentHTML("beforeend", batch());
    updatePage();
    previous?.nextElementSibling?.focus();
    bounds();
  };
  if (paged) {
    const field = $("#filterFolder");
    const lastPage = () => Math.max(0, Math.floor((visible.length - 1) / bookmarkBatch) * bookmarkBatch);
    function page(at, focus = true, next = visible) {
      // A narrower query often leaves the first page intact. Compare the
      // actual entries because two bookmarks can have the same address.
      const count = Math.min(bookmarkBatch, next.length - at);
      let same = count === cursor - start;
      for (let i = 0; same && i < count; i++) same = visible[start + i] === next[at + i];
      visible = next;
      start = cursor = at;
      if (same) cursor += count;
      else rows.innerHTML = batch();
      updatePage();
      pop.scrollTop = 0;
      if (focus) rows.firstElementChild?.focus({preventScroll:true});
      bounds();
    }
    $("#firstFolder").onclick = () => page(0);
    $("#prevFolder").onclick = () => page(Math.max(0, start - bookmarkBatch));
    $("#nextFolder").onclick = () => page(cursor);
    $("#lastFolder").onclick = () => page(lastPage());
    let keys;
    field.oninput = () => {
      const q = field.value.trim().toLowerCase();
      // Build the folder index on first search. Never broaden a filtered Open all.
      if (q && !keys) keys = items.map(l => (labelOf(l) + " " + l.url).toLowerCase());
      const filtered = q ? items.filter((_, i) => keys[i].includes(q)) : items;
      $("#folderActions").hidden = !!q;
      page(0, false, filtered);
    };
    rows.onkeydown = e => {
      if (e.isComposing || e.shiftKey || e.altKey || e.ctrlKey || e.metaKey) return;
      const row = e.target.closest("[data-go]");
      if (!row) return;
      const backwards = e.key === "ArrowUp";
      if (e.key === "Home" || e.key === "End") {
        e.preventDefault();
        const end = e.key === "End";
        page(end ? lastPage() : 0, false);
        (end ? rows.lastElementChild : rows.firstElementChild)?.focus();
      } else if (backwards || e.key === "ArrowDown") {
        e.preventDefault();
        const next = backwards ? row.previousElementSibling : row.nextElementSibling;
        if (next) next.focus();
        else if (backwards && !start) field.focus();
        else if (backwards) {
          page(Math.max(0, start - bookmarkBatch), false);
          rows.lastElementChild?.focus();
        } else if (cursor < visible.length) page(cursor);
      }
    };
    field.onkeydown = e => {
      if (e.isComposing) return;
      if (e.key === "Enter") {
        e.preventDefault();
        rows.firstElementChild?.click();
      } else if (e.key === "ArrowDown") {
        e.preventDefault();
        rows.firstElementChild?.focus();
      }
    };
  }
  ($("#filterFolder") || $("#openFolder") || rows.firstElementChild)?.focus({ preventScroll: true });
}
document.addEventListener("click", (e) => {
  const el = e.target.closest("#barlinks [data-folder],#overflow");
  if (!el) return;
  barPopup(el.getBoundingClientRect().left, el.id === "overflow" ? null : barItems[+el.dataset.folder]);
});
function optionSwitch(command, label, on, note) {
  const description = note ? ` aria-describedby="${note}"` : "";
  return `<label class="switch">${esc(label)}<input type="checkbox" data-switch="${command}"${description} ${on ? "checked" : ""}></label>`;
}
let memoryControl = false;
function memorySetting() {
  if (!memoryControl) return "";
  return '<div id="memorySetting" data-setting="toggleMemory">' +
    optionSwitch("toggleMemory", tr("Reduce background memory"), db.reduce_background_memory === true, "memoryNote") +
    '<p class="note" id="memoryNote">' +
    esc(tr("Inactive tabs stay open but may take longer to show.")) +
    '</p></div>';
}
let idleControl = false;
function idleSetting() {
  if (!isWindows || !idleControl) return "";
  return '<div id="idleSetting" data-setting="pauseIdleTabs">' +
    optionSwitch("pauseIdleTabs", tr("Pause inactive tabs"), db.pause_idle_tabs === true, "idleNote") +
    '<p class="note" id="idleNote">' +
    esc(tr("Pauses eligible unpinned tabs after 5 minutes. Select a tab to resume it. Turns off Reduce background memory.")) +
    '</p></div>';
}
function prepareSetting() {
  if (!isWindows) return "";
  return '<div id="prepareSetting" data-setting="prepareNewTabs">' +
    optionSwitch("prepareNewTabs", tr("Prepare new tabs while typing"), db.prepare_new_tabs === true, "prepareNote") +
    '<p class="note" id="prepareNote">' +
    esc(tr("Uses extra memory. Pages load only after Enter or a click.")) +
    '</p></div>' +
    '<div id="nextViewSetting" data-setting="prepareNextView">' +
    optionSwitch("prepareNextView", tr("Keep a new tab ready"), db.prepare_next_view === true, "nextViewNote") +
    '<p class="note" id="nextViewNote">' +
    esc(tr("Uses extra memory for up to 10 seconds. No page is prefetched.")) +
    '</p></div>' +
    '<div id="spareRendererSetting" data-setting="spareRenderer">' +
    optionSwitch("spareRenderer", tr("Keep a spare renderer (experimental)"), db.spare_renderer === true, "spareRendererNote") +
    '<p class="note" id="spareRendererNote">' +
    esc(tr("WebView2 may keep an extra process in memory while Luma runs. Restart Luma to apply this change.")) +
    '</p></div>';
}
document.addEventListener("change", (e) => {
  const key = e.target.dataset.switch;
  if (key === "pauseIdleTabs") {
    if (!isWindows || !idleControl) return;
    const enabled = e.target.checked;
    e.target.checked = db.pause_idle_tabs === true;
    send(key, {enabled});
  } else if (key === "prepareNewTabs" || key === "prepareNextView" || key === "spareRenderer") {
    if (isWindows) send(key, { enabled: e.target.checked });
  } else if (key) send(key);
});

function library() {
  theme();
  const hideHome = db.show_home !== true;
  if (homeButton.hidden !== hideHome) homeButton.disabled = homeButton.hidden = hideHome;
  renderBar();
  searchEngine = readEngine();
  const {value, label, host} = searchEngine;
  const q = value ? tr("Search {engine} or type a URL", {engine:label}) : label;
  addr.placeholder = q;
  query.placeholder = q;
  const destination = host || !value ? " · " + label : "";
  addr.setAttribute("aria-label", tr("Address bar") + destination);
  query.setAttribute("aria-label", tr("Search the web") + destination);
  if (panel === "settings") {
    syncEngine();
    $("#settingsSearch").filter();
  }
  homeDirty = true;
  if (db.show_pins === false && $("#pins").firstChild) {
    $("#pins").replaceChildren();
    lastPins = "";
  }
  if (bookmarkReview && bookmarkReview.revision !== libraryRevision)
    returnToBookmarks(bookmarkReview, tr("Bookmarks changed. Choose the file again."), true);
  else if (panel === "stars") list(panel);
  if (panel === "history") refreshHistory();
  if (panel === "readingList") $("#readingList").reload();
}
// The library can arrive before we know whether the user restored a page.
// Build the logo and shortcuts synchronously on the first visible Home state.
function renderHome() {
  homeDirty = false;
  const {value, label, host} = searchEngine;
  const identity = host ? value + " · " + host : label;
  const logo = $("#logo");
  logo.setAttribute("role", "img");
  logo.setAttribute("aria-label", tr("Search engine") + " · " + identity);
  if (lastEngine !== identity) {
    lastEngine = identity;
    logo.classList.toggle("customEngine", !!host || !value);
    logo.innerHTML = host ? '<bdi>' + esc(value) + '</bdi><small dir="ltr">' + esc(host) + '</small>' :
      value === "Google" ? img("google") : esc(label);
  }
  if (db.show_pins === false) return;
  const key = JSON.stringify(db.pins);
  if (key !== lastPins) {
    lastPins = key;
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
}
// Native edits replace the entire bookmarks array. Cache by identity so a
// same-sized replacement cannot reuse the previous membership or retain it.
const bookmarkLookups = new WeakMap();
function hasBookmark(url) {
  const stars = db.stars;
  if (stars.length < 128) return stars.some(link => link.url === url);
  const cached = bookmarkLookups.get(stars);
  if (!cached) {
    // A single page may update its title and toolbar several times at launch.
    // Wait for another address before paying for the full index.
    const saved = stars.some(link => link.url === url);
    bookmarkLookups.set(stars, {url, saved, index:null});
    return saved;
  }
  if (cached.url === url) return cached.saved;
  if (!cached.index) {
    cached.index = new Set();
    for (const link of stars) cached.index.add(link.url);
  }
  return cached.index.has(url);
}
function updateStar() {
  const url = current().url;
  const saved = !state.home && hasBookmark(url),
    star = $("#star");
  star.classList.toggle("saved", saved);
  toolbarLabel(star, (saved ? tr("Remove bookmark") : tr("Bookmark this tab")) + (isMac ? " (⌘D)" : " (Ctrl+D)"));
  if (star.hidden !== state.home) star.hidden = state.home;
}
// Keep a stable element for each rendered tab. A background title or icon
// update should leave the other tabs, their images and keyboard focus alone.
const tabNodes = new Map();
// Marks never change which page is displayed. Keep IDs, not offscreen elements.
const markedTabs = new Set();
let markAnchor = null;
function paintMark(node, marked) {
  if (node.marked === marked) return;
  node.marked = marked;
  node.classList.toggle("marked", marked);
  node.setAttribute("aria-label", node.title + (marked ? tr(" · Marked") : ""));
}
function drawMarks() {
  for (const [id, node] of tabNodes) paintMark(node, markedTabs.has(id));
  reportMarks();
}
function reportMarks() {
  $("#markStatus").textContent = markedTabs.size ? tr("Tabs marked: {count}", {count:markedTabs.size}) : "";
}
function clearMarks() {
  markAnchor = null;
  if (!markedTabs.size) return;
  markedTabs.clear();
  drawMarks();
}
function markTab(id, range, fallback = state.active) {
  const end = tabIndex(id, strip.tabs);
  if (end < 0) return;
  if (range) {
    if (markAnchor == null || tabIndex(markAnchor, strip.tabs) < 0) markAnchor = fallback;
    const start = tabIndex(markAnchor, strip.tabs);
    if (start < 0) return;
    markedTabs.clear();
    for (let i = Math.min(start, end); i <= Math.max(start, end); i++) markedTabs.add(strip.tabs[i].id);
  } else {
    markAnchor = id;
    if (!markedTabs.delete(id)) markedTabs.add(id);
  }
  drawMarks();
  tabNodes.get(id)?.focus({ preventScroll:strip.windowed });
}
function reconcileMarks() {
  if (markAnchor != null && tabIndex(markAnchor) < 0) markAnchor = null;
  if (!markedTabs.size) return;
  const live = new Set(state.tabs.map(t => t.id)), before = markedTabs.size;
  for (const id of markedTabs) if (!live.has(id)) markedTabs.delete(id);
  if (markedTabs.size !== before) drawMarks();
}
// Window-local only. Neither the native tab rows nor their order change.
const tabGroups = new Map(), groupedTabs = new Map();
// A collapsed group keeps one real tab on the strip, even when its other
// members are scattered. Search and native updates always use state.tabs.
const collapsedGroups = new Map();
let nextGroupId = 1;
function hiddenMember(id) {
  if (!collapsedGroups.size) return false;
  const group = groupedTabs.get(id);
  return group && collapsedGroups.has(group.id) && collapsedGroups.get(group.id) !== id;
}
function refreshGroups() {
  refreshTabs();
  if (!strip.windowed) tabSize();
}
function toggleGroup(origin) {
  const group = groupedTabs.get(origin);
  if (dragging || !group || group.members.size < 2 || hiddenMember(origin)) return;
  if (panel) hide();
  const anchor = group.members.has(state.active) ? state.active : origin;
  if (!collapsedGroups.delete(group.id)) {
    collapsedGroups.set(group.id, anchor);
    const before = markedTabs.size;
    for (const id of markedTabs) if (hiddenMember(id)) markedTabs.delete(id);
    if (hiddenMember(markAnchor)) markAnchor = null;
    if (markedTabs.size !== before) reportMarks();
  }
  refreshGroups();
  if (strip.windowed) renderStrip(tabIndex(anchor, strip.tabs));
  const node = tabNodes.get(anchor);
  node?.scrollIntoView({block:"nearest", inline:"nearest"});
  node?.groupToggle?.focus({preventScroll:true});
}
function paintGroupToggle(node, tab) {
  const group = groupedTabs.get(tab.id);
  let toggle = node.groupToggle;
  if (!group || group.members.size < 2) {
    toggle?.remove();
    node.groupToggle = null;
    return;
  }
  if (!toggle) {
    const id = tab.id;
    node.groupToggle = toggle = document.createElement("button");
    toggle.onclick = () => {
      if (toggle.isConnected && groupedTabs.get(id)?.id === +toggle.dataset.groupToggle) toggleGroup(id);
    };
  }
  if (toggle.parentNode !== node) node.insertBefore(toggle, node.querySelector("[data-close]"));
  const count = group.members.size, expanded = !collapsedGroups.has(group.id);
  if (toggle.group === group && toggle.count === count && toggle.expanded === expanded &&
      toggle.nameText === group.name && toggle.language === locale) return;
  Object.assign(toggle, {group, count, expanded, nameText:group.name, language:locale});
  toggle.dataset.groupToggle = group.id;
  toggle.textContent = count;
  toggle.setAttribute("aria-expanded", expanded);
  const args = {name:group.name, count};
  toolbarLabel(toggle, expanded ? tr("Collapse group {name} ({count} tabs)", args) :
    tr("Expand group {name} ({count} tabs)", args));
}
function labelTab(node, tab) {
  const group = groupedTabs.size && groupedTabs.get(tab.id);
  node.title = tab.title + (tab.pinned ? tr(" · Pinned") : "") +
    (tab.sleeping ? tr(" · Loads when selected") : "") +
    (group ? tr(" · Group: {name}", {name:group.name}) : "");
  node.setAttribute("aria-label", node.title + (node.marked ? tr(" · Marked") : ""));
  if (group) {
    node.dataset.group = group.id;
    node.dataset.groupColor = group.color;
  }
}
function assignTabGroup(id, group) {
  const old = groupedTabs.get(id);
  if (old && old !== group) {
    old.members.delete(id);
    if (old.members.size < 2) collapsedGroups.delete(old.id);
    if (!old.members.size) tabGroups.delete(old.id);
    groupedTabs.delete(id);
  }
  if (group && old !== group) {
    group.members.add(id);
    groupedTabs.set(id, group);
  }
  const node = tabNodes.get(id);
  if (node) {
    if (!group) {
      delete node.dataset.group;
      delete node.dataset.groupColor;
    }
    if (node.summary) labelTab(node, node.summary);
  }
}
function reconcileGroups() {
  const positions = tabPositions || new Map(state.tabs.map((tab, i) => [tab.id, i]));
  for (const id of groupedTabs.keys()) {
    const tab = state.tabs[positions.get(id)];
    if (!tab || tab.pinned) assignTabGroup(id, null);
  }
}
const regularTabMinimum = 86;
let strip = null;

function updateTabTotal(node) {
  if (node.total !== strip.count) {
    node.total = strip.count;
    node.setAttribute("aria-setsize", strip.count);
  }
}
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
  let refocus = false;
  if (!old || old.pinned !== tab.pinned || old.mute !== tab.mute) {
    refocus = node.groupToggle && document.activeElement === node.groupToggle;
    node.summary = { ...tab };
    node.marked = false;
    labelTab(node, tab);
    node.className = "tab" + (tab.sleeping ? " sleeping" : "") + (tab.pinned ? " pinned" : "");
    const close = tab.pinned ? "" :
      `<button class="close" title="${esc(tr("Close tab (Ctrl+W)"))}" data-close="${tab.id}">${icon("cross")}</button>`;
    node.innerHTML = favicon(tab) + (tab.pinned ? "" : `<span dir="auto">${esc(tab.title)}</span>`) +
      (tab.mute ? icon("mute") : "") + close;
  } else if (old.title !== tab.title || old.sleeping !== tab.sleeping ||
             old.busy !== tab.busy || old.icon !== tab.icon || old.url !== tab.url) {
    // A navigation can report the URL, title, load state and favicon separately.
    // Keep the controls and their keyboard focus across all four updates.
    node.summary = { ...tab };
    if (old.title !== tab.title || old.sleeping !== tab.sleeping) {
      labelTab(node, tab);
      if (!tab.pinned && old.title !== tab.title) node.querySelector("span").textContent = tab.title;
      if (old.sleeping !== tab.sleeping) node.classList.toggle("sleeping", tab.sleeping);
    }
    if (old.busy !== tab.busy || (!tab.busy && (old.icon !== tab.icon || !old.url !== !tab.url))) {
      node.firstElementChild.outerHTML = favicon(tab);
    }
  }
  if (node.groupToggle || groupedTabs.size) paintGroupToggle(node, tab);
  if (refocus && node.groupToggle) node.groupToggle.focus({preventScroll:true});
  if (markedTabs.size || node.marked) paintMark(node, markedTabs.has(tab.id));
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
  updateTabTotal(node);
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
    for (const i of [selected, focused && tabIndex(focused, tabs),
      dragging ? tabIndex(dragging, tabs) : -1]) {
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
function refreshTabs(selection, change) {
  if (dragging) return;
  const active = state.active, append = change?.kind === "tabsAppended";
  const activating = change?.kind === "tabActivated";
  let tabs = state.tabs, positions;
  if (collapsedGroups.size) {
    const group = groupedTabs.get(active);
    const expanded = group && (strip.active !== active || hiddenMember(active)) && collapsedGroups.delete(group.id);
    if ((selection || activating || append) && !expanded && strip.positions && strip.source === tabs) {
      // With other groups collapsed the visible rows are a separate array.
      // Keep its positions and replace just the waking row, or append fresh IDs.
      tabs = strip.tabs;
      positions = strip.positions;
      if (activating) tabs[positions.get(active)] = change.tab;
      if (append) for (const tab of change.added) {
        positions.set(tab.id, tabs.length);
        tabs.push(tab);
      }
    } else if (collapsedGroups.size) {
      positions = new Map();
      tabs = tabs.filter(tab => {
        const g = groupedTabs.get(tab.id);
        if (g && collapsedGroups.has(g.id)) {
          if (!g.members.has(collapsedGroups.get(g.id))) collapsedGroups.set(g.id, tab.id);
          if (collapsedGroups.get(g.id) !== tab.id) return false;
        }
        positions.set(tab.id, positions.size);
        return true;
      });
    }
  }
  const count = tabs.length, windowed = count > 128;
  const selected = positions ? positions.get(active) : tabIndex(active);
  let pinned = (selection || change) && strip?.tabs === tabs ? strip.pinned : 0;
  if (change?.kind === "tabRemoved" && change.index < pinned) pinned--;
  while (pinned < count && tabs[pinned].pinned) pinned++;
  const switched = strip?.active !== active;
  const moved = switched || selected !== strip.selected || pinned !== strip.pinned;
  const resize = moved || strip.count !== count;
  const focus = document.activeElement, focused = +focus?.closest("[data-tab]")?.dataset.tab;
  if (change?.kind === "tabMoved" && !windowed && strip?.tabs === tabs) {
    // Move one DOM node and renumber only the tabs it passed.
    const move = change;
    strip.selected = selected;
    const source = tabNodes.get(move.id), target = tabNodes.get(move.target);
    tablist.insertBefore(source, move.from < move.to ? target.nextElementSibling : target);
    for (let i = Math.min(move.from, move.to); i <= Math.max(move.from, move.to); i++) updateTab(tabs[i], i);
    if (source.contains(focus)) focus.focus({preventScroll:true});
    return moved;
  }
  // Selecting or waking a tab preserves positions on a short strip.
  // Long strips also move the window of rendered tabs when selection changes.
  if ((selection || activating) && !windowed && strip?.tabs === tabs &&
      tabNodes.has(active) && tabNodes.has(strip.active)) {
    const previous = strip.selected;
    strip.active = active;
    strip.selected = selected;
    if (switched) {
      updateTab(tabs[previous], previous);
      const next = updateTab(tabs[selected], selected);
      if (focused) next.focus({ preventScroll: true });
    }
    // Only compact tabs change width with selection and may need scrolling.
    return switched && tablist.classList.contains("tiny");
  }
  const edit = (append || change?.kind === "tabInserted" || change?.kind === "tabRemoved") &&
    !windowed && !strip?.windowed && strip?.tabs === tabs;
  // At a fixed viewport adding regular tabs can only grow the flex strip up
  // to its limit. Reuse the last width as a lower bound, measuring at the
  // boundary or if the viewport changed before its resize event arrived.
  const room = edit && change.kind !== "tabRemoved" && !pinned && !groupedTabs.size &&
    strip.room?.width > count * regularTabMinimum && strip.room.viewport === innerWidth ? strip.room : null;
  strip = { tabs, active, count, selected, pinned, windowed, positions, source:state.tabs, room };
  if (edit) {
    // The short strip is already in DOM order. Update its membership and
    // the accessible set size without replacing unchanged nodes.
    if (append) {
      for (let i = count - change.added.length; i < count; i++) tablist.append(updateTab(tabs[i], i));
    } else if (change.kind === "tabInserted") {
      const at = change.index;
      const row = updateTab(tabs[at], at);
      tablist.insertBefore(row, tablist.children[at] ?? null);
    } else {
      tabNodes.get(change.id).remove();
      tabNodes.delete(change.id);
    }
    for (let i = 0; i < count; i++) {
      const node = tabNodes.get(tabs[i].id);
      if (node.ordinal !== i || node.selectedTab !== (i === selected)) updateTab(tabs[i], i);
      else {
        updateTabTotal(node);
        if (node.groupToggle) paintGroupToggle(node, tabs[i]);
      }
    }
  }
  if (resize) {
    tablist.classList.toggle("windowed", windowed);
    if (windowed) {
      tablist.classList.add("tiny");
      tablist.style.setProperty("--extent", tabLeft(count) + "px");
    } else tablist.style.removeProperty("--extent");
  }
  if (!edit) renderStrip(moved ? selected : -1);
  if (change && !switched && focus?.isConnected && tablist.contains(focus)) focus.focus({preventScroll:true});
  else if (focused) (tabNodes.get(switched ? active : focused) || tabNodes.get(active))?.focus({ preventScroll: true });
  // An already compact strip stays compact as it grows. Preserve the user's
  // scroll position instead of revealing an offscreen tab on a background append.
  return resize && !windowed && !room && !(append && !switched && tablist.classList.contains("tiny"));
}
function toolbarIcon(button, name) {
  if (button.currentIcon === name) return;
  button.currentIcon = name;
  button.innerHTML = name === "google" ? img("g") : icon(name);
}
function toolbarLabel(button, title) {
  if (button.title !== title) button.title = title;
  if (button.getAttribute("aria-label") !== title) button.setAttribute("aria-label", title);
}
function refresh(selection = false, change = null, toolbar = true) {
  // Apply the strip and toolbar writes together before measuring a short strip.
  // Windowed strips measure their viewport when choosing which tabs to draw.
  let measure = false;
  if (change?.kind !== "tabUpdated") measure = refreshTabs(selection, change);
  else if (!dragging) {
    const tab = change.tab, index = strip.positions ? strip.positions.get(tab.id) : change.index;
    if (index != null) {
      if (strip.positions) strip.tabs[index] = tab;
      if (tabNodes.has(tab.id)) updateTab(tab, index);
    }
  }
  if (toolbar) refreshToolbar();
  if (measure) tabSize();
  if (panel === "tabs") {
    if (selection) $("#rows").updatePrevious();
    else refreshTabSearch();
  }
  if (toolbar && panel === "readingList") $("#readingList").updateAdd();
  if (panel === "menu" && $("#percent")) {
    $("#percent").textContent = state.zoom + "%";
    const share = $('#panel [data-action="sharePage"]');
    if (share) {
      share.hidden = !!state.home;
      share.disabled = !shareSource();
    }
  }
}
// Replacing a draft in code doesn't fire the input event that clears its shortcut.
function resetSearchField(field, value = "") {
  // Refreshing an already empty Home address doesn't abandon a reserved view.
  if (!preparation?.inherited || field.value) cancelPreparation(field);
  field.value = value;
  field.shortcut = null;
}
function updateMaximizeButton() {
  const max = $("#max");
  toolbarIcon(max, state.max ? "restore" : "max");
  toolbarLabel(max, state.max ? tr("Restore") : tr("Maximize"));
}
function canRetry(tab) {
  return Number.isSafeInteger(state.retry) && state.retry > 0 && !state.home && !tab.busy &&
    !tab.sleeping && tab.id === state.active && plainWebAddress(tab.url);
}
function refreshToolbar() {
  const t = current();
  const reload = $("#reload"), back = $("#back"), forward = $("#forward"), home = $("#home");
  updateMaximizeButton();
  if (state.home && hasState && hasLibrary && homeDirty) renderHome();
  if (home.hidden !== !state.home) home.hidden = !state.home;
  document.body.classList.toggle("browsing", !state.home);
  if (back.disabled !== !state.back) back.disabled = !state.back;
  if (forward.disabled !== !state.forward) forward.disabled = !state.forward;
  const command = t.busy ? "stop" : canRetry(t) ? "retry" : "reload";
  if (reload.dataset.action !== command) reload.dataset.action = command;
  toolbarIcon(reload, t.busy ? "cross" : "reload");
  toolbarLabel(reload, t.busy ? tr("Stop") : command === "retry" ? tr("Retry") : tr("Reload (Ctrl+R)"));
  toolbarIcon($("#site"), state.home ? (searchEngine.value === "Google" ? "google" : "search") : "sliders");
  $("#site").classList.toggle("empty", state.home);
  if (priorAddress !== state.active || (!editing && !(panel === "suggest" && pop.contains(document.activeElement)))) {
    resetSearchField(addr, t.url || "");
    priorAddress = state.active;
    editing = false;
  }
  if (!state.home) {
    if (query.value) resetSearchField(query);
    if (!$("#qclear").hidden) $("#qclear").hidden = true;
  }
  updateStar();
}
function tabSize() {
  if (!strip) return;
  if (strip.windowed) {
    renderStrip(strip.selected);
    return;
  }
  const width = tablist.clientWidth;
  // Leave room for a group count, mute icon and close button on a short strip.
  const tiny = width / strip.count < (groupedTabs.size ? 162 : regularTabMinimum);
  strip.room = tiny || strip.pinned || groupedTabs.size ? null : { width, viewport:innerWidth };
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
  clearScope();
  if (panel === "pageHistory") $("#pageHistory").dismiss();
  if (bookmarkReview) {
    const {token} = bookmarkReview;
    bookmarkReview = null;
    if (token) send("cancelBookmarkImport", {token});
  }
  if (panel === "recentTabs") {
    $("#recentTabs").tabSearch = null;
    $("#recentFilter").value = "";
    $("#recentRows").replaceChildren();
  }
  if (panel === "confirmUnload") {
    tabNodes.get(+$("#panel [data-unload]").dataset.unload)?.focus({ preventScroll: true });
  }
  if (panel === "performance") $("#menu").focus({preventScroll:true});
  if (panel === "confirmMarked" || panel === "tabGroup" || panel === "bookmarkGroup") {
    const origin = +pop.querySelector("[data-origin]")?.dataset.origin;
    (tabNodes.get(origin) || tabNodes.get(state.active))?.focus({preventScroll:true});
  }
  if (panel === "find") {
    clearTimeout(findTimer);
    send("endFind", { id: findTab });
    findTab = 0;
  }
  pop.hidden = true;
  if (panel === "suggest") trimSuggestions();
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
  clearScope();
  if (bookmarkFile) bookmarkFile.superseded = true;
  if ((panel === "find" && type !== "find") || panel === "recentTabs" || panel === "pageHistory" || bookmarkReview) hide();
  if (panel === "suggest" && type !== "suggest") trimSuggestions();
  panel = type;
  pop.hidden = false;
  pop.style.width = width + "px";
  pop.style.left = left == null ? "auto" : Math.max(6, Math.min(innerWidth - width - 6, left)) + "px";
  pop.style.right = left == null ? right + "px" : "auto";
  pop.style.top = top + "px";
  if (typeof html === "function") html();
  else pop.innerHTML = html;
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
const heading = (title, recent = false, tools = "") =>
  '<h3>' + esc(title) + tools +
  (recent ? '<button class="recentLink" data-action="recentTabs" aria-haspopup="dialog">' +
    icon("history") + '<span class="ellipsis">' + esc(tr("Recently closed tabs")) + '</span></button>' : "") +
  '<button class="icon" title="' + esc(tr("Close")) + '" data-action="hide">' + icon("cross") + '</button></h3>';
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
      item("tabs", tr("Recently closed tabs"), "recentTabs", "", 'aria-haspopup="dialog"') +
      "<hr>" +
      item("external", tr("Open in Chrome"), "openChrome") +
      item("key", tr("Passwords and import"), "vault") +
      item("history", tr("History"), "history", "Ctrl+H") +
      item("download", tr("Downloads"), "downloads", "Ctrl+J") +
      item("star", tr("Bookmarks"), "stars", "Ctrl+Shift+O") +
      item("tabs", tr("Bookmark all tabs"), "bookmarkAll", "Ctrl+Shift+D", state.tabs.some(t => t.url) ? "" : "disabled") +
      item("book", tr("Reading list"), "readingList", "", 'aria-haspopup="dialog"') +
      shareItem() +
      `<hr><div class="zoom"><span>${esc(tr("Zoom"))}</span><button class="icon" data-action="out" title="${esc(tr("Zoom out"))}" ${disabled}>${icon("min")}</button><button id="percent" data-action="reset" ${disabled}>${state.zoom}%</button><button class="icon" data-action="in" title="${esc(tr("Zoom in"))}" ${disabled}>${icon("plus")}</button><button class="icon" title="${esc(tr("Full screen (F11)"))}" data-action="fullscreen" ${disabled}>${icon("full")}</button></div><hr>` +
      item("reload", tr("Reload without cache"), "reloadBypass", isMac ? "⇧⌘R" : "Ctrl+Shift+R", disabled) +
      item("search", tr("Find in page"), "find", "Ctrl+F", disabled) +
      item("print", tr("Print…"), "print", "Ctrl+P", disabled) +
      item("code", tr("Developer tools"), "devtools", "F12", disabled) +
      item("gauge", tr("Performance"), "performance", "", 'aria-haspopup="dialog"') +
      item("settings", tr("Settings"), "settings") +
      item("info", tr("About Luma"), "about") +
      "<hr>" +
      item("cross", tr("Exit"), "closeWindow", "Alt+F4"),
    { width: 344 },
  );
}
// Only canonical web links may become navigation controls, even if the
// profile was edited outside Luma. Preserve the full URL as the entry key.
function readingHost(url) {
  if (typeof url !== "string" || !/^https?:\/\//.test(url) || /[\x00-\x1f\x7f-\x9f]/.test(url) ||
      url.length > 4096 || new TextEncoder().encode(url).length > 4096) return "";
  try {
    const u = new URL(url);
    return u.href === url && !u.username && !u.password ? u.host : "";
  } catch { return ""; }
}
function readingEntries() {
  const unread = [], read = [];
  for (const entry of Array.isArray(db.reading) ? db.reading : []) {
    const host = readingHost(entry?.url);
    if (!host) continue;
    const title = typeof entry.title === "string" && entry.title || host;
    (entry.read === true ? read : unread).push({url:entry.url, title, host, read:entry.read === true});
  }
  return unread.concat(read);
}
function readingMatches(entries, term) {
  const q = term.trim().toLowerCase();
  return q ? entries.filter(e => (e.title + " " + e.url).toLowerCase().includes(q)) : entries;
}
let pendingReading = null;
function readingStatus(text, error = false) {
  const status = $("#readingStatus");
  status.setAttribute("role", error ? "alert" : "status");
  status.textContent = text;
  bounds();
}
function readingResult(m) {
  const request = pendingReading;
  if (!request) return;
  if (m.ok === true) {
    if (!Array.isArray(m.entries) || !Number.isSafeInteger(m.revision) ||
        m.revision !== request.revision + 1) return;
  } else if (m.ok !== false || typeof m.error !== "string") return;
  pendingReading = null;
  const saved = m.ok && request.revision === libraryRevision;
  if (saved) {
    db.reading = m.entries;
    libraryRevision = m.revision;
    if (scopeView?.kind === "reading") refreshSuggestions("reading");
  }
  const warning = m.ok && m.backup === false;
  const message = warning ? tr("Reading list saved. Could not update the backup.") :
    !m.ok ? m.error : saved ? request.notice : tr("Reading list changed. Try again.");
  const dialog = $("#readingList");
  if (dialog) {
    const same = dialog.request === request;
    dialog.request = null;
    dialog.reload(same ? request.focus : null);
    if (same || warning) readingStatus(message, !saved || warning);
  } else if (warning || (!panel && !m.ok)) notify(message);
}
function showReadingList(term = "") {
  const title = tr("Reading list"), search = esc(tr("Search reading list"));
  show("readingList", `<div id="readingList" role="dialog" aria-label="${esc(title)}">` +
    heading(title, false, '<span id="readingCount"></span>') +
    `<div class="readingTools"><input id="readingFilter" class="input" type="search" autocomplete="off" spellcheck="false" ` +
    `aria-label="${search}" placeholder="${esc(tr("Search"))}" aria-controls="readingRows">` +
    `<button id="readingAdd">${icon("plus")}${esc(tr("Add current tab"))}</button></div>` +
    '<p id="readingStatus" role="status"></p><p id="readingEmpty" role="status"></p>' +
    '<div id="readingRows" role="list"></div><button class="moreBookmarks" id="moreReading" aria-controls="readingRows" hidden>' +
    esc(tr("Show more")) + '</button></div>', {width:432});
  const dialog = $("#readingList"), field = $("#readingFilter"), add = $("#readingAdd");
  const rows = $("#readingRows"), more = $("#moreReading");
  field.value = term;
  let entries = [], matches = [], limit = bookmarkBatch;
  const column = button => button.hasAttribute("data-reading-mark") ? "[data-reading-mark]" :
    button.hasAttribute("data-reading-remove") ? "[data-reading-remove]" : "[data-go]";
  function position(button) {
    const row = button?.closest(".readingItem");
    if (!row) return null;
    return {index:[...rows.children].indexOf(row), url:row.querySelector("[data-go]").dataset.go, column:column(button)};
  }
  function render(append = false) {
    const start = append ? rows.childElementCount : 0;
    if (!append) {
      matches = readingMatches(entries, field.value);
      rows.replaceChildren();
    }
    const html = matches.slice(start, limit).map(({url, title, host, read}) => {
      const mark = read ? tr("Mark as unread") : tr("Mark as read");
      const action = (key, label, glyph) => `<button class="icon" data-reading-${key} ${pendingReading ? "disabled" : ""} title="${esc(label)}" aria-label="${esc(label + " · " + title)}">${icon(glyph)}</button>`;
      return `<div class="readingItem" role="listitem" data-read="${read}">` +
        `<button class="row" data-go="${esc(url)}" title="${esc(url)}" aria-label="${esc((read ? tr("Read") : tr("Unread")) + " · " + title + " · " + host)}">` +
        `<span class="ellipsis" dir="auto">${esc(title)}<small dir="ltr">${esc(host)}</small></span></button>` +
        action("mark", mark, read ? "unread" : "check") + action("remove", tr("Remove"), "bin") + "</div>";
    });
    rows.insertAdjacentHTML("beforeend", html.join(""));
    more.hidden = limit >= matches.length;
    $("#readingEmpty").textContent = matches.length ? "" : entries.length ? tr("No matches") : tr("Your reading list is empty.");
    if (append) rows.children[start]?.querySelector("[data-go]").focus();
    bounds();
  }
  dialog.updateAdd = () => {
    const tab = current(), url = tab?.url;
    const reason = tab?.busy ? tr("Loading…") :
      state.home || !readingHost(url) ? tr("This address cannot be saved to the reading list.") :
      entries.some(e => e.url === url) ? tr("This page is already on the reading list.") :
      db.reading?.length >= 500 ? tr("The reading list is full. Remove a page to add another.") : "";
    add.title = reason || tr("Add current tab");
    add.disabled = !!reason || !!pendingReading || !Number.isSafeInteger(libraryRevision) || libraryRevision < 1;
  };
  dialog.reload = fallback => {
    const focus = document.activeElement, scroll = rows.scrollTop;
    const target = position(focus) || (focus === document.body && fallback);
    entries = readingEntries();
    $("#readingCount").textContent = tr("Unread: {count}", {count:entries.filter(e => !e.read).length});
    if (pendingReading) dialog.setAttribute("aria-busy", "true");
    else dialog.removeAttribute("aria-busy");
    dialog.updateAdd();
    render();
    rows.scrollTop = scroll;
    if (target?.add) (add.disabled ? field : add).focus();
    else if (target) {
      const row = [...rows.children].find(row => row.querySelector("[data-go]").dataset.go === target.url) ||
        rows.children[Math.min(target.index, rows.childElementCount - 1)];
      (row?.querySelector(target.column) || field).focus();
    } else if ((focus === more && more.hidden) || (focus === add && add.disabled)) field.focus();
  };
  function save(button, cmd, fields, notice) {
    if (pendingReading || !button.isConnected || button.disabled || !Number.isSafeInteger(libraryRevision) || libraryRevision < 1) return;
    dialog.request = pendingReading = {revision:libraryRevision, focus:position(button) || {add:true}, notice};
    dialog.setAttribute("aria-busy", "true");
    add.disabled = true;
    for (const action of rows.querySelectorAll(".icon")) action.disabled = true;
    readingStatus(tr("Saving…"));
    send(cmd, {revision:libraryRevision, ...fields});
  }
  add.onclick = () => save(add, "readingAdd", {url:current().url}, tr("Added to reading list"));
  rows.onclick = e => {
    const button = e.target.closest("[data-reading-mark],[data-reading-remove]");
    if (!button) return;
    const {url} = position(button);
    if (button.hasAttribute("data-reading-remove"))
      return save(button, "readingRemove", {url}, tr("Removed from reading list"));
    const read = button.closest(".readingItem").dataset.read !== "true";
    save(button, "readingMark", {url, read}, read ? tr("Marked as read") : tr("Marked as unread"));
  };
  field.oninput = () => { limit = bookmarkBatch; rows.scrollTop = 0; render(); };
  more.onclick = () => { limit += bookmarkBatch; render(true); };
  dialog.onkeydown = e => {
    if (e.isComposing || e.altKey || e.metaKey || e.ctrlKey || e.shiftKey) return;
    if (e.key === "Escape") {
      e.preventDefault();
      e.stopPropagation();
      hide();
      $("#menu").focus();
      return;
    }
    if (e.target !== field && !rows.contains(e.target)) return;
    if (e.key === "Enter" && e.target === field) {
      e.preventDefault();
      rows.querySelector("[data-go]")?.click();
      return;
    }
    const down = e.key === "ArrowDown";
    if (!down && e.key !== "ArrowUp") return;
    e.preventDefault();
    const row = e.target.closest(".readingItem");
    if (down && row === rows.lastElementChild && !more.hidden) return more.click();
    const next = row ? (down ? row.nextElementSibling : row.previousElementSibling) :
      (down ? rows.firstElementChild : rows.lastElementChild);
    (next?.querySelector(column(e.target)) || field).focus();
  };
  dialog.reload();
  field.focus();
}
function shareSource() {
  const {id, url, busy, sleeping} = current();
  if (state.home || busy || sleeping || !Number.isSafeInteger(id) || id <= 0 || id !== state.active ||
      typeof url !== "string" || !/^https?:\/\/[^/?#]/i.test(url) || /^https?:\/\/[^/?#]*@/i.test(url) ||
      /[\s\\\x00-\x1f\x7f-\x9f]|%(?![\da-f]{2})/i.test(url)) return null;
  try {
    const page = new URL(url);
    if (!page.hostname || page.username || page.password) return null;
    page.search = page.hash = "";
    return {id, url, origin:page.origin, address:page.href, trimmed:/[?#]/.test(url)};
  } catch { return null; }
}
function shareItem(page = shareSource()) {
  return state.home ? "" : item("qr", tr("Share page"), "sharePage", "",
    'aria-haspopup="dialog"' + (page ? "" : " disabled"));
}
function shareCurrent(page) {
  const tab = current();
  return page && state.active === page.id && !state.home && tab.id === page.id &&
    !tab.busy && !tab.sleeping && tab.url === page.url;
}
// Never select the address bar here. It may contain an unrelated draft.
function copyPageAddress(value) {
  const field = document.createElement("textarea");
  field.className = "copyPageAddress";
  field.readOnly = true;
  field.value = value;
  document.body.append(field);
  try {
    field.focus({preventScroll:true});
    field.select();
    return document.activeElement === field && document.execCommand("copy");
  } catch { return false; }
  finally { field.remove(); }
}
function qrCanvas(size, bits) {
  const canvas = document.createElement("canvas");
  canvas.id = "pageQr";
  canvas.tabIndex = 0;
  canvas.setAttribute("role", "img");
  canvas.setAttribute("aria-label", tr("QR code for the displayed address"));
  // Paint whole modules at the display scale, including four white modules on each edge.
  const modules = size + 8, compact = innerHeight <= 520;
  const side = Math.min(compact ? 198 : 288, innerWidth - 52);
  const scale = Math.max(1, Math.floor(side * devicePixelRatio / modules));
  canvas.width = canvas.height = modules * scale;
  canvas.style.width = canvas.width / devicePixelRatio + "px";
  const ctx = canvas.getContext("2d");
  ctx.fillStyle = "#fff";
  ctx.fillRect(0, 0, canvas.width, canvas.height);
  ctx.fillStyle = "#000";
  for (let i = 0; i < bits.length; i++) {
    if (bits[i] === "1") ctx.fillRect((i % size + 4) * scale, (Math.floor(i / size) + 4) * scale, scale, scale);
  }
  return canvas;
}
let qrRequest = 0;
function sharePage(origin) {
  const source = shareSource();
  if (!source) return;
  const {id, url, address, trimmed} = source, title = tr("Share page");
  show("sharePage", '<div id="sharePage" role="dialog" aria-label="' + esc(title) + '" aria-describedby="shareReview">' +
    heading(title) + '<div id="shareBody"><div id="shareDetails">' +
    '<label for="shareAddress">' + esc(tr("Page address")) + '</label>' +
    '<textarea class="input" id="shareAddress" dir="ltr" rows="3" readonly spellcheck="false" ' +
    'aria-describedby="shareReview' + (trimmed ? ' shareTrimmed' : '') + '"></textarea>' +
    '<p id="shareTrimmed" class="note"' + (trimmed ? "" : " hidden") + '>' +
    esc(tr("The link excludes the query and fragment.")) + '</p>' +
    '<p id="shareReview">' + esc(tr("Check for private details before showing the code. Luma creates it on this device.")) + '</p>' +
    '<p id="shareStatus" role="status"></p><div class="actions">' +
    '<button id="copyShare">' + esc(tr("Copy address")) + '</button>' +
    '<button id="createQr" class="primary">' + esc(tr("Create QR code")) + '</button>' +
    '</div></div></div></div>', {width:420});
  const dialog = $("#sharePage"), field = $("#shareAddress"), status = $("#shareStatus");
  const create = $("#createQr"), copy = $("#copyShare"), close = dialog.querySelector("[data-action=hide]");
  field.value = address;
  field.focus();
  let pending = 0;
  dialog.current = () => dialog.isConnected && shareCurrent(source) && field.value === address;
  function feedback(text, error = false) {
    status.setAttribute("role", error ? "alert" : "status");
    status.textContent = text;
    pop.style.top = Math.max(8, Math.min(85, innerHeight - pop.offsetHeight - 8)) + "px";
    bounds();
  }
  const unavailable = tr("QR code unavailable for this address.");
  if (siteSize(address) > 512 || siteSize(url) > 8192) {
    create.disabled = true;
    create.setAttribute("aria-describedby", "shareStatus");
    feedback(unavailable, true);
  }
  copy.onclick = () => {
    if (!dialog.current()) return;
    const ok = copyPageAddress(address);
    feedback(ok ? tr("Address copied.") : tr("Select and copy the address."), !ok);
    if (ok) copy.focus();
    else { field.focus(); field.select(); }
  };
  create.onclick = () => {
    if (!dialog.current() || create.disabled || pending) return;
    pending = ++qrRequest;
    create.disabled = true;
    field.focus();
    feedback(tr("Loading…"));
    send("pageQr", {id, url, request:pending});
  };
  dialog.reply = m => {
    if (!dialog.current()) return hide();
    if (!pending || m.request !== pending || m.id !== id) return;
    pending = 0;
    const {size, bits} = m;
    if (m.error != null || m.address !== address || !Number.isInteger(size) || size < 21 || size > 89 ||
        size % 4 !== 1 || typeof bits !== "string" || bits.length !== size * size || /[^01]/.test(bits)) {
      create.disabled = false;
      feedback(unavailable, true);
      create.focus();
      return;
    }
    create.hidden = $("#shareReview").hidden = true;
    const canvas = qrCanvas(size, bits);
    $("#shareBody").append(canvas);
    feedback("");
    canvas.focus({preventScroll:true});
  };
  function dismiss(e) {
    e.preventDefault();
    e.stopPropagation();
    hide();
    origin.focus();
  }
  close.onclick = dismiss;
  dialog.onkeydown = e => {
    if (e.key === "Escape") return dismiss(e);
    if (e.key !== "Tab" || e.altKey || e.ctrlKey || e.metaKey) return;
    const last = $("#pageQr") || (create.disabled ? copy : create);
    if (e.target === (e.shiftKey ? close : last)) {
      e.preventDefault();
      (e.shiftKey ? last : close).focus();
    }
  };
}
// Entries belong to the native back/forward list of one live page. Only
// the signed offset in that snapshot can be used to navigate.
let pageHistoryRequest = 0;
function showPageHistory(origin) {
  const direction = origin.id, id = state.active, url = current().url;
  function eligible() {
    const tab = current();
    return state[direction] && !state.home && !tab.busy && !tab.sleeping && tab.id === id &&
      state.active === id && url && tab.url === url;
  }
  if (!Number.isSafeInteger(id) || id <= 0 || !eligible()) return;
  const request = {id, direction, requestId:++pageHistoryRequest};
  const back = direction === "back", r = origin.getBoundingClientRect();
  const title = back ? tr("Earlier pages") : tr("Later pages");
  show("pageHistory", '<div id="pageHistory" data-direction="' + direction + '">' +
    '<h3 id="pageHistoryTitle">' + esc(title) + '</h3>' +
    '<p id="pageHistoryStatus" role="status">' + esc(tr("Loading…")) + '</p>' +
    '<div id="pageHistoryRows" role="menu" aria-labelledby="pageHistoryTitle" aria-busy="true" tabindex="-1"></div>' +
    '<button id="pageHistoryAll" class="row" data-action="history">' + icon("history") +
    esc(tr("Show full history")) + '</button></div>', {left:r.left, top:r.bottom + 3, width:350});
  const menu = $("#pageHistory"), rows = $("#pageHistoryRows"), status = $("#pageHistoryStatus");
  const all = $("#pageHistoryAll");
  origin.setAttribute("aria-expanded", "true");
  let chosen = false;
  menu.current = () => menu.isConnected && eligible();
  menu.dismiss = () => {
    origin.removeAttribute("aria-expanded");
    rows.replaceChildren();
    if (!chosen) send("dismissPageHistory", request);
  };
  menu.reply = m => {
    if (m.id !== id || m.requestId !== request.requestId || m.direction !== direction ||
        !rows.hasAttribute("aria-busy") || !menu.current()) return;
    rows.removeAttribute("aria-busy");
    const items = m.items, seen = new Set();
    const valid = m.ok === true && Array.isArray(items) && items.length <= 12 && items.every(item => {
      const distance = back ? -item?.offset : item?.offset;
      if (!Number.isInteger(item?.offset) || distance < 1 || distance > 12 || seen.has(distance) ||
          typeof item.title !== "string" || typeof item.host !== "string" || !item.host.trim()) return false;
      seen.add(distance);
      return true;
    });
    if (!valid || !items.length) {
      status.textContent = !valid ? tr("Could not load page history.") :
        back ? tr("No earlier pages") : tr("No later pages");
    } else {
      status.textContent = "";
      for (const {title, host, offset} of [...items].sort((a, b) => Math.abs(a.offset) - Math.abs(b.offset))) {
        const row = document.createElement("button");
        row.className = "row";
        row.setAttribute("role", "menuitem");
        row.tabIndex = -1;
        row.dataset.historyOffset = offset;
        row.innerHTML = icon(direction) + '<span class="ellipsis" dir="auto"></span>';
        const label = row.lastElementChild;
        label.textContent = title || host;
        if (title) {
          const detail = document.createElement("small");
          detail.dir = "ltr";
          detail.textContent = host;
          label.append(detail);
        }
        row.onclick = () => {
          if (!menu.current() || !row.isConnected) return;
          chosen = true;
          hide();
          send("jumpHistory", {...request, offset});
        };
        rows.append(row);
      }
    }
    bounds();
    if (document.activeElement === rows) (rows.firstElementChild || all).focus();
  };
  menu.onkeydown = e => {
    if (e.key === "Escape") {
      e.preventDefault();
      e.stopPropagation();
      hide();
      origin.focus();
      return;
    }
    const options = [...rows.children], i = options.indexOf(document.activeElement);
    if (!options.length || !["ArrowDown", "ArrowUp", "Home", "End"].includes(e.key)) return;
    e.preventDefault();
    const last = options.length - 1;
    const next = {ArrowDown:i === last ? 0 : i + 1, ArrowUp:i <= 0 ? last : i - 1, Home:0, End:last};
    options[next[e.key]].focus();
  };
  rows.focus();
  send("pageHistory", request);
}
for (const button of [$("#back"), $("#forward")]) {
  button.setAttribute("aria-haspopup", "menu");
  button.setAttribute("aria-keyshortcuts", "Alt+ArrowDown ContextMenu Shift+F10");
  button.oncontextmenu = e => {
    e.preventDefault();
    showPageHistory(button);
  };
  button.onkeydown = e => {
    if (e.ctrlKey || e.metaKey || e.isComposing) return;
    if (e.key === "ContextMenu" || (e.key === "F10" && e.shiftKey && !e.altKey) ||
        (e.key === "ArrowDown" && e.altKey && !e.shiftKey)) {
      e.preventDefault();
      if (!e.repeat) showPageHistory(button);
    }
  };
}

// Only counters outlive the popover. Late replies cannot repopulate a
// dismissed list, even if it was reopened before the reply arrived.
let recentRequest = 0, latestRecentRevision = 0;
function requestRecentTabs(reset = false) {
  const rows = $("#recentRows");
  if (reset && rows.childElementCount) {
    if (rows.contains(document.activeElement)) $("#recentFilter").focus();
    rows.replaceChildren();
    delete rows.dataset.revision;
    $("#recentStatus").textContent = tr("Loading…");
  }
  if (!rows.hasAttribute("aria-busy")) rows.setAttribute("aria-busy", "true");
  send("recentTabs", {requestId: ++recentRequest});
}
function receiveRecentTabs({requestId, revision, urls}) {
  if (panel !== "recentTabs" || requestId !== recentRequest ||
      !Number.isSafeInteger(revision) || revision < 1 || revision < latestRecentRevision ||
      !Array.isArray(urls) || urls.length > 30) return;
  const rows = $("#recentRows");
  if (!rows.hasAttribute("aria-busy")) return;
  const hosts = [];
  for (const url of urls) {
    if (typeof url !== "string" || !/^https?:\/\//i.test(url) || /[\x00-\x1f\x7f]/.test(url)) return;
    try {
      const parsed = new URL(url);
      if (!parsed.hostname || parsed.username || parsed.password) return;
      hosts.push(parsed.host);
    } catch { return; }
  }
  latestRecentRevision = revision;
  rows.removeAttribute("aria-busy");
  if (+rows.dataset.revision === revision) return;
  if (rows.contains(document.activeElement)) $("#recentFilter").focus();
  rows.dataset.revision = revision;
  rows.innerHTML = urls.map((url, i) =>
    `<button class="row" data-recent-index="${i}" title="${esc(url)}"><b>${i + 1}</b>` +
    `<span class="ellipsis" dir="ltr">${esc(hosts[i])}<small>${esc(url)}</small></span></button>`
  ).join("");
  rows.filter(true);
}
function showRecentTabs(fromTabs) {
  const title = tr("Recently closed tabs"), search = esc(tr("Search closed tabs"));
  // Keep the original search only on the open dialog. Closed URLs and
  // filter edits never have to be sent back to the host.
  const origin = fromTabs ? {query:$("#filter").value, mode:$("#tabFilterMode").value} : null;
  const back = fromTabs ? '<button class="recentLink" data-action="tabs">' + icon("back") +
    '<span class="ellipsis">' + esc(tr("Search tabs")) + '</span></button>' : "";
  show("recentTabs", `<div id="recentTabs" role="dialog" aria-label="${esc(title)}">` + heading(title, false, back) +
    `<input class="input" id="recentFilter" type="search" autocomplete="off" spellcheck="false" ` +
    `aria-controls="recentRows" aria-label="${search}" placeholder="${search}">` +
    `<p id="recentStatus" role="status">${esc(tr("Loading…"))}</p><div id="recentRows"></div></div>`,
    fromTabs ? {top:40, left:7, width:410} : {width:410});
  const field = $("#recentFilter"), rows = $("#recentRows"), status = $("#recentStatus");
  if (origin) {
    $("#recentTabs").tabSearch = origin;
    field.value = origin.query;
  }
  // A revision replaces entire buttons. Keep normalized addresses only for
  // the lifetime of their rows, and never cache the user's search text.
  const addresses = new WeakMap();
  // Keep the first Enter target visible after a wheel scroll, even if
  // the next edit still matches every row. Avoid a layout read per key.
  let scrolled = false;
  rows.onscroll = () => { scrolled = rows.scrollTop !== 0; };
  rows.filter = (changed = false) => {
    const term = field.value.trim().toLowerCase();
    let any = false;
    for (const row of rows.children) {
      if (term && !addresses.has(row)) addresses.set(row, row.title.toLowerCase());
      const match = !term || addresses.get(row).includes(term);
      any ||= match;
      if (row.hidden === match) {
        row.hidden = !match;
        changed = true;
      }
    }
    const message = any ? "" : rows.childElementCount ? tr("No matches") :
      rows.dataset.revision ? tr("No recently closed tabs") : tr("Loading…");
    if (status.textContent !== message) {
      status.textContent = message;
      changed = true;
    }
    if (changed || scrolled) rows.scrollTop = 0;
    if (changed) bounds();
  };
  field.oninput = () => rows.filter();
  rows.onclick = e => {
    const row = e.target.closest("[data-recent-index]");
    if (!row?.isConnected || row.hidden || rows.hasAttribute("aria-busy")) return;
    const revision = +rows.dataset.revision, index = +row.dataset.recentIndex;
    if (revision !== latestRecentRevision || rows.children[index] !== row) return;
    hide();
    send("reopenRecent", {revision, index});
  };
  $("#recentTabs").onkeydown = e => {
    if (e.isComposing || e.altKey || e.metaKey || e.ctrlKey || e.shiftKey) return;
    if (e.key === "Escape") {
      e.preventDefault();
      e.stopPropagation();
      hide();
      $(fromTabs ? "#tabmenu" : "#menu").focus();
      return;
    }
    if (e.target !== field && !rows.contains(e.target)) return;
    if (e.key === "Enter" && e.target === field) {
      e.preventDefault();
      rows.querySelector("button:not([hidden])")?.click();
      return;
    }
    const page = e.key === "PageDown" || e.key === "PageUp";
    const down = e.key === "ArrowDown" || e.key === "PageDown";
    if (!page && !down && e.key !== "ArrowUp" && (e.target === field || !["Home","End"].includes(e.key))) return;
    e.preventDefault();
    const items = [...rows.children].filter(row => !row.hidden);
    const last = items.length - 1;
    let index = items.indexOf(e.target);
    if (e.target === field) index = down ? 0 : last;
    else if (e.key === "Home") index = 0;
    else if (e.key === "End") index = last;
    else if (page) {
      const step = Math.max(1, Math.floor(rows.clientHeight / e.target.offsetHeight));
      index = Math.min(last, Math.max(0, index + (down ? step : -step)));
    } else index += down ? 1 : -1;
    const next = items[index];
    (next || field).focus({preventScroll:true});
    if (next) next.scrollIntoView({block:"nearest"});
    else rows.scrollTop = 0;
  };
  field.focus();
  requestRecentTabs();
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
function historyMatches(indices) {
  const area = $("#matchingHistory"), revision = historyRevision;
  const lost = area.contains(document.activeElement);
  const confirming = area.childElementCount > 1;
  area.replaceChildren();
  if (lost) {
    $("#filter").focus({preventScroll:true});
    if (confirming) notify(tr("History changed. Review the matches and try again."));
  }
  if (!indices.length || !Number.isSafeInteger(revision) || revision <= 0) return;
  const label = tr("Delete matches ({count})", {count:indices.length});
  const button = document.createElement("button");
  button.className = "moreBookmarks";
  button.id = "deleteMatches";
  button.textContent = label;
  area.append(button);
  button.onclick = () => {
    if (!button.isConnected || revision !== historyRevision) return;
    area.innerHTML = '<p id="matchWarning">' +
      esc(tr("Remove matching addresses from history and tab recovery? Open tabs, bookmarks and site data will stay.")) +
      '</p><div class="actions"><button id="keepMatches">' + esc(tr("Cancel")) +
      '</button><button id="confirmMatches" aria-describedby="matchWarning" class="primary">' + esc(label) + '</button></div>';
    const cancel = $("#keepMatches"), confirm = $("#confirmMatches");
    cancel.onclick = () => {
      if (cancel.disabled || !cancel.isConnected) return;
      area.replaceChildren(button);
      button.focus();
      bounds();
    };
    confirm.onclick = () => {
      if (confirm.disabled || !confirm.isConnected || revision !== historyRevision) return;
      cancel.disabled = confirm.disabled = true;
      $("#filter").focus({preventScroll:true});
      send("removeHistoryMatches", {historyRevision:revision, indices});
    };
    cancel.focus();
    bounds();
  };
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
// Filter the complete snapshot. Only create rows as the user opens a site
// or asks for another batch. Deletion always uses the original entry order.
const historyBatch = 32;
function showHistory(old) {
  show("history", heading(tr("History"), true) +
    `<input class="input" id="filter" placeholder="${esc(tr("Search"))}" value="${esc(old)}" aria-label="${esc(tr("Search"))}" aria-controls="rows">` +
    historyFilters() +
    `<div class="historyView"><button id="groupHistory" aria-pressed="false" aria-controls="rows">${icon("globe")}${esc(tr("Group by site"))}</button>` +
    `<select id="historyOrder" aria-label="${esc(tr("Sort sites"))}" aria-controls="rows" hidden>
      <option value="recent">${esc(tr("Newest first"))}</option>
      <option value="pages">${esc(tr("Most pages"))}</option>
    </select>` +
    '<span id="historyCount" role="status"></span></div><div id="matchingHistory"></div><div id="rows"></div>' +
    '<div class="historyPages"><button class="moreBookmarks" id="moreHistory" aria-controls="rows" hidden></button>' +
    '<button class="moreBookmarks" id="allHistory" aria-controls="rows" hidden></button></div>' +
    '<div id="historyTools" hidden><hr>' + item("bin", tr("Clear history"), "clear") + "</div>", {width:416});
  const field = $("#filter"), rows = $("#rows"), more = $("#moreHistory");
  const site = $("#historyHost"), range = $("#historyRange"), toggle = $("#groupHistory");
  const all = $("#allHistory"), order = $("#historyOrder");
  const date = new Intl.DateTimeFormat(locale, {day:"numeric", month:"short"});
  const clock = icon("history"), cross = icon("cross"), remove = esc(tr("Remove"));
  let entries, hosts, words, items, grouped = false;
  function row(link, host) {
    const url = esc(link.url);
    const time = Number.isFinite(link.time) && Math.abs(link.time) < 8.64e12 ? date.format(link.time * 1000) + " · " : "";
    return `<div class="row" role="button" tabindex="0" data-go="${url}" title="${url}">${clock}` +
      `<span class="ellipsis">${esc(link.title)}<small>${esc(time + host)}</small></span>` +
      `<button class="icon" title="${remove}" data-remove="forget" data-target="${url}" data-index="-1">${cross}</button></div>`;
  }
  function group({host, indices}, limit, before) {
    const details = document.createElement("details");
    // A new visit shifts every old index, even for untouched sites. A later
    // expansion or Show more must always read this site's original links.
    details.visits = indices.map(i => entries[i]);
    details.innerHTML = `<summary data-history-host="${esc(host)}" tabindex="0"><span class="ellipsis">${esc(host || tr("Unknown site"))}</span>` +
      `<span class="siteCount">${indices.length}</span></summary>`;
    let visible = 0;
    function expand() {
      if (visible || !details.isConnected) return;
      const body = document.createElement("div"), next = document.createElement("button");
      next.className = "moreBookmarks moreHistorySite";
      next.textContent = tr("Show more visits");
      details.append(body, next);
      function add(amount) {
        const previous = body.lastElementChild;
        const batch = details.visits.slice(visible, visible + amount);
        body.insertAdjacentHTML("beforeend", batch.map(link => row(link, host)).join(""));
        visible += batch.length;
        next.hidden = visible === indices.length;
        // Restoring several expanded sites only needs one layout in append().
        if (previous || !limit) {
          previous?.nextElementSibling?.focus();
          bounds();
        }
      }
      next.onclick = () => add(historyBatch);
      add(limit || historyBatch);
    }
    details.ontoggle = () => { if (details.open) expand(); };
    rows.insertBefore(details, before);
    if (limit) {
      details.open = true;
      expand();
    }
  }
  function retainSites(batch) {
    // historyPush retains untouched visit objects. Full snapshots, changed
    // groups and sites outside this batch must discard their old controls.
    const sites = new Map(batch.map(item => [item.host, item.indices]));
    const kept = new Map();
    for (const details of [...rows.children]) {
      const host = details.firstElementChild?.dataset.historyHost;
      const indices = sites.get(host);
      if (indices && indices.length === details.visits.length &&
          indices.every((i, j) => entries[i] === details.visits[j])) kept.set(host, details);
      else details.remove();
    }
    return kept;
  }
  function append(amount, opened = new Map(), refresh = false) {
    const previous = refresh ? null : rows.lastElementChild;
    const start = refresh ? 0 : rows.childElementCount;
    const batch = items.slice(start, start + amount);
    if (grouped) {
      const kept = refresh && retainSites(batch);
      for (const [i, item] of batch.entries()) {
        const node = kept && kept.get(item.host);
        const next = rows.children[start + i] || null;
        if (!node) group(item, opened.get(item.host), next);
        else if (node !== next) rows.insertBefore(node, next);
      }
    } else {
      rows.insertAdjacentHTML("beforeend", batch.map(i => row(entries[i], hosts[i])).join(""));
    }
    const shown = start + batch.length;
    more.hidden = shown === items.length;
    all.hidden = shown + historyBatch >= items.length;
    const label = grouped ? tr("Sites · {shown} of {total}", {shown, total:items.length}) :
      tr("Visits · {shown} of {total}", {shown, total:items.length});
    $("#historyCount").textContent = label;
    const next = previous?.nextElementSibling;
    (grouped ? next?.firstElementChild : next)?.focus();
    bounds();
  }
  function fill(live = false) {
    const q = field.value.trim().toLowerCase(), host = site.value, days = Number(range.value);
    const filtered = q || host || days, dates = days && historyDates(days);
    site.title = host || tr("All sites");
    $("#historyTools [data-action=clear] span").textContent = filtered ? tr("Clear all history") : tr("Clear history");
    const matches = [], groups = new Map();
    for (let i = 0; i < entries.length; i++) {
      const l = entries[i];
      if (host && hosts[i] !== host) continue;
      if (dates && !(l.time >= dates[0] && l.time < dates[1])) continue;
      if (q) {
        words[i] ??= [l.title, l.url].join(" ").toLowerCase();
        if (!words[i].includes(q)) continue;
      }
      matches.push(i);
      if (grouped) {
        if (!groups.has(hosts[i])) groups.set(hosts[i], {host:hosts[i], indices:[]});
        groups.get(hosts[i]).indices.push(i);
      }
    }
    items = grouped ? [...groups.values()] : matches;
    // Rank the full set of matching sites. Stable ties and each site's links
    // follow the original visit order. Deletion still uses unsorted indices.
    if (grouped && order.value === "pages") items.sort((a, b) => b.indices.length - a.indices.length);
    historyMatches(filtered ? matches : []);
    const focus = document.activeElement, active = focus?.closest("#rows [data-go]");
    const focusedSite = focus?.closest("#rows details")?.firstElementChild.dataset.historyHost;
    const opened = new Map();
    let limit = historyBatch;
    if (live) {
      limit = Math.max(limit, rows.childElementCount);
      for (const details of rows.querySelectorAll("details[open]")) {
        const name = details.firstElementChild.dataset.historyHost;
        opened.set(name, Math.max(historyBatch, details.querySelectorAll("[data-go]").length));
      }
      // A new visit can push the focused link just past a batch boundary.
      if (grouped && (focusedSite != null || opened.size)) {
        for (let i = limit; i < items.length; i++) {
          if (items[i].host === focusedSite || opened.has(items[i].host)) limit = i + 1;
        }
      }
      if (active) {
        const ids = grouped ? groups.get(focusedSite)?.indices || [] : matches;
        const needed = ids.findIndex(i => entries[i].url === active.dataset.go) + 1;
        if (grouped) opened.set(focusedSite, Math.max(needed, opened.get(focusedSite) || 0));
        else limit = Math.max(limit, needed);
      }
    } else pop.scrollTop = 0;
    const reuse = live && grouped;
    if (!reuse) rows.replaceChildren();
    more.textContent = grouped ? tr("Show more sites") : tr("Show more visits");
    all.textContent = grouped ? tr("Show all sites") : tr("Show all visits");
    append(limit, opened, reuse);
    if (!items.length) {
      rows.innerHTML = `<p>${esc(filtered ? tr("No matches") : tr("No browsing history yet"))}</p>`;
      bounds();
    }
    if (live && (active || focusedSite != null || (focus === more && more.hidden) || (focus === all && all.hidden))) {
      let target;
      if (active) {
        const link = $$("#rows [data-go]").find(el => el.dataset.go === active.dataset.go);
        target = active === focus ? link : link?.querySelector("[data-remove]");
      } else if (focusedSite != null) {
        const title = $$("#rows summary").find(s => s.dataset.historyHost === focusedSite);
        const next = title?.parentNode.querySelector(".moreHistorySite");
        target = focus.tagName === "SUMMARY" || !next || next.hidden ? title : next;
      }
      (target || field).focus({preventScroll:true});
    }
  }
  field.oninput = range.onchange = order.onchange = () => fill();
  site.onchange = () => { historySites(site, hosts); fill(); };
  toggle.onclick = () => {
    grouped = !grouped;
    order.hidden = !grouped;
    toggle.setAttribute("aria-pressed", String(grouped));
    fill();
  };
  more.onclick = () => append(historyBatch);
  all.onclick = () => append(items.length);
  field.onkeydown = rows.onkeydown = e => {
    if (e.isComposing || e.ctrlKey || e.altKey || e.metaKey || e.shiftKey || e.target.matches("[data-remove]")) return;
    const group = e.target.closest("details");
    if (group && (e.key === "ArrowLeft" || e.key === "ArrowRight")) {
      e.preventDefault();
      if (e.target === group.firstElementChild) group.open = e.key === "ArrowRight";
      else if (e.key === "ArrowLeft") group.firstElementChild.focus();
      return;
    }
    if (e.key !== "ArrowDown" && e.key !== "ArrowUp") return;
    e.preventDefault();
    const down = e.key === "ArrowDown";
    // Collapsed sites can retain their previously loaded rows.
    const visible = [...rows.querySelectorAll(grouped ?
      "summary, details[open] [data-go], details[open] .moreHistorySite:not([hidden])" : "[data-go]")];
    const i = e.target === field ? (down ? 0 : visible.length - 1) :
      visible.indexOf(e.target) + (down ? 1 : -1);
    if (down && i === visible.length && !more.hidden) return more.click();
    (visible[i] || field).focus();
  };
  rows.reload = () => {
    const scroll = pop.scrollTop;
    entries = db.history;
    hosts = entries.map(l => exactHost(l.url));
    words = [];
    historySites(site, hosts);
    $("#historyTools").hidden = !entries.length;
    fill(true);
    pop.scrollTop = scroll;
  };
  rows.reload();
  field.focus();
}
function refreshHistory() {
  $("#rows").reload();
}
function refreshTabSearch() {
  // Reuse the input so native state events cannot interrupt typing or composition.
  const focus = document.activeElement, row = focus?.closest("#rows .tabChoice");
  const scroll = pop.scrollTop, id = row?.querySelector("[data-select]").dataset.select;
  const index = row && [...row.parentNode.children].indexOf(row);
  if ($("#rows").reload()) {
    // The last member disappeared. Do not transfer a focused Close button
    // to an unrelated tab in the unfiltered list.
    pop.scrollTop = 0;
    if (row || focus === $("#moreTabs") || focus?.closest("#tabGroupNav")) $("#filter").focus();
    return;
  }
  if (row || (focus === $("#moreTabs") && focus.hidden)) {
    const items = $$("#rows .tabChoice");
    const target = items.find(item => item.querySelector("[data-select]").dataset.select === id) ||
      items[Math.min(index ?? items.length, items.length - 1)];
    const control = target?.querySelector(focus.hasAttribute("data-close") ? "[data-close]" : "[data-select]");
    (control || $("#filter")).focus({ preventScroll: true });
  }
  pop.scrollTop = scroll;
}
function tabSearchKeys(field, rows, more, cycleGroup) {
  field.onkeydown = rows.onkeydown = more.onkeydown = (e) => {
    if (e.isComposing || e.keyCode === 229 || e.shiftKey) return;
    if (e.ctrlKey || e.metaKey) {
      if (e.target === field && e.key === "Enter" && !e.altKey && !e.repeat &&
          e.metaKey === isMac && e.ctrlKey !== isMac && rows.previousTab) {
        e.preventDefault();
        rows.previousTab.click();
      }
      return;
    }
    if (e.altKey) {
      if ((e.key === "ArrowUp" || e.key === "ArrowDown") && cycleGroup(e.key === "ArrowUp" ? -1 : 1)) {
        e.preventDefault();
        field.focus({preventScroll:true});
      }
      return;
    }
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
// Choose the copy to keep before applying the search. A title match on
// the only stable copy should never select it for a bulk action.
function markExtraCopies(duplicates, matchesQuery) {
  if (!duplicates || dragging) return;
  const keep = new Map();
  for (const tab of state.tabs) {
    const {id, url} = tab;
    if (!duplicates.has(url) || tab.busy || groupedTabs.has(id)) continue;
    const old = keep.get(url);
    if (old === null) continue;
    if (!old && !plainWebAddress(url)) {
      keep.set(url, null);
    } else if (!old || id === state.active || tab.pinned ||
               (old.sleeping && !tab.sleeping && old.id !== state.active && !old.pinned)) {
      keep.set(url, tab);
    }
  }
  const extras = [];
  for (const [index, tab] of state.tabs.entries()) {
    const saved = keep.get(tab.url);
    if (saved && saved !== tab && tab.id !== state.active && !tab.pinned &&
        !tab.busy && !groupedTabs.has(tab.id) && matchesQuery(index)) extras.push(tab.id);
  }
  if (!extras.length) return notify(tr("No extra copies to mark"));
  hide();
  markedTabs.clear();
  for (const id of extras) markedTabs.add(id);
  markAnchor = extras[0];
  if (strip.windowed) renderStrip(tabIndex(markAnchor, strip.tabs));
  drawMarks();
  const node = tabNodes.get(markAnchor);
  node?.scrollIntoView({block:"nearest", inline:"nearest"});
  node?.focus({preventScroll:true});
}
function showTabSearch(filter, previousMode = "all") {
  const title = tr("Search tabs");
  const option = (value, label) => `<option value="${value}">${esc(label)}</option>`;
  const groups = () => [...tabGroups.values()].map(g => option("group:" + g.id, g.name)).join("");
  const groupButton = (id, label, key, glyph) =>
    `<button class="icon" id="${id}" aria-label="${esc(label)}" aria-controls="tabFilterMode rows" ` +
    `aria-keyshortcuts="Alt+Arrow${key}" title="${esc(label)} (${isMac ? "⌥" : "Alt+"}${key === "Up" ? "↑" : "↓"})">${icon(glyph)}</button>`;
  let groupCount = tabGroups.size, group, indices;
  show("tabs", heading(title, true) +
    `<div class="tabFilters"><input class="input" id="filter" placeholder="${esc(tr("Search"))}" value="${esc(filter)}" aria-label="${esc(title)}" aria-controls="rows">` +
    `<select id="tabFilterMode" aria-label="${esc(tr("Filter tabs"))}" aria-controls="rows">` +
    option("all", tr("All tabs")) + option("duplicates", tr("Duplicates")) +
    option("pinned", tr("Pinned")) + option("sleeping", tr("Sleeping")) +
    (groupCount ? `<optgroup label="${esc(tr("Tab groups"))}">${groups()}</optgroup>` : "") +
    '</select></div>' +
    (groupCount ? '<div id="tabGroupNav" hidden><div role="status"><span class="ellipsis" id="tabGroupLabel" dir="auto"></span>' +
      '<span id="tabGroupCount"></span></div>' +
      groupButton("prevTabGroup", tr("Previous group"), "Up", "up") +
      groupButton("nextTabGroup", tr("Next group"), "Down", "down") + '</div>' : "") +
    `<button id="markDuplicates" class="moreBookmarks" hidden title="${esc(tr("Keep active and pinned tabs or the first loaded copy. Skip groups and loading tabs."))}">` +
    esc(tr("Mark extra copies")) + "</button>" +
    `<div id="rows"></div><button class="moreBookmarks" id="moreTabs" aria-controls="rows" hidden>${esc(tr("Show more tabs"))}</button>`,
    {top:40, left:7, width:370});
  const field = $("#filter"), mode = $("#tabFilterMode"), rows = $("#rows"), more = $("#moreTabs");
  // The selected group may have disappeared while viewing closed tabs.
  if (previousMode !== "all") {
    mode.value = previousMode;
    if (mode.selectedIndex < 0) mode.value = "all";
  }
  // Keep the shortcut outside the results. Plain Enter and arrow keys
  // still visit rows in strip order, including members of collapsed groups.
  function previousTarget() {
    if (!previousTabId || previousTabId === state.active || awaitingTabList ||
        mode.value !== "all" || field.value) return;
    const tab = state.tabs[tabIndex(previousTabId)];
    if (tab?.id === previousTabId) return tab;
  }
  rows.updatePrevious = () => {
    const target = previousTarget();
    let button = rows.previousTab;
    if (button && button.tabId !== target?.id) {
      if (document.activeElement === button) field.focus({preventScroll:true});
      button.remove();
      button = rows.previousTab = null;
    }
    if (!target) return;
    const label = tr("Previous tab"), keys = isMac ? "⌘↵" : "Ctrl+Enter";
    if (!button) {
      button = rows.previousTab = document.createElement("button");
      button.id = "previousTab";
      button.className = "row";
      button.tabId = target.id;
      button.setAttribute("aria-keyshortcuts", isMac ? "Meta+Enter" : "Control+Enter");
      button.innerHTML = icon("back") + esc(label) + '<bdi class="ellipsis"></bdi><kbd>' + keys + '</kbd>';
      button.onclick = () => {
        if (!button.isConnected || panel !== "tabs" || previousTarget()?.id !== button.tabId) return;
        hide();
        send("select", {id:button.tabId});
      };
      rows.before(button);
    }
    const title = target.title || urlHost(target.url) || tr("New tab");
    const name = button.querySelector("bdi");
    if (name.textContent !== title) name.textContent = title;
    const hint = target.sleeping ? tr(" · Loads when selected") : "";
    toolbarLabel(button, label + " · " + title + hint + " (" + keys + ")");
  };
  const nav = groupCount ? $("#tabGroupNav") : null;
  function syncGroup() {
    const value = mode.value, grouped = value.startsWith("group:");
    group = grouped ? tabGroups.get(Number(value.slice(6))) : null;
    // While this popup is open, groups can only disappear through pin/close.
    if (groupCount !== tabGroups.size) {
      groupCount = tabGroups.size;
      if (groupCount) mode.querySelector("optgroup").innerHTML = groups();
      else mode.querySelector("optgroup").remove();
      mode.value = grouped && !group ? "all" : value;
    }
    nav.hidden = !group;
    if (!group) {
      if (nav.dataset.groupColor) {
        delete nav.dataset.groupColor;
        $("#tabGroupLabel").title = $("#tabGroupLabel").textContent = $("#tabGroupCount").textContent = "";
      }
      return grouped;
    }
    nav.dataset.groupColor = group.color;
    const label = $("#tabGroupLabel"), count = $("#tabGroupCount");
    if (label.textContent !== group.name) label.title = label.textContent = group.name;
    const text = tr("Tabs: {count}", {count:group.members.size});
    if (count.textContent !== text) count.textContent = text;
    if (groupCount < 2 && nav.contains(document.activeElement)) field.focus({preventScroll:true});
    $("#prevTabGroup").hidden = $("#nextTabGroup").hidden = groupCount < 2;
    // A small group can span thousands of tabs. Use the live strip index
    // for sparse groups, and keep the bounded sequential scan for large ones.
    indices = tabPositions && group.members.size <= bookmarkBatch
      ? [...group.members].map(id => tabPositions.get(id)).sort((a, b) => a - b) : null;
    return false;
  }
  function cycleGroup(step) {
    if (!group || groupCount < 2 || !mode.isConnected) return false;
    const start = mode.options.length - groupCount;
    mode.selectedIndex = start + (mode.selectedIndex - start + step + groupCount) % groupCount;
    mode.onchange();
    return true;
  }
  if (nav) for (const [button, step] of [[$("#prevTabGroup"), -1], [$("#nextTabGroup"), 1]]) {
    button.onclick = () => { if (cycleGroup(step)) button.focus({preventScroll:true}); };
  }
  // The panel owns this cache. Metadata updates replace a row object, so the
  // old text can be collected without re-folding unchanged titles and URLs.
  const words = new WeakMap();
  let query = "", cursor = 0, matches = [], visible, duplicates;
  const mark = $("#markDuplicates");
  mark.onclick = () => {
    if (!mark.isConnected || mode.value !== "duplicates" || query !== field.value.toLowerCase()) return;
    markExtraCopies(duplicates, matchesQuery);
  };
  function matchesQuery(index) {
    if (!query) return true;
    const tab = state.tabs[index];
    if (!words.has(tab)) words.set(tab, [tab.title, tab.url, ""].join(" ").toLowerCase());
    return words.get(tab).includes(query);
  }
  function fill(limit, append = false) {
    const tabs = state.tabs, kind = mode.value, previous = query;
    rows.updatePrevious();
    query = field.value.toLowerCase();
    // A longer query can only narrow the scanned prefix. Resume at the first
    // untested row and stop after one extra hit to decide whether to show More.
    if (!query.startsWith(previous)) {
      cursor = 0;
      matches = [];
    } else if (previous !== query) matches = matches.filter(matchesQuery);
    if (mark.hidden !== (kind !== "duplicates")) mark.hidden = kind !== "duplicates";
    if (kind === "duplicates" && !duplicates) {
      const seen = new Set();
      duplicates = new Set();
      for (const {url} of tabs) {
        if (!/^https?:\/\/[^/?#\s]/i.test(url) || duplicates.has(url)) continue;
        if (!seen.has(url)) seen.add(url);
        else if (exactHost(url)) duplicates.add(url);
      }
    }
    const length = indices ? indices.length : tabs.length;
    while (cursor < length && matches.length <= limit) {
      const index = indices ? indices[cursor] : cursor, tab = tabs[index];
      cursor++;
      if (group && !group.members.has(tab.id) || kind === "duplicates" && !duplicates.has(tab.url) ||
          kind === "pinned" && !tab.pinned || kind === "sleeping" && !tab.sleeping) continue;
      if (matchesQuery(index)) matches.push(index);
    }
    rows.dataset.limit = limit;
    more.hidden = matches.length <= limit;
    const next = matches.slice(0, limit);
    if (visible && next.length === visible.length && next.every((i, j) => visible[j] === i)) return;
    // Narrowing a query keeps matching rows in strip order. Leave those
    // controls in place and append only matches beyond the previous page.
    let start = 0;
    if (append) {
      start = visible.length;
    } else if (visible?.length && query.startsWith(previous)) {
      const children = rows.children;
      for (const index of visible) {
        if (index === next[start]) start++;
        else children[start].remove();
      }
    } else {
      rows.replaceChildren();
    }
    visible = next;
    const html = [];
    for (let i = start; i < next.length; i++) {
      const tab = tabs[next[i]], close = esc(tr("Close tab") + " · " + tab.title);
      html.push(`<div class="tabChoice">` +
        `<button class="row" data-select="${esc(tab.id)}" title="${esc(tab.url)}">` +
        `${favicon(tab)}<span class="ellipsis">${esc(tab.title)}<small>${esc(urlHost(tab.url))}</small></span></button>` +
        `<button class="icon" data-close="${esc(tab.id)}" title="${close}" aria-label="${close}">${icon("cross")}</button></div>`);
    }
    if (!next.length) html.push(`<p role="status">${esc(tr("No matches"))}</p>`);
    rows.insertAdjacentHTML("beforeend", html.join(""));
    if (append) rows.children[start].querySelector("[data-select]").focus();
    bounds();
  }
  rows.reload = () => {
    cursor = 0;
    matches = [];
    visible = duplicates = null;
    indices = null;
    const expired = nav && syncGroup();
    if (expired) rows.dataset.limit = bookmarkBatch;
    fill(Number(rows.dataset.limit) || bookmarkBatch);
    return expired;
  };
  field.oninput = () => { pop.scrollTop = 0; fill(bookmarkBatch); };
  mode.onchange = () => {
    pop.scrollTop = 0;
    rows.dataset.limit = bookmarkBatch;
    rows.reload();
  };
  more.onclick = () => fill(Number(rows.dataset.limit) + bookmarkBatch, true);
  tabSearchKeys(field, rows, more, cycleGroup);
  if (nav) nav.onkeydown = e => { if (e.altKey) field.onkeydown(e); };
  rows.reload();
  field.focus();
}
function list(which, filter = "") {
  const old = panel === which ? $("#filter")?.value || "" : filter;
  if (which === "history") return showHistory(old);
  if (which === "tabs") return showTabSearch(old);
  const a = db.stars;
  const files = '<span class="bookmarkFiles">' +
    '<button id="importBookmarks" aria-haspopup="dialog" title="' + esc(tr("Import bookmarks from Chrome or Netscape HTML")) + '">' +
      esc(tr("Import HTML")) + '</button>' +
    '<button id="exportBookmarks" aria-haspopup="dialog" title="' + esc(tr("Export all bookmarks to a new HTML file")) + '"' +
      (a.length ? "" : " disabled") + '>' + esc(tr("Export HTML")) + '</button></span>';
  const tools = '<div class="bookmarkTools">' +
    '<button data-action="addBookmark">' + icon("plus") + esc(tr("Add bookmark")) + '</button>' +
    '<button data-action="bookmarkAll">' + esc(tr("Bookmark all tabs")) + '</button>' +
    (a.some(l => l.folders?.length && folderName(l.folders[0])) ? '<button id="chooseFolder" data-action="chooseFolder" aria-haspopup="dialog" title="' +
      esc(tr("Manage folders")) + '">' +
      folderMark + esc(tr("Folders")) + '</button>' : "") + '</div>';
  show(
    "stars",
    heading(tr("Bookmarks"), false, files) + tools +
      `<input class="input" id="filter" placeholder="${esc(tr("Search"))}" value="${esc(old)}" aria-label="${esc(tr("Search"))}" aria-controls="rows">` +
      '<div id="rows"></div>' +
      '<button class="moreBookmarks" id="moreBookmarks" hidden>' + esc(tr("Show more bookmarks")) + '</button>',
    { width: 434 },
  );
  const field = $("#filter"), rows = $("#rows"), more = $("#moreBookmarks");
  $("#importBookmarks").onclick = () => {
    if (field.isConnected && !bookmarkFile)
      requestBookmarkFile({action:"import", filter:field.value}, "chooseBookmarkFile");
  };
  $("#exportBookmarks").onclick = () => {
    if (field.isConnected && !bookmarkFile && db.stars.length)
      reviewBookmarks({action:"export", filter:field.value, count:db.stars.length});
  };
  // Keep the original library index. A search can return several entries with the same URL.
  let cursor = 0;
  function fill(append = false) {
    const q = field.value.toLowerCase();
    if (!append) {
      rows.replaceChildren();
      cursor = 0;
    }
    const previous = rows.lastElementChild;
    const html = [];
    for (; cursor < a.length; cursor++) {
      const l = a[cursor];
      if (q && ![l.title, l.url, pathOf(l)].join(" ").toLowerCase().includes(q)) continue;
      if (html.length === bookmarkBatch) break;
      const id = `data-go="${esc(l.url)}"`;
      const remove = `data-remove="unstar" data-target="${esc(l.url)}" data-index="${cursor}"`;
      const edit = `<button class="icon" title="${esc(tr("Edit bookmark"))}" data-action="editBookmark" data-onid="${cursor}">${icon("edit")}</button>`;
      html.push(`<div class="row" role="button" tabindex="0" ${id} title="${esc(l.url)}">${icon("star")}<span class="ellipsis">${esc(l.title)}<small>${esc(pathOf(l))} · ${esc(urlHost(l.url))}</small></span>${edit}<button class="icon" title="${esc(tr("Remove"))}" ${remove}>${icon("cross")}</button></div>`);
    }
    more.hidden = cursor >= a.length;
    if (!append && !html.length)
      html.push(`<p>${esc(q ? tr("No matches") : tr("Press Ctrl+D to bookmark a page."))}</p>`);
    rows.insertAdjacentHTML("beforeend", html.join(""));
    if (append) previous?.nextElementSibling?.focus();
    bounds();
  }
  field.oninput = () => fill();
  more.onclick = () => fill(true);
  fill();
  field.focus();
}
// Only one native file request can be in flight. The chooser owns the path.
let bookmarkFile = null, bookmarkReview = null, lastImportToken = 0;
function requestBookmarkFile(request, cmd) {
  bookmarkReview = null;
  hide();
  bookmarkFile = {...request, cmd, active:state.active};
  send(cmd, request.token ? {token:request.token} : {});
}
function returnToBookmarks(request, message = "", error = false) {
  list("stars", request.filter);
  if (message) {
    const status = document.createElement("p");
    status.id = "bookmarkMessage";
    status.setAttribute("role", error ? "alert" : "status");
    pop.querySelector(".bookmarkTools").before(status);
    status.textContent = message;
    bounds();
  }
  $(request.action === "import" || !db.stars.length ? "#importBookmarks" : "#exportBookmarks").focus({preventScroll:true});
}
function reviewBookmarks(request) {
  const importing = request.action === "import", count = request.count;
  const description = importing
    ? tr("Luma keeps your bookmarks and the imported folder layout. Unsafe links and exact duplicates are skipped.")
    : tr("Choose a new .html file. All bookmark titles, addresses and folders will be saved as plain text. Existing files stay untouched.");
  const stat = (label, value) => '<span>' + esc(tr(label)) + '<b>' + value + '</b></span>';
  show("bookmarkReview",
    '<div id="bookmarkReview" role="dialog" aria-labelledby="reviewTitle" aria-describedby="reviewCounts reviewDetails">' +
    '<h3 id="reviewTitle">' + esc(tr(importing ? "Import bookmarks" : "Export bookmarks")) + '</h3>' +
    '<div id="reviewCounts">' + stat(importing ? "New bookmarks" : "All bookmarks", count) +
      (importing ? stat("Skipped", request.skipped) : "") + '</div>' +
    '<p id="reviewDetails">' + (count ? "" : '<strong>' + esc(tr("No new bookmarks in this file.")) + '</strong> ') +
      esc(description) + '</p><div class="actions">' +
    '<button id="reviewCancel">' + esc(tr(count ? "Cancel" : "Back to bookmarks")) + '</button>' +
    (count ? '<button id="reviewConfirm" class="primary">' + esc(tr(importing ? "Import" : "Choose new file…")) + '</button>' : "") +
    '</div></div>', {width:414, top:56});
  bookmarkReview = request;
  request.revision = libraryRevision;
  const cancel = $("#reviewCancel"), confirm = $("#reviewConfirm");
  cancel.focus();
  cancel.onclick = () => {
    if (bookmarkReview === request) returnToBookmarks(request);
  };
  if (confirm) confirm.onclick = () => {
    if (bookmarkReview === request)
      requestBookmarkFile(request, importing ? "confirmBookmarkImport" : "exportBookmarkFile");
  };
}
function receiveBookmarkFile(m) {
  const request = bookmarkFile;
  if (!request) return;
  const preview = m.kind === "bookmarkPreview";
  if (preview) {
    if (request.cmd !== "chooseBookmarkFile" || !Number.isSafeInteger(m.token) || m.token <= lastImportToken ||
        !Number.isSafeInteger(m.count) || m.count < 0 || !Number.isSafeInteger(m.skipped) || m.skipped < 0) return;
    lastImportToken = m.token;
  } else {
    if (request.action !== m.action) return;
    if (m.ok === true) {
      if (request.cmd === "chooseBookmarkFile" || !Number.isSafeInteger(m.count) || m.count < 0) return;
    } else if (!m.cancelled && (m.ok !== false || typeof m.error !== "string")) return;
  }
  bookmarkFile = null;
  if (request.superseded || state.active !== request.active) {
    if (preview) send("cancelBookmarkImport", {token:m.token});
    else if (!m.cancelled && !m.ok) notify(tr(m.error));
    else if (m.ok && m.action === "import" && m.backup === false)
      notify(tr("Bookmarks saved. Could not update the backup."));
    return;
  }
  if (preview) return reviewBookmarks({...request, token:m.token, count:m.count, skipped:m.skipped});
  if (m.cancelled) return returnToBookmarks(request);
  if (!m.ok) return returnToBookmarks(request, tr(m.error), true);
  if (m.action === "import") request.filter = "";
  const warning = m.action === "import" && m.backup === false;
  const result = tr(m.action === "import" ? "Bookmarks imported: {count}" : "Bookmarks exported: {count}", {count:m.count});
  returnToBookmarks(request, result + (warning ? " " + tr("Bookmarks saved. Could not update the backup.") : ""), warning);
}
// Match the native Unicode whitespace test, without trimming actual names.
function folderName(name) {
  return /\P{White_Space}/u.test(name);
}
// Only build the tree when a picker opens. Keep counts and sibling names off
// the plain folder objects sent to the host, including for imported paths.
let folderCache;
function folderIndex() {
  const stars = db.stars;
  if (folderCache && folderCache.stars === stars && folderCache.revision === libraryRevision) return folderCache;
  const roots = new Map(), folders = [], choices = [];
  for (const link of stars) {
    const group = link.group || "bookmark_bar", path = link.folders || [];
    let parent = roots.get(group);
    if (!parent) {
      parent = {visible:true};
      roots.set(group, parent);
      if (group !== "bookmark_bar") folders.push({group, folders:[]});
    }
    for (let i = 0; i < path.length; i++) {
      const name = path[i], children = parent.children ??= new Map();
      let node = children.get(name);
      if (!node) {
        const folder = {group, folders:path.slice(0, i + 1)};
        folders.push(folder);
        node = {folder, count:0, visible:parent.visible && folderName(name)};
        children.set(name, node);
        if (node.visible) {
          if (parent.last) {
            node.up = parent.last.folder.folders[i];
            parent.last.down = name;
          }
          parent.last = node;
          node.index = choices.length;
          choices.push(node);
        }
      }
      node.count++;
      parent = node;
    }
  }
  return folderCache = {stars, revision:libraryRevision, roots, folders, choices};
}
function bookmarkFolders() {
  return folderIndex().folders;
}
function chooseFolder(move, backup) {
  const {revision, roots, choices} = folderIndex();
  const message = backup === false ? tr("Bookmarks saved. Could not update the backup.") : tr("Folder moved");
  if (!choices.length) {
    if (move) { hide(); notify(message); }
    return;
  }
  const title = tr("Manage folders");
  const arrow = (id, direction, label) =>
    `<button type="button" class="icon" id="${id}" aria-controls="folderChoice" title="${esc(label)}" aria-label="${esc(label)}">${icon(direction)}</button>`;
  show("folderChoice", `<div role="dialog" aria-label="${esc(title)}">` + heading(title) +
    `<form id="bookmarkForm"><label for="folderChoice">${esc(tr("Folder"))}</label>` +
    `<div class="folderOrder"><select id="folderChoice" aria-describedby="bookmarkError">` +
    choices.map(({folder}, i) => `<option value="${i}">${esc(pathOf(folder))}</option>`).join("") +
    `</select>` + arrow("moveFolderUp", "up", tr("Move up")) + arrow("moveFolderDown", "down", tr("Move down")) +
    `</div><p role="alert" id="bookmarkError" hidden></p>` +
    (move ? `<p role="${backup === false ? "alert" : "status"}" id="bookmarkMessage">${esc(message)}</p>` : "") +
    `<div class="actions"><button type="button" data-action="hide">${esc(tr("Cancel"))}</button>` +
    `<button type="button" id="renameFolder" aria-haspopup="dialog">${esc(tr("Rename"))}</button>` +
    `<button type="button" class="primary" id="openFolder" aria-haspopup="dialog">${esc(tr("Open all"))}</button></div></form></div>`,
    { width: 420 });
  const picker = $("#folderChoice"), up = $("#moveFolderUp"), down = $("#moveFolderDown");
  const current = () => choices[picker.selectedIndex];
  picker.onchange = () => {
    up.disabled = picker.disabled || !current()?.up;
    down.disabled = picker.disabled || !current()?.down;
  };
  let focus = picker;
  if (move) {
    let node = roots.get(move.folder.group);
    for (const part of move.folder.folders) node = node?.children?.get(part);
    if (node?.visible) {
      picker.selectedIndex = node.index;
      if (node[move.direction]) focus = move.direction === "up" ? up : down;
    }
  }
  picker.onchange();
  focus.focus();
  const shift = direction => {
    const node = current();
    if (!picker.isConnected || picker.disabled || !node?.[direction]) return;
    $("#bookmarkMessage")?.remove();
    if (!Number.isSafeInteger(revision) || revision <= 0 || revision !== libraryRevision)
      return bookmarkError(tr("Bookmarks changed. Choose the folder again."));
    submitBookmarks("moveFolder", {revision, folder:node.folder, count:node.count, direction, neighbor:node[direction]});
  };
  up.onclick = () => shift("up");
  down.onclick = () => shift("down");
  const choose = next => {
    const node = current();
    if (picker.isConnected && !picker.disabled && node) next(node.folder, node.count, revision);
  };
  $("#openFolder").onclick = () => choose(confirmFolder);
  $("#renameFolder").onclick = () => choose(renameFolder);
}
function renameFolder(folder, count, revision) {
  const title = tr("Rename folder");
  show("renameFolder", `<div role="dialog" aria-label="${esc(title)}" aria-describedby="folderPath folderSummary">` +
    heading(title) + `<p id="folderPath" dir="auto">${esc(pathOf(folder))}</p>` +
    `<p id="folderSummary" class="folderStats">${esc(tr("Bookmarks in this folder and subfolders"))} <strong id="folderCount">${count}</strong></p>` +
    `<form id="bookmarkForm"><label for="newFolder">${esc(tr("Folder name"))}</label>` +
    `<input id="newFolder" class="input" dir="auto" autocomplete="off" aria-describedby="bookmarkError">` +
    `<p role="alert" id="bookmarkError" hidden></p><div class="actions">` +
    `<button type="button" data-action="hide">${esc(tr("Cancel"))}</button>` +
    `<button type="submit" id="saveBookmark" class="primary">${esc(tr("Rename"))}</button></div></form></div>`,
    {width: 420});
  const field = $("#newFolder");
  field.value = folder.folders.at(-1);
  field.focus();
  field.select();
  field.form.onsubmit = event => {
    event.preventDefault();
    if (!field.isConnected || field.disabled) return;
    if (!Number.isSafeInteger(revision) || revision <= 0 || revision !== libraryRevision)
      return bookmarkError(tr("Bookmarks changed. Choose the folder again."));
    const name = field.value.trim();
    if (!name || name.length > 160 || [...name].length > 80 || /[\x00-\x1f\x7f-\x9f\ud800-\udfff]/u.test(field.value))
      return bookmarkError(tr("Enter a folder name of up to 80 characters"));
    submitBookmarks("renameFolder", {revision, folder, count, name});
  };
}
let appendedStart = 0;
function groupOpenedFolder({first, count, name}, start) {
  if (!hasState || start < 1 || start + count !== state.tabs.length || !Number.isSafeInteger(first) || first <= 0 ||
      !Number.isSafeInteger(count) || count < 1 ||
      typeof name !== "string" || name.length > 80 || [...name].length > 40 ||
      /[\x00-\x1f\x7f-\x9f\ud800-\udfff]/u.test(name)) return;
  // Host IDs are monotonic. Only group this batch if every page still
  // occupies its original slot. Do not match on title or URL.
  for (let i = start; i < state.tabs.length; i++) {
    const tab = state.tabs[i];
    if (tab.id !== first + (i - start) || tab.pinned || !tab.url || groupedTabs.has(tab.id)) return;
  }
  const base = name.trim() || tr("New group");
  const taken = new Set([...tabGroups.values()].map(group => group.name.toLowerCase()));
  let title = base;
  for (let i = 2; taken.has(title.toLowerCase()); i++) {
    const suffix = " (" + i + ")";
    title = [...base].slice(0, 40 - suffix.length).join("").trimEnd() + suffix;
  }
  const group = {id:nextGroupId++, name:title, color:"blue", members:new Set()};
  tabGroups.set(group.id, group);
  for (let i = start; i < state.tabs.length; i++) assignTabGroup(state.tabs[i].id, group);
  refreshGroups();
}
function confirmFolder(folder, count, revision) {
  if (!count) return;
  const title = tr("Open folder?"), id = state.active, tabsRevision = state.revision;
  const loading = count === 1 ? tr("The page loads in a new tab.") :
    tr("The first tab loads now. Other tabs load when selected.");
  show("confirmFolder", `<div role="dialog" aria-label="${esc(title)}" aria-describedby="folderPath folderSummary">` +
    heading(title) + `<p id="folderPath" dir="auto">${esc(pathOf(folder))}</p>` +
    `<p id="folderSummary">${esc(tr("Tabs to open"))} <strong id="folderCount">${count}</strong><br><span id="folderLoading" aria-live="polite">${esc(loading)}</span></p>` +
    `<label class="switch">${esc(tr("Open in background"))}<input id="folderBackground" type="checkbox"></label>` +
    `<label class="switch">${esc(tr("Open as a new group"))}<input id="folderGroup" type="checkbox"></label>` +
    `<div class="actions"><button data-action="hide">${esc(tr("Cancel"))}</button>` +
    `<button class="primary" id="confirmFolder">${esc(tr("Open all"))}</button></div></div>`,
    { width: 402 });
  $("#panel .actions [data-action=hide]").focus();
  const background = $("#folderBackground"), button = $("#confirmFolder");
  background.onchange = () => {
    if (background.isConnected) $("#folderLoading").textContent = background.checked ?
      tr("Stay on this tab. Pages load when selected.") : loading;
  };
  button.onclick = () => {
    if (!button.isConnected) return;
    const stay = background.checked, grouped = $("#folderGroup").checked;
    hide();
    if (!Number.isSafeInteger(revision) || revision <= 0) return notify(tr("This folder no longer exists"));
    if (stay && revision !== libraryRevision) return notify(tr("Bookmarks changed. Choose the folder again."));
    if (stay && (id !== state.active || tabsRevision !== state.revision))
      return notify(tr("Tabs changed. Choose the folder again."));
    const cmd = stay ? "openFolderBackground" : "openFolder";
    const payload = stay ? {id, revision, folder, count} : {revision, folder, count};
    if (grouped) payload.groupTabs = true;
    if (new TextEncoder().encode(JSON.stringify({cmd, ...payload})).length >= 32768)
      return notify(tr("This folder path is too long to open"));
    send(cmd, payload);
  };
}
function markedPage(tab) {
  return markedTabs.has(tab.id) && /^https?:\/\//i.test(tab.url);
}
function bookmarkMembers(group) {
  if (group && tabGroups.get(group.id) !== group) return null;
  // Group membership includes Home and collapsed rows. Snapshot them in
  // strip order so a change cannot silently turn a save into a subset.
  const members = [];
  for (const tab of state.tabs) {
    if (group ? !group.members.has(tab.id) : !markedPage(tab)) continue;
    if (group && (tab.pinned || groupedTabs.get(tab.id) !== group)) return null;
    members.push({id:tab.id, url:tab.url});
  }
  return group && members.length !== group.members.size ? null : members;
}
function bookmarkForm(cmd, index, group = null) {
  const marked = cmd === "bookmarkMarked";
  const batch = marked || !!group || cmd === "bookmarkAll";
  const original = cmd === "editBookmark" ? db.stars[index] : null;
  if (cmd === "editBookmark" && !original) return;
  const name = group?.name || "";
  const members = marked || group ? bookmarkMembers(group) : null;
  if (group && !members) return notify(tr("Open tabs changed. Try again."));
  const targets = group ? members.filter(t => /^https?:\/\//i.test(t.url)) : members;
  const urls = cmd === "bookmarkAll" ? state.tabs.map(tab => tab.url).filter(Boolean) : [];
  const count = targets ? targets.length : urls.length;
  if (batch && !count) return notify(tr("No open pages to bookmark"));
  const folders = batch ? [] : bookmarkFolders();
  const title = tr(group ? "Bookmark group" : marked ? "Bookmark marked tabs" : batch ? "Bookmark all tabs" :
    original ? "Edit bookmark" : "Add bookmark");
  const option = (value, text) => `<option value="${value}">${esc(text)}</option>`;
  const options = [
    original ? option("keep", pathOf(original)) : "",
    option("bar", tr("Bookmarks bar")),
    ...folders.map((folder, id) => option(id, pathOf(folder))),
    option("new", tr("New folder on bookmarks bar")),
  ].join("");
  const input = (id, label, value = "") =>
    `<label for="${id}">${esc(tr(label))}</label><input id="${id}" class="input" value="${esc(value)}" autocomplete="off">`;
  const fields = batch ? `<p${group ? ' id="bookmarkGroupCount"' : ""}>${esc(tr("Open pages to save: {count}", {count}))}</p>` :
    input("bookmarkTitle", "Name", original?.title || "") +
    input("bookmarkUrl", "URL", original?.url || "") +
    `<label for="bookmarkFolder">${esc(tr("Folder"))}</label><select id="bookmarkFolder">${options}</select>`;
  const html = heading(title) +
    `<form id="bookmarkForm">${fields}<div id="folderFields" ${batch ? "" : "hidden"}>` +
    input("newFolder", "Folder name", name) +
    `</div><p role="alert" id="bookmarkError" hidden></p><div class="actions">` +
    `<button type="button" data-action="hide">${esc(tr("Cancel"))}</button>` +
    `<button type="submit" id="saveBookmark" class="primary">${esc(tr("Save"))}</button></div></form>`;
  if (group) {
    show("bookmarkGroup", `<div id="bookmarkGroupEditor" role="dialog" data-origin="${index}"` +
      ` aria-label="${esc(title)}" aria-describedby="bookmarkGroupCount">${html}</div>`, {width:406, top:45});
    wrapDialogFocus($("#bookmarkGroupEditor"), $("#saveBookmark"));
  } else show("bookmarkEditor", html, {width:406});
  const picker = $("#bookmarkFolder"), save = $("#saveBookmark");
  if (picker) picker.onchange = () => {
    $("#folderFields").hidden = picker.value !== "new";
    if (picker.value === "new") $("#newFolder").focus();
  };
  $("#bookmarkForm").onsubmit = event => {
    event.preventDefault();
    if (!save.isConnected || save.disabled) return;
    if (targets) {
      const live = bookmarkMembers(group);
      if (!live || (group && group.name !== name) || live.length !== members.length ||
          live.some((tab, i) => tab.id !== members[i].id || tab.url !== members[i].url))
        return bookmarkError(tr("Open tabs changed. Try again."));
      return submitBookmarks("saveMarkedBookmarks", {folder: $("#newFolder").value, targets}, marked);
    }
    if (batch) return submitBookmarks("saveAllBookmarks", {folder: $("#newFolder").value, urls});
    const fields = {title: $("#bookmarkTitle").value, url: $("#bookmarkUrl").value};
    if (original) Object.assign(fields, {index, original});
    const dest = picker.value;
    if (dest === "bar") fields.folder = "";
    else if (dest === "new") {
      fields.folder = $("#newFolder").value;
      if (!fields.folder.trim()) return bookmarkError(tr("Enter a folder name of up to 80 characters"));
    } else if (dest !== "keep") fields.folder = folders[Number(dest)];
    submitBookmarks("saveBookmark", fields);
  };
  const first = $(batch ? "#newFolder" : "#bookmarkTitle");
  first.focus();
  first.select();
}
function bookmarkError(message) {
  const error = $("#bookmarkError");
  error.textContent = message;
  error.hidden = false;
  if (panel === "renameFolder" || panel === "bookmarkGroup") $("#newFolder").focus();
  if (panel === "folderChoice") $("#folderChoice").focus();
  bounds();
}
// Bookmark edits receive the same untagged reply. Keep one in flight and
// associate it with the actual form, even if a new editor replaces that form.
let pendingBookmark = null;
function submitBookmarks(cmd, fields, marked = false) {
  if (pendingBookmark) return notify(tr("Saving bookmarks…"));
  const rename = cmd === "renameFolder";
  if (new TextEncoder().encode(JSON.stringify({cmd, ...fields})).length >= 32768)
    return bookmarkError(rename ? tr("This folder path is too long to rename") :
      tr("This bookmark request is too large"));
  const form = $("#bookmarkForm");
  pendingBookmark = {form, rename, marked, move:cmd === "moveFolder" && fields};
  $("#bookmarkError").hidden = true;
  form.setAttribute("aria-busy", "true");
  if (panel === "bookmarkGroup") $("#bookmarkGroupEditor h3 [data-action=hide]").focus({preventScroll:true});
  for (const field of form.elements) field.disabled = true;
  send(cmd, fields);
}
function bookmarkResult(m) {
  if (!pendingBookmark) return;
  const {form, rename, marked, move} = pendingBookmark;
  pendingBookmark = null;
  if (!form.isConnected) {
    if (!m.ok && !panel) notify(m.error);
    if (m.ok && m.backup === false) notify(tr("Bookmarks saved. Could not update the backup."));
    return;
  }
  if (!m.ok) {
    form.removeAttribute("aria-busy");
    for (const field of form.elements) field.disabled = false;
    if (move) $("#folderChoice").onchange();
    return bookmarkError(m.error);
  }
  if (move) return chooseFolder(move, m.backup);
  if (marked) clearMarks();
  hide();
  notify(m.backup === false ? tr("Bookmarks saved. Could not update the backup.") :
    rename ? tr("Folder renamed") : tr("Bookmarks saved: {count}", { count: m.count || 1 }));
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
// The library remains authoritative. An unsaved draft belongs only to its editor.
// The native host also checks eligibility, including private and sign-in paths.
const addressError = "Use simple HTTPS addresses without sign-in paths, queries or fragments.";
function simpleAddress(raw) {
  if (!/^https:\/\/[^/]/i.test(raw) || /[\s\\?#\x00-\x1f\x7f]/.test(raw) ||
      raw.split("/")[2].includes("@")) return null;
  try { return new URL(raw); } catch { return null; }
}
let pendingHome = null;
function setupHome(previous) {
  const editor = $("#homeEditor"), enabled = $("#showHome"), field = $("#homeUrl");
  const error = $("#homeError"), save = $("#saveHome"), status = $("#homeStatus");
  function busy(value) {
    enabled.disabled = field.readOnly = save.disabled = value;
    editor.setAttribute("aria-busy", value);
  }
  function feedback(message = "", warning = "") {
    status.textContent = tr(message);
    error.textContent = tr(warning);
    error.hidden = !warning;
    if (!warning) field.removeAttribute("aria-invalid");
  }
  function fail(message) {
    feedback("Not saved", message);
    field.setAttribute("aria-invalid", "true");
    field.focus();
    error.scrollIntoView({block:"nearest"});
  }
  editor.sync = () => {
    if (editor.draft) return;
    enabled.checked = db.show_home === true;
    field.value = typeof db.home_url === "string" ? db.home_url : "";
  };
  editor.oninput = () => {
    editor.draft = true;
    feedback("Not saved");
  };
  if (previous?.draft) {
    field.value = previous.querySelector("#homeUrl").value;
    enabled.checked = previous.querySelector("#showHome").checked;
    editor.oninput();
    if (pendingHome === previous) pendingHome = editor;
  } else editor.sync();
  busy(!!pendingHome);
  editor.busy = busy;
  editor.finish = (ok, warning) => {
    if (!ok) return fail(warning);
    editor.draft = false;
    editor.sync();
    feedback(warning ? "" : "Home settings saved.", warning);
  };
  field.onkeydown = e => {
    if (e.key !== "Enter" || e.isComposing || e.keyCode === 229) return;
    e.preventDefault();
    if (!e.repeat) save.click();
  };
  save.onclick = () => {
    if (pendingHome || !editor.isConnected) return;
    const url = field.value.trim();
    if (new TextEncoder().encode(url).length > 1024) return fail("Each address can be up to 1,024 bytes.");
    if (url && !simpleAddress(url)) return fail(addressError);
    editor.draft = true;
    pendingHome = editor;
    feedback();
    busy(true);
    send("setHome", {enabled:enabled.checked, url});
  };
}
function homeSaved(m) {
  if (!pendingHome || typeof m.ok !== "boolean") return;
  const editor = pendingHome;
  pendingHome = null;
  $("#homeEditor")?.busy(false);
  const warning = !m.ok ? m.error || "Could not save Home settings." :
    m.backup === false ? "Home settings saved. Could not update the backup." : "";
  if (editor.isConnected) editor.finish(m.ok, warning);
  else if (warning) notify(tr(warning));
}
let pendingStartup = null;
function showStartupMode() {
  const mode = $("#startup"), pages = mode.value === "pages";
  $("#startupEditor").hidden = !pages;
  $("#startupNote").hidden = !["recover", "continue"].includes(mode.value);
  if (mode.value === "new") mode.removeAttribute("aria-describedby");
  else mode.setAttribute("aria-describedby", pages ? "startupPagesNote" : "startupNote");
}
function syncStartupMode() {
  const field = $("#startupPages");
  if (!field || field.draft) return;
  $("#startup").value = db.startup || "new";
  const saved = db.startup === "pages" ? (db.startup_pages || []).join("\n") : "";
  if (field.value !== saved) field.value = saved;
  showStartupMode();
}
function startupError(message) {
  const field = $("#startupPages"), error = $("#startupPagesError");
  error.hidden = !message;
  error.textContent = message ? tr(message) : "";
  const status = $("#startupPagesStatus"), label = field.draft ? tr("Not saved") : "";
  if (status.textContent !== label) status.textContent = label;
  if (!message) return field.removeAttribute("aria-invalid");
  field.setAttribute("aria-invalid", "true");
  field.focus();
  error.scrollIntoView({block:"nearest"});
}
function startupBusy(busy) {
  $("#startup").disabled = $("#saveStartupPages").disabled = $("#startupPages").readOnly = busy;
}
function saveStartupPages() {
  const field = $("#startupPages");
  if (pendingStartup || $("#startup").value !== "pages") return;
  const pages = field.value.split("\n").map(line => line.trim()).filter(Boolean);
  const countError = "Enter 1 to 16 different HTTPS addresses.";
  if (!pages.length || pages.length > 16) return startupError(countError);
  const seen = new Set(), encoder = new TextEncoder();
  for (const raw of pages) {
    if (encoder.encode(raw).length > 1024) return startupError("Each address can be up to 1,024 bytes.");
    const url = simpleAddress(raw);
    if (!url) return startupError(addressError);
    if (seen.has(url.href)) return startupError(countError);
    seen.add(url.href);
  }
  // The host normalizes the list and applies the full recovery URL restrictions.
  if (encoder.encode(JSON.stringify({cmd:"startup", value:"pages", pages})).length >= 32768)
    return startupError(addressError);
  startupError("");
  field.draft = true;
  pendingStartup = {field, revision:libraryRevision};
  startupBusy(true);
  send("startup", {value:"pages", pages});
}
function startupResult(message) {
  if (!pendingStartup) return;
  const {field, revision} = pendingStartup;
  pendingStartup = null;
  if ($("#startupPages")) startupBusy(false);
  if (!field.isConnected) return;
  if (!message.ok) return startupError(message.error || "Could not save startup pages.");
  field.draft = false;
  if (revision !== libraryRevision && db.startup === "pages") syncStartupMode();
  $("#startupPagesStatus").textContent = tr("Startup pages saved.");
}
function setupStartup(previous) {
  const mode = $("#startup"), field = $("#startupPages"), save = $("#saveStartupPages");
  if (previous?.draft) {
    mode.value = "pages";
    field.value = previous.value;
    field.draft = true;
    if (pendingStartup?.field === previous) pendingStartup.field = field;
    showStartupMode();
    startupError("");
  } else syncStartupMode();
  if (pendingStartup) startupBusy(true);
  mode.onchange = () => {
    showStartupMode();
    field.draft = mode.value === "pages";
    startupError("");
    if (field.draft) {
      field.focus();
      field.scrollIntoView({block:"center"});
    } else {
      field.value = "";
      send("startup", {value:mode.value});
    }
  };
  field.oninput = () => {
    field.draft = true;
    startupError("");
  };
  field.onkeydown = e => {
    if (e.key !== "Enter" || e.isComposing || !(isMac ? e.metaKey : e.ctrlKey)) return;
    e.preventDefault();
    if (!e.repeat) save.click();
  };
  save.onclick = () => { if (save.isConnected) saveStartupPages(); };
}
const siteEntries = () => Array.isArray(db.site_search) ? db.site_search : [];
const siteSize = text => new TextEncoder().encode(text).length;
const siteChanged = "Search shortcuts changed. Try again.";
const siteTooLarge = "Search shortcuts are too large. Shorten the addresses.";
const siteTemplateError = "Use an HTTPS address with %s as the entire value of one query parameter.";
let pendingSiteSearch = null;
function sameSites(snapshot) {
  const sites = siteEntries();
  return snapshot.length === sites.length && snapshot.every((s, i) =>
    s?.keyword === sites[i]?.keyword && s?.template === sites[i]?.template);
}
function siteHost(template) {
  if (typeof template !== "string" || !/^https:\/\/[^/?#]/i.test(template) ||
      /[\s\\#\x00-\x1f\x7f-\x9f]/.test(template) || template.split(/[/?]/)[2].includes("@") ||
      template.length > 4096 || siteSize(template) > 4096 || template.split("%s").length !== 2 ||
      /%(?![a-f0-9]{2})/i.test(template.replace("%s", ""))) return "";
  try {
    const url = new URL(template);
    const slot = url.search.slice(1).split("&").find(pair => /^[^=]+=%s$/.test(pair));
    if (!slot || !url.hostname || url.username || url.password) return "";
    const key = new URLSearchParams("&" + slot).keys().next().value;
    return key.trim() && !/[\x00-\x1f\x7f-\x9f]/.test(key) && url.searchParams.getAll(key).length === 1 ? url.host : "";
  } catch { return ""; }
}
function validSiteKey(keyword) {
  return typeof keyword === "string" && /^[a-z][a-z0-9_-]{0,23}$/.test(keyword) &&
    !scopeChoices.some(choice => choice.id === keyword);
}
const builtInEngines = ["Google", "Yandex", "DuckDuckGo"];
const defaultSiteWarning = "Choose another default search engine first.";
// Bind the display and the selection message to the same exact saved template.
// A keyword alone must never silently authorize a replacement destination.
function savedHost(site) {
  if (!validSiteKey(site?.keyword)) return "";
  const matches = siteEntries().filter(entry => entry?.keyword === site.keyword);
  return matches.length === 1 && matches[0].template === site.template ? siteHost(site.template) : "";
}
function readEngine() {
  const {engine:value, default_site:site} = db;
  if (site == null && builtInEngines.includes(value)) return {value, label:tr(value)};
  const host = site && savedHost(site);
  if (host && value === "@" + site.keyword) return {value, label:host, host};
  return {value:"", label:tr("Search engine unavailable")};
}
function syncEngine() {
  const select = $("#engine"), destination = $("#engineDestination");
  const choices = new Map();
  function describe(host) {
    destination.textContent = host || "";
    destination.hidden = !host;
    select.title = host || "";
  }
  const group = document.createElement("optgroup");
  group.label = tr("Site search");
  for (const site of siteEntries()) {
    const host = savedHost(site);
    if (!host) continue;
    const value = "@" + site.keyword;
    choices.set(value, {keyword:site.keyword, template:site.template});
    group.append(new Option(value + " · " + host, value));
  }
  select.replaceChildren(...builtInEngines.map(name => new Option(tr(name), name)));
  if (choices.size) select.append(group);
  if (!searchEngine.value) {
    const unavailable = new Option(searchEngine.label, "");
    unavailable.disabled = true;
    select.prepend(unavailable);
  }
  select.value = searchEngine.value;
  describe(searchEngine.host);
  select.onchange = () => {
    if (!select.isConnected) return;
    const value = select.value;
    if (builtInEngines.includes(value)) {
      describe("");
      send("engine", {value});
    } else {
      const site = choices.get(value), host = savedHost(site);
      if (!host) return syncEngine();
      describe(host);
      send("engine", {value, template:site.template});
    }
  };
}
function isDefaultSite(site) {
  return !!searchEngine.host && site?.keyword === searchEngine.value.slice(1);
}
function siteDialog(body, cancel) {
  const title = tr("Site search");
  show("siteSearch", '<div id="siteSearch" role="dialog" aria-label="' + esc(title) + '">' +
    heading(title) + body + '</div>', {width:420});
  const dialog = $("#siteSearch");
  dialog.onkeydown = e => {
    if (e.key === "Tab" && !e.altKey && !e.metaKey && !e.ctrlKey) {
      const controls = dialog.querySelectorAll("button:enabled, input:enabled");
      const first = controls[0], last = controls[controls.length - 1];
      if (e.target === (e.shiftKey ? first : last)) {
        e.preventDefault();
        (e.shiftKey ? last : first).focus();
      }
      return;
    }
    if (e.key !== "Escape" || e.isComposing) return;
    e.preventDefault();
    e.stopPropagation();
    cancel();
  };
  return dialog;
}
function showSiteSearch(index = -1) {
  const sites = siteEntries(), full = sites.length >= 32;
  const locked = sites.findIndex(isDefaultSite);
  const back = () => { prefs(); $("#panel [data-action=siteSearch]").focus(); };
  const rows = sites.map((site, i) => {
    const key = "@" + (typeof site?.keyword === "string" ? site.keyword : "");
    const host = siteHost(site?.template) || tr("Address unavailable");
    const guard = i === locked ? ' disabled aria-describedby="defaultSiteNote"' : "";
    return '<div role="listitem"><button class="row"' + guard + ' data-edit-site="' + i + '" aria-label="' +
      esc(tr("Edit shortcut") + " · " + key + " · " + host) + '"><span class="ellipsis" dir="ltr">' +
      esc(key) + '<small>' + esc(host) + '</small></span>' + icon("edit") + '</button>' +
      '<button class="icon"' + guard + ' data-remove-site="' + i + '" aria-label="' + esc(tr("Remove") + " · " + key) +
      '" title="' + esc(tr("Remove")) + '">' + icon("bin") + '</button>' +
      (guard ? '<p class="note" id="defaultSiteNote">' + esc(tr(defaultSiteWarning)) + '</p>' : "") + '</div>';
  }).join("");
  const dialog = siteDialog('<p class="note">' +
    esc(tr("Type @keyword followed by a search term in the address bar or on a new tab.")) + '</p>' +
    '<div class="actions"><button id="siteSearchBack">' + esc(tr("Back")) + '</button>' +
    '<button id="addSiteSearch" class="primary">' + icon("plus") + esc(tr("Add shortcut")) + '</button></div>' +
    (full ? '<p class="note">' + esc(tr("Use up to 32 search shortcuts.")) + '</p>' : "") +
    '<div role="list" id="siteSearchRows">' + rows + '</div>', back);
  const add = $("#addSiteSearch"), list = $("#siteSearchRows");
  $("#siteSearchBack").onclick = back;
  add.disabled = full || !!pendingSiteSearch;
  if (pendingSiteSearch) for (const button of list.querySelectorAll("button")) button.disabled = true;
  add.onclick = () => { if (dialog.isConnected && !add.disabled) editSiteSearch(sites, -1); };
  list.onclick = e => {
    const button = e.target.closest("button");
    if (!button || !dialog.isConnected || button.disabled) return;
    const {editSite, removeSite} = button.dataset;
    editSiteSearch(sites, Number(editSite ?? removeSite), removeSite != null);
  };
  dialog.sync = () => { if (!sameSites(sites) || sites.findIndex(isDefaultSite) !== locked) showSiteSearch(); };
  const edit = list.querySelector('[data-edit-site="' + Math.min(index, sites.length - 1) + '"]:enabled');
  (edit || (add.disabled ? list.querySelector("[data-edit-site]:enabled") : add) || $("#siteSearchBack")).focus();
}
function editSiteSearch(previous, index, remove = false) {
  if (pendingSiteSearch || !sameSites(previous) || isDefaultSite(previous[index])) return;
  const site = previous[index], cancel = () => showSiteSearch(index);
  const key = typeof site?.keyword === "string" ? site.keyword : "";
  const template = typeof site?.template === "string" ? site.template : "";
  const inputs = remove ? '<p>' + esc(tr("Remove @{keyword}?", {keyword:key})) + '</p>' :
    '<label for="siteKeyword">' + esc(tr("Keyword")) + '</label>' +
    '<input id="siteKeyword" class="input" placeholder="docs" dir="ltr" spellcheck="false" autocapitalize="off" aria-describedby="siteKeyHint">' +
    '<p class="note" id="siteKeyHint">' + esc(tr("Use a–z, 0–9, - or _. Start with a letter. Up to 24 characters.")) + '</p>' +
    '<label for="siteTemplate">' + esc(tr("Search URL")) + '</label>' +
    '<input id="siteTemplate" class="input" placeholder="https://example.org/search?q=%s" dir="ltr" spellcheck="false" autocapitalize="off" aria-describedby="siteTemplateHint">' +
    '<p class="note" id="siteTemplateHint">' + esc(tr("Use HTTPS and replace the search term with %s.")) + '</p>';
  const dialog = siteDialog('<form id="siteSearchForm" autocomplete="off">' + inputs +
    '<p id="siteSearchError" role="alert" hidden></p><div class="actions">' +
    '<button id="cancelSiteSearch" type="button">' + esc(tr("Cancel")) + '</button>' +
    '<button type="submit" class="primary" id="' + (remove ? 'confirmSiteRemoval' : 'saveSiteSearch') +
    '">' + esc(remove ? tr("Remove") : tr("Save")) + '</button></div></form>', cancel);
  const form = $("#siteSearchForm"), button = form.querySelector("[type=submit]");
  const keyword = $("#siteKeyword"), address = $("#siteTemplate"), error = $("#siteSearchError");
  const stop = $("#cancelSiteSearch");
  stop.onclick = cancel;
  if (!remove) {
    keyword.value = key;
    address.value = template;
  }
  (remove ? stop : keyword).focus();
  function fail(message, field) {
    error.textContent = tr(message);
    error.hidden = false;
    field?.focus();
    error.scrollIntoView({block:"nearest"});
  }
  dialog.sync = () => {
    if (!sameSites(previous) || isDefaultSite(site)) {
      button.disabled = true;
      fail(isDefaultSite(site) ? defaultSiteWarning : siteChanged);
    }
  };
  dialog.finish = message => {
    for (const control of form.elements) control.disabled = false;
    dialog.removeAttribute("aria-busy");
    if (sameSites(previous) && !isDefaultSite(site)) fail(message, remove ? stop : keyword);
    else dialog.sync();
  };
  form.oninput = () => { if (!button.disabled) error.hidden = true; };
  form.onsubmit = e => {
    e.preventDefault();
    if (!dialog.isConnected || button.disabled || pendingSiteSearch) return;
    if (!sameSites(previous) || isDefaultSite(site)) return dialog.sync();
    const sites = previous.slice();
    if (remove) sites.splice(index, 1);
    else {
      const next = {keyword:keyword.value.trim(), template:address.value.trim()};
      if (scopeChoices.some(choice => choice.id === next.keyword))
        return fail("This keyword is reserved for local search.", keyword);
      if (!validSiteKey(next.keyword) || previous.some((s, i) => i !== index && s?.keyword === next.keyword))
        return fail("Use a unique keyword starting with a lowercase letter.", keyword);
      if (!siteHost(next.template)) return fail(siteTemplateError, address);
      sites[index < 0 ? sites.length : index] = next;
    }
    if (sites.length > 32) return fail("Use up to 32 search shortcuts.");
    if (siteSize(JSON.stringify(sites)) > 8192 ||
        siteSize(JSON.stringify({cmd:"saveSiteSearch", previous, sites})) >= 32768) return fail(siteTooLarge);
    error.hidden = true;
    for (const control of form.elements) control.disabled = true;
    dialog.setAttribute("aria-busy", "true");
    pendingSiteSearch = {dialog, sites, index:index < 0 ? previous.length : index};
    send("saveSiteSearch", {previous, sites});
  };
}
function siteSearchResult(m) {
  if (!pendingSiteSearch || typeof m.ok !== "boolean") return;
  const {dialog, index, sites} = pendingSiteSearch;
  pendingSiteSearch = null;
  if (!dialog.isConnected) {
    if (panel === "siteSearch") showSiteSearch();
  } else if (m.ok && sameSites(sites)) showSiteSearch(index);
  else dialog.finish(m.error || siteChanged);
}
function setupSettingsSearch(previous) {
  const field = $("#settingsSearch"), results = $("#settingsResults"), empty = $("#settingsEmpty");
  const groups = [...results.querySelectorAll("[data-setting]")];
  const normalize = text => text.toLowerCase().normalize("NFD").replace(/\p{M}/gu, "");
  // Use localized control names and option labels, never drafts, errors or explanatory notes.
  const label = el => el.getAttribute("aria-label") || el.textContent;
  const words = () => normalize(field.value).split(/\s+/).filter(Boolean);
  field.filter = () => {
    const terms = words();
    let matches = 0;
    for (const group of groups) {
      const names = group.querySelectorAll("label, option, button[data-themeid], button.row");
      const text = normalize(Array.from(names, label).join(" "));
      group.hidden = !terms.every(term => text.includes(term));
      if (!group.hidden) matches++;
    }
    for (const line of results.querySelectorAll("hr")) line.hidden = terms.length > 0;
    empty.hidden = matches > 0;
  };
  field.oninput = () => {
    field.filter();
    results.scrollTop = 0;
  };
  field.onkeydown = e => {
    if (e.key !== "Enter" || e.isComposing || e.keyCode === 229) return;
    e.preventDefault();
    if (e.repeat) return;
    const terms = words();
    for (const group of groups) {
      if (group.hidden) continue;
      const controls = [...group.querySelectorAll("select:enabled, input:enabled, textarea:enabled, button:enabled")]
        .filter(el => !el.closest("[hidden]") && !el.readOnly);
      const match = controls.find(el => {
        const name = el.labels?.[0] || el;
        const text = normalize(label(name));
        return terms.every(term => text.includes(term));
      });
      const target = match || controls[0];
      if (target) return target.focus();
    }
  };
  field.value = previous?.value || "";
  if (field.value) field.filter();
  field.focus();
}
function performanceSettings() {
  return memorySetting() + idleSetting() + prepareSetting();
}
function refreshPerformance() {
  // Count the entire strip, including collapsed groups. Unloading follows
  // the context menu's stricter rules and takes its snapshot on click.
  let sleeping = 0, eligible = false;
  for (const tab of state.tabs) {
    if (tab.sleeping) sleeping++;
    else if (!eligible && canUnload(tab)) eligible = true;
  }
  const total = $("#performanceTotal"), asleep = $("#performanceSleeping");
  if (total.textContent !== String(state.tabs.length)) total.textContent = state.tabs.length;
  if (asleep.textContent !== String(sleeping)) asleep.textContent = sleeping;
  const unload = $("#performancePanel [data-action=unloadBackground]");
  if (+unload.dataset.onid !== state.active) unload.dataset.onid = state.active;
  const disabled = awaitingTabList || !eligible;
  if (disabled && document.activeElement === unload)
    $("#performancePanel [data-action=hide]").focus({preventScroll:true});
  if (unload.disabled !== disabled) unload.disabled = disabled;
}
function showPerformance() {
  // Only a locale or native capability change replaces the controls.
  const previous = panel === "performance" ? document.activeElement.dataset : null;
  const scroll = previous ? pop.scrollTop : 0;
  const title = tr("Performance"), options = performanceSettings();
  show("performance",
    `<div id="performancePanel" role="dialog" aria-label="${esc(title)}">` + heading(title) +
      `<dl aria-live="polite" aria-atomic="true">
        <div><dt>${esc(tr("Open tabs"))}</dt><dd id="performanceTotal"></dd></div>
        <div><dt>${esc(tr("Sleeping"))}</dt><dd id="performanceSleeping"></dd></div>
      </dl>` +
      item("sleep", tr("Unload background tabs"), "unloadBackground", "", 'aria-haspopup="dialog"') +
      (options ? "<hr>" + options : "") +
      "<hr>" + item("settings", tr("Settings"), "settings") + "</div>",
    {width:376});
  const dialog = $("#performancePanel");
  wrapDialogFocus(dialog, dialog.querySelector("[data-action=settings]"));
  refreshPerformance();
  const focus = previous?.switch ? `[data-switch="${previous.switch}"]` :
    `[data-action="${previous?.action || "hide"}"]:enabled`;
  (dialog.querySelector(focus) || dialog.querySelector("[data-action=hide]")).focus({preventScroll:true});
  pop.scrollTop = scroll;
}
function prefs() {
  const previous = $("#startupPages"), previousHome = $("#homeEditor");
  const previousSearch = $("#settingsSearch"), search = esc(tr("Search settings"));
  const group = (key, content) => '<div data-setting="' + key + '">' + content + '</div>';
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
      '<input type="search" class="input" id="settingsSearch" maxlength="128" autocomplete="off" spellcheck="false" ' +
      'aria-controls="settingsResults" placeholder="' + search + '" aria-label="' + search + '">' +
      '<div id="settingsResults"><p id="settingsEmpty" role="status" hidden>' + esc(tr("No matching settings")) + '</p>' +
      '<div data-setting="language">' +
      `<label for="language">${esc(tr("Language"))}</label><select id="language" aria-describedby="languageNote">` +
      `<option value="en">English</option><option value="es">Español</option><option value="ru">${esc(tr("Russian"))}</option></select>` +
      '<p class="note" id="languageNote">' + esc(tr(isWindows ?
        "Restart Luma to change the language of web content and WebView2 menus." :
        "Some changes take effect when you restart Luma.")) + '</p></div>' +
      `<div data-setting="theme"><label>${esc(tr("Theme"))}</label><div class="themes">` +
      themes
        .map(
          ([k, n, c]) =>
            `<button title="${n}" aria-label="${n}" data-themeid="${k}" style="background:${c}" class="${k === db.theme ? "on" : ""}"></button>`,
        )
        .join("") +
      `</div></div><div data-setting="engine"><label for="engine">${esc(tr("Search engine"))}</label>` +
      '<select id="engine" aria-describedby="engineDestination" dir="ltr"></select>' +
      '<p class="note" id="engineDestination" dir="ltr" role="status" hidden></p></div>' +
      group("siteSearch", item("search", tr("Site search"), "siteSearch", "", 'aria-haspopup="dialog"')) +
      `<div data-setting="startup"><label for="startup">${esc(tr("On startup"))}</label><select id="startup">` +
      `<option value="new">${esc(tr("New tab"))}</option>` +
      `<option value="recover">${esc(tr("Offer to restore tabs after a crash"))}</option>` +
      `<option value="continue">${esc(tr("Continue where you left off"))}</option>` +
      `<option value="pages">${esc(tr("Open specific pages"))}</option></select>` +
      `<p id="startupNote" class="note" hidden>${esc(tr("Luma saves up to 64 eligible HTTPS addresses locally. After a crash, it asks before reopening them."))}</p>` +
      `<div id="startupEditor" hidden>
        <label for="startupPages">${esc(tr("1–16 HTTPS addresses, one per line"))}</label>
        <textarea id="startupPages" class="input" rows="3" wrap="off" dir="ltr" spellcheck="false" autocomplete="off"
          autocapitalize="off" autocorrect="off" placeholder="https://example.org/"
          aria-describedby="startupPagesNote startupPagesError"></textarea>
        <p id="startupPagesError" class="note" role="alert" hidden></p>
        <div class="actions"><span id="startupPagesStatus" role="status"></span>
          <button class="primary" type="button" id="saveStartupPages" aria-keyshortcuts="${isMac ? "Meta" : "Control"}+Enter">${esc(tr("Save"))}</button>
        </div>
        <p id="startupPagesNote" class="note">${esc(tr("Luma stores these addresses locally. Only the first page loads at startup. Other tabs load when selected."))}
          ${esc(tr("Choosing another startup option clears the saved list."))}</p>
      </div></div><hr>` +
      '<div id="homeEditor" data-setting="home">' +
      '<label class="switch">' + esc(tr("Show Home button")) + '<input id="showHome" type="checkbox"></label>' +
      '<label for="homeUrl">' + esc(tr("Home page")) + '</label>' +
      '<input id="homeUrl" class="input" dir="ltr" spellcheck="false" autocomplete="off" autocapitalize="off" ' +
      'aria-describedby="homeNote homeError" placeholder="' + esc(tr("New tab page")) + '">' +
      '<p class="note" id="homeNote">' +
      esc(tr("Enter an HTTPS address or leave blank for the New tab page. {keys} works even when the button is hidden.", {keys:homeKeys})) +
      '</p><p id="homeError" class="note" role="alert" hidden></p>' +
      '<div class="actions"><span id="homeStatus" role="status"></span>' +
      '<button class="primary" type="button" id="saveHome" aria-label="' + esc(tr("Save Home settings")) + '">' +
      esc(tr("Save")) + '</button></div></div><hr>' +
      group("toggleBar", optionSwitch("toggleBar", tr("Bookmarks bar"), db.show_bar)) +
      group("togglePins", optionSwitch("togglePins", tr("New tab shortcuts"), db.show_pins !== false)) +
      performanceSettings() +
      (isWindows ? group("toggleSave", optionSwitch("toggleSave", tr("Offer to save passwords"), db.save_passwords) +
        `<p class="note">${esc(tr("WebView2 saves passwords in your Luma profile with your permission. Turning this off keeps existing passwords."))}</p>`) : "") +
      '<hr>' + (isWindows ? group("vault", item("key", tr("Passwords and import"), "vault")) : "") +
      group("history", item("history", tr("Browsing history"), "history")) +
      group("stars", item("star", tr("Bookmarks"), "stars")) +
      group("about", item("info", tr("About Luma"), "about")) + '</div>',
    { width: 341 },
  );
  $("#language").value = locale;
  $("#language").onchange = (e) => send("language", { value: e.target.value });
  syncEngine();
  setupStartup(previous);
  setupHome(previousHome);
  setupSettingsSearch(previousSearch);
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
  if (!url.trim() || panelAddress(url) || localScope(url)) return;
  const keyword = siteKeyword(url);
  if (keyword && (siteEntries().some(site => site?.keyword === keyword) ||
      [addr, query].some(field => field.shortcut?.keyword === keyword && field.value === url))) return;
  // The native same-tab navigation claims the prepared view. Don't cancel it on blur.
  if (!other) preparation = null;
  hide();
  editing = false;
  document.activeElement?.blur();
  send(other ? "open" : "go", { url });
}
function newTabClick(e) {
  return e.button === 1 || (e.button === 0 && (isMac ? e.metaKey : e.ctrlKey));
}
function backgroundClick(e, row) {
  if (!newTabClick(e) || e.shiftKey) return false;
  row ??= e.target.closest("button,[data-go]");
  return row?.dataset.go && !row.hasAttribute("data-query");
}
function followLink(e, row, url = row.dataset.go) {
  e.preventDefault();
  if (!backgroundClick(e, row)) return go(url, newTabClick(e));
  // Raw search text stays on the regular navigation path. Never turn a
  // malformed stored link into a search, or blur a draft to open a background tab.
  if (!/^https?:\/\/[^/\\\s]/i.test(url) || /[\s\\\x00-\x1f\x7f-\x9f]/.test(url) ||
      url.length > 8192 || new TextEncoder().encode(url).length > 8192) return;
  try {
    const link = new URL(url);
    if (!link.hostname || link.username || link.password || link.href.length > 8192) return;
  } catch { return; }
  send("openBackground", {id:state.active, url});
}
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
  const targets = state.tabs.filter((tab, i) => i !== index && !tab.pinned && (cmd !== "closeRight" || i > index))
    .map((tab) => tab.id);
  // Native closeOthers/closeRight require an exact list, never a subset.
  return collapsedGroups.size && targets.some(hiddenMember) ? [] : targets;
}
function canUnload(tab) {
  return tab && !hiddenMember(tab.id) && unloadablePage(tab);
}
function unloadablePage(tab) {
  return tab && tab.id !== state.active && !tab.pinned && !tab.busy && !tab.sleeping && plainWebAddress(tab.url);
}
function plainWebAddress(address) {
  if (!/^https?:\/\/[^/\\\s]/i.test(address) || address.length > 8192) return false;
  try {
    const url = new URL(address);
    return !url.username && !url.password && !/[\s\\]/.test(address) &&
      new TextEncoder().encode(address).length <= 8192;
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
function backgroundTargets(id, markedOnly = false, group = null) {
  if (group && tabGroups.get(group.id) !== group) return null;
  const targets = [], encoder = new TextEncoder();
  // Include the envelope, commas and JSON escaping, stopping at the bridge limit.
  let bytes = encoder.encode(JSON.stringify({ cmd: "unloadBackground", id, targets })).length;
  for (const tab of state.tabs) {
    // Only an explicit group request can include its collapsed members.
    if (group) {
      if (groupedTabs.get(tab.id) !== group || !unloadablePage(tab)) continue;
    } else if ((markedOnly && !markedTabs.has(tab.id)) || !canUnload(tab)) continue;
    const target = { id: tab.id, url: tab.url };
    bytes += (targets.length ? 1 : 0) + encoder.encode(JSON.stringify(target)).length;
    if (bytes >= 32768) return null;
    targets.push(target);
  }
  return targets;
}
function confirmUnloadBackground(id, markedOnly = false, group = null, origin = id) {
  if (state.active !== id) return;
  const url = current().url, targets = backgroundTargets(id, markedOnly, group);
  const groupName = group?.name;
  const prompt = group ? tr("Unload tabs in this group?") :
    markedOnly ? tr("Unload marked tabs?") : tr("Unload background tabs?");
  const label = group ? `<bdi dir="auto" id="unloadGroupName">${esc(groupName)}</bdi> · ` : "";
  if (!targets) {
    tabNodes.get(origin)?.focus({ preventScroll: true });
    return notify(tr("Too many tab addresses. Unload tabs one at a time."));
  }
  if (!targets.length) return;
  show("confirmUnload",
    `<div role="alertdialog" aria-labelledby="unloadTitle" aria-describedby="unloadSummary unloadWarning">
      <h3 id="unloadTitle">${esc(prompt)}</h3>
      <p id="unloadSummary">${label}${esc(tr("Tabs to unload"))} <strong id="unloadBackgroundCount">${targets.length}</strong></p>
      <p id="unloadWarning">${esc(tr("Active and pinned tabs stay open. Unloaded tabs reload when selected. Playback stops. Unsaved changes and each unloaded tab’s back and forward history are lost."))}</p>
      <div class="actions"><button data-action="hide">${esc(tr("Cancel"))}</button>
      <button id="confirmUnloadBackground" data-unload="${origin}" class="primary">${esc(tr("Unload tabs"))}</button></div>
    </div>`, { width: 408, top: 45 });
  $("#panel .actions [data-action=hide]").focus();
  const confirm = $("#confirmUnloadBackground");
  confirm.onclick = () => {
    if (!confirm.isConnected) return;
    hide();
    const now = !awaitingTabList && state.active === id && current().url === url &&
      (!group || (group.name === groupName && groupedTabs.get(origin) === group)) &&
      backgroundTargets(id, markedOnly, group);
    if (!now || now.length !== targets.length ||
        now.some((t, i) => t.id !== targets[i].id || t.url !== targets[i].url))
      return notify(tr("Tabs changed. No tabs were unloaded."));
    if (markedOnly) clearMarks();
    send("unloadBackground", { id, targets });
  };
}
function groupTargets(origin) {
  const ids = new Set();
  if (!Number.isSafeInteger(origin) || origin <= 0 || tabIndex(origin) < 0) return ids;
  if (markedTabs.has(origin)) {
    for (const tab of state.tabs) if (!tab.pinned && markedTabs.has(tab.id)) ids.add(tab.id);
  } else if (!state.tabs[tabIndex(origin)].pinned) ids.add(origin);
  return ids;
}
function wrapDialogFocus(editor, save) {
  const close = editor.querySelector("h3 [data-action=hide]");
  editor.onkeydown = event => {
    if (event.key !== "Tab" || event.ctrlKey || event.altKey || event.metaKey) return;
    const last = save.disabled ? close : save;
    if (event.target !== (event.shiftKey ? close : last)) return;
    event.preventDefault();
    (event.shiftKey ? last : close).focus();
  };
}
function editTabGroup(origin, targets = groupTargets(origin)) {
  if (!targets.size || dragging) return;
  const unchanged = () => {
    const live = groupTargets(origin);
    return live.size === targets.size && [...targets].every(id => live.has(id));
  };
  if (!unchanged()) return notify(tr("Open tabs changed. Try again."));
  const active = state.active, count = tabGroups.size;
  const first = groupedTabs.get(targets.values().next().value);
  const common = first && [...targets].every(id => groupedTabs.get(id) === first) ? first : null;
  const title = tr("Tab group");
  const colors = {blue:tr("Blue"), teal:tr("Teal"), amber:tr("Amber"), rose:tr("Rose"), purple:tr("Purple")};
  const nameError = tr("Enter a group name of up to 40 characters.");
  const options = [...tabGroups.values()].map(g => `<option value="${g.id}">${esc(g.name)}</option>`).join("");
  const swatches = Object.entries(colors).map(([key, label]) =>
    `<input type="radio" name="tabGroupColor" value="${key}" data-group-color="${key}" title="${esc(label)}" aria-label="${esc(label)}">`
  ).join("");
  show("tabGroup", `<div id="tabGroupEditor" role="dialog" data-origin="${origin}" aria-label="${esc(title)}" aria-describedby="tabGroupNote">` +
    heading(title, false, `<span class="groupCount">${esc(tr("Selected tabs: {count}", {count:targets.size}))}</span>`) +
    `<p id="tabGroupNote">${esc(tr("Groups last only in this window. Tabs stay open and in place."))}` +
    (markedTabs.has(origin) && markedTabs.size > targets.size ? " " + esc(tr("Pinned tabs are excluded.")) : "") + "</p>" +
    '<form id="tabGroupForm"><div class="groupFields">' +
    `<label for="tabGroupChoice">${esc(tr("Group"))}</label><select id="tabGroupChoice">` +
    `<option value="new">${esc(tr("New group"))}</option>${options}</select></div>` +
    `<div class="groupFields" id="tabGroupDetails"><label for="tabGroupName">${esc(tr("Name"))}</label>` +
    '<input id="tabGroupName" class="input" autocomplete="off" dir="auto" aria-describedby="tabGroupError">' +
    `<span id="tabGroupColorLabel">${esc(tr("Color"))}</span><div role="radiogroup" aria-labelledby="tabGroupColorLabel">${swatches}</div></div>` +
    '<p role="alert" id="tabGroupError" hidden></p><div id="groupManage">' +
    `<button type="button" id="markGroup">${esc(tr("Mark group tabs"))}</button>` +
    `<button type="button" id="bookmarkGroup" aria-haspopup="dialog">${esc(tr("Bookmark group"))}</button>` +
    `<button type="button" id="unloadGroup" aria-haspopup="dialog">${esc(tr("Unload group"))}</button>` +
    `<button type="button" id="deleteGroup">${esc(tr("Delete group"))}</button></div>` +
    '<div class="actions">' +
    `<button type="button" id="removeFromGroup">${esc(tr("Ungroup"))}</button>` +
    `<button type="button" data-action="hide">${esc(tr("Cancel"))}</button>` +
    '<button type="submit" class="primary" id="saveTabGroup"></button></div></form></div>',
    {width:414, top:45});
  const editor = $("#tabGroupEditor"), form = $("#tabGroupForm"), choice = $("#tabGroupChoice");
  const name = $("#tabGroupName"), error = $("#tabGroupError"), save = $("#saveTabGroup");
  const selected = () => tabGroups.get(Number(choice.value));
  editor.isCurrent = packet => {
    if (state.active !== active || count !== tabGroups.size || tabIndex(origin) < 0 || dragging) return false;
    if (packet && packet.kind !== "state") return packet.kind !== "tabRemoved" || !targets.has(packet.id);
    return unchanged();
  };
  wrapDialogFocus(editor, save);
  function valid() {
    if (!editor.isConnected) return false;
    if (editor.isCurrent()) return true;
    hide();
    notify(tr("Open tabs changed. Try again."));
    return false;
  }
  const unload = $("#unloadGroup");
  editor.updateUnload = packet => {
    if (packet?.kind === "tabUpdated" && !common?.members.has(packet.tab.id)) return;
    if (common) {
      for (const id of common.members) {
        if (unloadablePage(state.tabs[tabIndex(id)])) {
          unload.disabled = false;
          return;
        }
      }
    }
    unload.disabled = true;
  };
  editor.updateUnload();
  unload.onclick = () => {
    if (!unload.isConnected || !common || selected() !== common || !valid() ||
        groupedTabs.get(origin) !== common) return;
    confirmUnloadBackground(active, false, common, origin);
  };
  choice.value = common ? String(common.id) : "new";
  name.oninput = () => {
    error.hidden = true;
    name.removeAttribute("aria-invalid");
  };
  choice.onchange = () => {
    const group = selected(), editing = !!group && group === common;
    name.oninput();
    $("#groupManage").hidden = !editing;
    $("#tabGroupDetails").hidden = !!group && !editing;
    name.value = group?.name || "";
    form.elements.tabGroupColor.value = group?.color || "blue";
    save.textContent = editing ? tr("Save") : group ? tr("Add to group") : tr("Create group");
    bounds();
  };
  $("#removeFromGroup").hidden = ![...targets].some(id => groupedTabs.has(id));
  $("#removeFromGroup").onclick = () => {
    if (!valid()) return;
    for (const id of targets) assignTabGroup(id, null);
    refreshGroups();
    hide();
  };
  $("#deleteGroup").onclick = () => {
    if (!common || selected() !== common || !valid()) return;
    for (const id of common.members) assignTabGroup(id, null);
    refreshGroups();
    hide();
  };
  const bookmark = $("#bookmarkGroup");
  bookmark.onclick = () => {
    if (!bookmark.isConnected || !common || selected() !== common || !valid()) return;
    if ([...targets].some(id => groupedTabs.get(id) !== common)) return notify(tr("Open tabs changed. Try again."));
    bookmarkForm("bookmarkGroup", origin, common);
  };
  $("#markGroup").onclick = () => {
    if (!common || selected() !== common || !valid()) return;
    if (collapsedGroups.delete(common.id)) refreshGroups();
    markedTabs.clear();
    for (const id of common.members) markedTabs.add(id);
    markAnchor = common.members.has(origin) ? origin : targets.values().next().value;
    drawMarks();
    hide();
  };
  form.onsubmit = event => {
    event.preventDefault();
    if (!valid()) return;
    let group = selected();
    if (choice.value === "new" || (group && group === common)) {
      const title = name.value.trim(), color = form.elements.tabGroupColor.value;
      const invalid = !title || title.length > 80 || [...title].length > 40 || /[\x00-\x1f\x7f-\x9f\ud800-\udfff]/u.test(name.value);
      const duplicate = !invalid && [...tabGroups.values()].some(g => g !== group && g.name.toLowerCase() === title.toLowerCase());
      if (invalid || duplicate) {
        error.hidden = false;
        error.textContent = invalid ? nameError : tr("That group name is already in use.");
        name.setAttribute("aria-invalid", "true");
        name.focus();
        bounds();
        return;
      }
      if (!Object.hasOwn(colors, color)) return;
      if (!group) {
        group = {id:nextGroupId++, members:new Set()};
        tabGroups.set(group.id, group);
      }
      group.name = title;
      group.color = color;
    }
    if (!group) return;
    if (group !== common) collapsedGroups.delete(group.id);
    for (const id of group === common ? common.members : targets) assignTabGroup(id, group);
    refreshGroups();
    hide();
  };
  choice.onchange();
  name.focus();
  name.select();
}
function markedTargets(cmd, fields, origin) {
  const targets = [];
  const encoder = new TextEncoder();
  let bytes = encoder.encode(JSON.stringify({cmd, ...fields, targets})).length;
  for (const tab of state.tabs) {
    if (!markedTabs.has(tab.id) || (cmd === "closeMarked" && tab.pinned)) continue;
    const target = {id:tab.id, pinned:!!tab.pinned, url:tab.url};
    bytes += (targets.length ? 1 : 0) + encoder.encode(JSON.stringify(target)).length;
    if (bytes >= 32768) {
      tabNodes.get(origin)?.focus({preventScroll:true});
      return notify(tr("Too many tab addresses. Mark fewer tabs and try again."));
    }
    targets.push(target);
  }
  return targets;
}
function canMoveMarked(step) {
  return state.tabs.some((tab, i, tabs) => {
    if (!markedTabs.has(tab.id)) return false;
    const peer = tabs[i + step];
    return peer && !!tab.pinned === !!peer.pinned && !markedTabs.has(peer.id);
  });
}
function moveMarked(fields, origin, dragged = null) {
  if (!markedTabs.has(origin)) return;
  if (!dragged) {
    tabNodes.get(origin)?.focus({preventScroll:true});
    if (!canMoveMarked(fields.direction === "left" ? -1 : 1)) return;
  }
  const targets = markedTargets("moveMarked", fields, origin);
  if (!targets?.length) return;
  if (dragged && (targets.length !== dragged.length || targets.some((t, i) =>
      t.id !== dragged[i].id || t.url !== dragged[i].url || t.pinned !== !!dragged[i].pinned))) return;
  send("moveMarked", {...fields, targets});
}
function changeMarked(action, origin) {
  if (!markedTabs.has(origin)) return;
  const close = action === "closeMarked", id = state.active;
  const cmd = close ? "closeMarked" : "pinMarked";
  const fields = close ? {id} : {pinned: action === "pinMarked"};
  const targets = markedTargets(cmd, fields, origin);
  if (!targets?.length) return;
  fields.targets = targets;
  if (!close) {
    tabNodes.get(origin)?.focus({preventScroll:true});
    if (fields.pinned !== targets.some(t => !t.pinned)) return notify(tr("Open tabs changed. Try again."));
    clearMarks();
    return send(cmd, fields);
  }
  if (targets.length >= state.tabs.length) return;
  show("confirmMarked",
    `<div role="alertdialog" aria-labelledby="markedTitle" aria-describedby="markedSummary">
      <h3 id="markedTitle">${esc(tr("Close marked tabs?"))}</h3>
      <p id="markedSummary">${esc(tr("Tabs to close: {count}. Pinned tabs stay open. Unsaved changes may be lost.", {count:targets.length}))}</p>
      <div class="actions"><button data-action="hide">${esc(tr("Cancel"))}</button>
      <button id="confirmMarked" data-origin="${origin}" class="primary">${esc(tr("Close tabs"))}</button></div>
    </div>`, {width:388, top:45});
  const confirm = $("#confirmMarked"), cancel = $("#panel .actions [data-action=hide]");
  cancel.focus();
  confirm.closest('[role="alertdialog"]').onkeydown = e => {
    if (e.key !== "Tab" || e.altKey || e.metaKey || e.ctrlKey) return;
    e.preventDefault();
    (e.target === cancel ? confirm : cancel).focus();
  };
  // Keep the snapshot on this dialog only. Background title and icon updates are harmless.
  confirm.isCurrent = () => {
    if (id !== state.active || targets.length >= state.tabs.length) return false;
    let i = 0;
    for (const tab of state.tabs) {
      if (!markedTabs.has(tab.id) || tab.pinned) continue;
      const target = targets[i++];
      if (!target || tab.id !== target.id || tab.url !== target.url) return false;
    }
    return i === targets.length;
  };
  confirm.onclick = () => {
    if (!confirm.isConnected) return;
    const valid = confirm.isCurrent();
    hide();
    if (!valid) return notify(tr("Open tabs changed. Try again."));
    clearMarks();
    send(cmd, fields);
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
  const confirm = $("#confirmTabs");
  confirm.onclick = () => {
    if (!confirm.isConnected || targets.some(hiddenMember)) return;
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
function focusBrowserControl(cmd) {
  // Don't discard a form or bypass a confirmation to change focus.
  if (panel && !["suggest", "scope", "sitePreview", "menu"].includes(panel)) {
    if (!pop.contains(document.activeElement))
      pop.querySelector("input:enabled, button:enabled")?.focus();
    return;
  }
  if (panel) hide();
  if (cmd === "focusToolbar") {
    $$("nav button:enabled").find(node => node.getClientRects().length)?.focus();
  } else if (cmd === "focusMenu") {
    $("#menu").focus();
  } else if (state.home) {
    query.focus();
  } else if (hasState && !current().sleeping) {
    send("focusPage", {id:state.active});
  }
}
function action(cmd, id) {
  if (cmd === "focusToolbar" || cmd === "focusMenu" || cmd === "focusContent") return focusBrowserControl(cmd);
  if (cmd === "sharePage") return sharePage(panel === "site" ? $("#site") : $("#menu"));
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
  if (cmd === "recentTabs") return showRecentTabs(panel === "tabs");
  if (cmd === "tabs" && panel === "recentTabs") {
    const origin = $("#recentTabs").tabSearch;
    if (origin) return showTabSearch(origin.query, origin.mode);
  }
  if (cmd === "tabGroup") {
    const targets = $("#tabContext")?.groupTargets;
    hide();
    return editTabGroup(id, targets);
  }
  hide();
  switch (cmd) {
    case "hide":
      break;
    case "goHome":
      send("goHome");
      break;
    case "downloads":
      if (isWindows) send(cmd);
      else downloads();
      break;
    case "menu":
      menu();
      break;
    case "readingList":
      showReadingList();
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
    case "bookmarkMarked":
    case "bookmarkAll":
    case "addBookmark":
    case "editBookmark":
      bookmarkForm(cmd, id);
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
    case "performance":
      showPerformance();
      break;
    case "siteSearch":
      showSiteSearch();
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
    case "markTab":
      markTab(id, false);
      break;
    case "clearMarks":
      clearMarks();
      tabNodes.get(id)?.focus({preventScroll:true});
      break;
    case "unloadMarked":
      if (markedTabs.has(id)) confirmUnloadBackground(state.active, true);
      break;
    case "pinMarked":
    case "unpinMarked":
    case "closeMarked":
      changeMarked(cmd, id);
      break;
    case "moveMarkedLeft":
    case "moveMarkedRight":
      moveMarked({direction:cmd === "moveMarkedLeft" ? "left" : "right"}, id);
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
    case "retry":
      if (canRetry(current())) send("retry", {id:state.active, token:state.retry});
      break;
    case "reload":
      if (state.home) {
        resetSearchField(addr);
        resetSearchField(query);
        $("#qclear").hidden = true;
        addr.focus();
        break;
      }
    default:
      send(cmd, { id });
  }
}
let scopeView = null, composingField = null;
const scopeChoices = [
  {id:"tabs", title:"Search tabs", glyph:"tabs"},
  {id:"bookmarks", title:"Bookmarks", glyph:"star"},
  {id:"history", title:"History", glyph:"history"},
  {id:"reading", title:"Reading list", glyph:"book"},
];
function localScope(value) {
  if (value === "@") return {kind:"picker", term:""};
  const match = /^\s*@(tabs|bookmarks|history|reading)(?=\s|$)/i.exec(value);
  return match && { kind: match[1].toLowerCase(), term: value.slice(match[0].length).trim() };
}
function clearScope() {
  if (!scopeView) return;
  if (scopeView.kind === "site") scopeView.input.removeAttribute("aria-describedby");
  for (const name of ["role", "aria-controls", "aria-expanded", "aria-autocomplete", "aria-activedescendant"])
    scopeView.input.removeAttribute(name);
  scopeView = null;
}
function scopedLinks({kind, term}, scan = null, refresh = false) {
  if (kind === "reading") {
    // Reuse validated entries only while typing against the same snapshot.
    // A submission has no scan and always rechecks the live list.
    const last = scan && scopeView?.scan;
    const entries = last?.reading && last.source === db.reading ? last.reading : readingEntries();
    if (scan) Object.assign(scan, {source:db.reading, reading:entries});
    return readingMatches(entries, term).slice(0, 7);
  }
  const tabs = kind === "tabs", stars = kind === "bookmarks", q = term.toLowerCase();
  const source = tabs ? state.tabs : stars ? db.stars : db.history;
  // A longer query cannot match a previously rejected row. Keep at most
  // seven indices and the unexamined suffix, only while this popup is open.
  // Recheck submissions independently, including the URL safety checks.
  // Compact tab edits mutate this array in place. Its revision changes for
  // every insertion, move, update and close, but not for a simple selection.
  const revision = tabs ? state.revision : stars ? libraryRevision : historyRevision;
  const previous = scan && (tabs || !refresh) && scopeView?.kind === kind && scopeView.scan;
  let last, prefixes;
  if (previous && previous.source === source && previous.revision === revision && previous.labels === translations) {
    // Keep a short trail for Backspace. Copy indices only, never a chain
    // of popup objects, and discard it as soon as the source changes.
    prefixes = previous.prefixes;
    last = previous;
    while (last && !q.startsWith(last.q)) last = prefixes?.pop();
    if (last && source.length >= 128 && last.q.length < q.length && last.q.length <= 128) {
      prefixes ??= [];
      if (prefixes.length === 12) prefixes.shift();
      prefixes.push({q:last.q, hits:last.hits, next:last.next});
    }
  }
  if (scan) Object.assign(scan, {source, revision, labels: translations, q, hits: [], next: source.length, prefixes});
  // Translate each bookmark root once per scan, without indexing the whole library.
  const roots = stars && new Map(), links = [];
  let cursor = last?.next ?? 0, hit = 0;
  while ((last && hit < last.hits.length) || cursor < source.length) {
    const index = last && hit < last.hits.length ? last.hits[hit++] : cursor++;
    const link = source[index];
    let path = "";
    if (stars) {
      const group = link.group || "bookmark_bar";
      path = roots.get(group);
      if (path === undefined) {
        path = pathOf({group});
        if (roots.size < 3) roots.set(group, path);
      }
      if (link.folders?.length) path += " / " + link.folders.join(" / ");
    }
    if (q && ![link.title, link.url, path].join(" ").toLowerCase().includes(q)) continue;
    if (tabs) {
      if (!Number.isSafeInteger(link.id) || link.id <= 0) continue;
    } else {
      // Never pass a malformed imported address to the native web-search fallback.
      if (!/^https?:\/\//i.test(link.url) || /[\x00-\x1f\x7f]/.test(link.url)) continue;
      try {
        const url = new URL(link.url);
        if (!url.hostname || url.username || url.password) continue;
      } catch { continue; }
    }
    const title = (link.title || link.url || tr("New tab")) +
      (tabs && link.sleeping ? tr(" · Loads when selected") : "");
    links.push({ id: tabs ? link.id : null, url: link.url, title, path });
    if (scan) scan.hits.push(index);
    if (links.length === 7) {
      if (scan) scan.next = index + 1;
      break;
    }
  }
  return links;
}
function markScope(index) {
  const options = $$("#scopeResults [role=option]");
  if (!options.length) return;
  scopeView.index = (index + options.length) % options.length;
  scopeView.lost = false;
  options.forEach((row, i) => {
    row.classList.toggle("chosen", i === scopeView.index);
    row.setAttribute("aria-selected", i === scopeView.index);
  });
  const row = options[scopeView.index];
  scopeView.input.setAttribute("aria-activedescendant", row.id);
  row.scrollIntoView({block:"nearest"});
}
function sameDestination(a, b) {
  return a.id === b.id && a.url === b.url && a.path === b.path;
}
function chooseScope(view, index, follow) {
  if (!view || view !== scopeView || view.input === composingField) return;
  if (view.input.value !== view.raw || view.active !== state.active) return hide();
  if (view.more && index === view.items.length) {
    hide();
    if (view.kind === "reading") return showReadingList(view.term);
    list(view.kind === "bookmarks" ? "stars" : view.kind);
    const filter = $("#filter");
    filter.value = view.term;
    filter.oninput();
    return;
  }
  const item = view.items[index];
  if (!item) return;
  if (view.kind === "picker") {
    const {input} = view;
    input.value = "@" + item.id + " ";
    input.focus();
    input.setSelectionRange(input.value.length, input.value.length);
    return suggestions(input);
  }
  if (!scopedLinks(view).some(current => sameDestination(current, item))) {
    showScope(view.input, view, view);
    return;
  }
  if (item.id == null) return follow(item.url);
  hide();
  editing = false;
  view.input.blur();
  send("select", {id: item.id});
}
function showScope(input, {kind, term}, previous = null) {
  const tabs = kind === "tabs", stars = kind === "bookmarks", reading = kind === "reading";
  const picker = kind === "picker", choice = scopeChoices.find(item => item.id === kind);
  const scan = picker ? null : {};
  const items = picker ? scopeChoices : scopedLinks({kind, term}, scan, !!previous);
  const more = !picker && items.length > 6;
  if (more) items.pop();
  const view = { input, kind, term, items, more, scan, raw: input.value, active: state.active,
    index: -1, lost: previous?.lost || false };
  const r = (input === addr ? $("#omni") : $("#search")).getBoundingClientRect();
  if (stars || kind === "history") {
    const prior = scopeView, anchor = prior?.anchor;
    Object.assign(view, {anchor:r, width:innerWidth, height:innerHeight});
    // Reuse only during edits. Snapshot refreshes rebuild and reconcile the
    // highlighted destination below, including its full bookmark path.
    if (!previous && prior?.kind === kind && prior.input === input && prior.active === view.active &&
        prior.scan.source === scan.source && prior.scan.revision === scan.revision && prior.scan.labels === translations &&
        prior.width === innerWidth && prior.height === innerHeight && anchor.left === r.left &&
        anchor.width === r.width && anchor.bottom === r.bottom && prior.more === more &&
        prior.items.length === items.length && items.every((item, i) =>
          sameDestination(item, prior.items[i]) && item.title === prior.items[i].title)) {
      pop.firstElementChild.scrollTop = 0;
      if (prior.index >= 0) {
        const chosen = $("#scopeResults").children[prior.index];
        chosen.classList.remove("chosen");
        chosen.setAttribute("aria-selected", "false");
        input.removeAttribute("aria-activedescendant");
      }
      // Click handlers capture this object. Keep their query and More action current.
      Object.assign(prior, view);
      return;
    }
  }
  const label = picker ? tr("Search in Luma") : tr(choice.title);
  const empty = tabs ? tr("No matching tabs") : stars ? tr("No matching bookmarks") :
    reading ? tr("No matching reading list entries") : tr("No matching history entries");
  const rows = items.map((item, i) => {
    const attrs = `class="row" id="scopeItem${i}" role="option" aria-selected="false" tabindex="-1"`;
    if (picker) return `<button ${attrs} data-scope-key="${item.id}">${icon(item.glyph)}` +
      `<span class="ellipsis">${esc(tr(item.title))}</span><kbd>@${item.id}</kbd></button>`;
    const target = tabs ? `data-select="${item.id}"` : `data-go="${esc(item.url)}"`;
    const prefix = reading ? (item.read ? tr("Read") : tr("Unread")) : item.path;
    const detail = prefix ? prefix + " · " + item.url : item.url;
    return `<button ${attrs} ${target}>` + icon(choice.glyph) +
      `<span class="ellipsis">${esc(item.title)}<small>${esc(detail)}</small></span></button>`;
  }).join("");
  const space = Math.max(72, innerHeight - r.bottom - 30);
  const compact = picker && input === query && space < 172 && r.width >= 380;
  show("scope", `<div id="scopeBox"${compact ? ' class="compactPicker"' : ""} style="max-height:${space}px"><div id="scopeLabel">${esc(label)}</div>` +
    `<div id="scopeResults" role="listbox" aria-labelledby="scopeLabel" data-scope="${kind}">${rows}` +
    (more ? `<button class="moreBookmarks" role="option" tabindex="-1" aria-selected="false" id="scopeMore">${esc(tr("Show all matches"))}</button>` : "") +
    "</div>" + (items.length ? "" : `<p id="scopeEmpty" role="status">${esc(empty)}</p>`) + "</div>",
    {left:r.left, width:r.width, top:r.bottom + 3});
  scopeView = view;
  input.setAttribute("role", "combobox");
  input.setAttribute("aria-autocomplete", "list");
  input.setAttribute("aria-expanded", "true");
  input.setAttribute("aria-controls", "scopeResults");
  const results = $("#scopeResults");
  results.onmousedown = e => e.preventDefault();
  results.oncontextmenu = e => {
    e.preventDefault();
    e.stopPropagation();
  };
  results.onclick = results.onauxclick = e => {
    e.stopPropagation();
    const row = e.target.closest("[role=option]");
    if (row && (e.button === 0 || e.button === 1))
      chooseScope(view, [...results.children].indexOf(row), url => followLink(e, row, url));
  };
  if (previous && previous.index >= 0) {
    const chosen = previous.items[previous.index];
    const index = chosen ? items.findIndex(link => sameDestination(link, chosen)) : more ? items.length : -1;
    if (index >= 0) markScope(index);
    else view.lost = true;
  }
}
function siteKeyword(text) {
  return /^\s*@([a-z][a-z0-9_-]{0,23})(?=\s|$)/i.exec(text)?.[1].toLowerCase();
}
function siteIntent(input) {
  if (!input.shortcut && !db.site_search?.length) return null;
  const keyword = siteKeyword(input.value);
  if (input.shortcut && keyword !== input.shortcut.keyword) input.shortcut = null;
  if (!keyword || !validSiteKey(keyword)) return null;
  const matches = siteEntries().filter(site => site?.keyword === keyword);
  if (!matches.length && !input.shortcut) return null;
  // Remember a removed or retargeted keyword even after Escape. The user
  // must change the keyword before the text can be sent anywhere else.
  const template = matches.length === 1 ? matches[0].template : null;
  const stale = !!input.shortcut && (input.shortcut.stale || template !== input.shortcut.template);
  const host = !stale && siteHost(template);
  input.shortcut = {keyword, template:host ? template : null, stale:!host};
  const term = input.value.trimStart().slice(keyword.length + 1).trim();
  return {keyword, template, host, term};
}
function showSitePreview(input, site) {
  const {host, term, keyword, template} = site;
  const invalid = !host || !term || /[\x00-\x1f\x7f-\x9f]/.test(term) || siteSize(term) > 8192;
  const hint = !host ? tr("Check the search shortcut and try again.") :
    !term ? tr("Enter a search term.") : invalid ? tr("Shorten the search term or remove control characters.") :
    tr("Press Enter to search");
  const r = (input === addr ? $("#omni") : $("#search")).getBoundingClientRect();
  show("sitePreview", '<button class="row" id="siteSearchPreview"' + (invalid ? " disabled" : "") + '>' +
    icon("search") + '<span><strong id="siteSearchHost" dir="ltr">' + esc(host || "@" + keyword) +
    '</strong><small>' + esc(hint) + '</small></span></button>', {left:r.left, top:r.bottom + 3, width:r.width});
  const button = $("#siteSearchPreview");
  const view = scopeView = {kind:"site", input, raw:input.value, active:state.active};
  input.setAttribute("aria-describedby", button.id);
  if (!invalid) {
    button.setAttribute("aria-keyshortcuts", "Enter Alt+Enter");
    button.title = tr("New tab") + (isMac ? " (⌥↵)" : " (Alt+Enter)");
  }
  button.onmousedown = e => e.preventDefault();
  button.onclick = e => view.submit(e.altKey);
  view.submit = other => {
    if (scopeView !== view || !button.isConnected || button.disabled || composingField === input ||
        view.raw !== input.value || view.active !== state.active) return;
    const latest = siteIntent(input);
    if (!latest?.host || latest.template !== template) return hide();
    hide();
    editing = false;
    document.activeElement?.blur();
    send("siteSearch", {keyword, template, query:term, other});
  };
}
// Only typed input may open a local panel. Never interpret the text as an
// arbitrary command, and never send a misspelled internal address to search.
const localPanels = [
  ["settings", "Settings", "settings", "settings"],
  ["bookmarks", "Bookmarks", "star", "stars"],
  ["history", "History", "history", "history"],
  ["tabs", "Search tabs", "tabs", "tabs"],
  ["downloads", "Downloads", "download", "downloads"],
  ["reading-list", "Reading list", "book", "readingList"],
  ["about", "About Luma", "info", "about"],
];
function panelAddress(value) {
  return /^\s*luma:/i.test(value);
}
function showLocalPanels(input) {
  const raw = input.value, active = state.active;
  const prefix = raw.trim().toLowerCase().replace(/^luma:\/{0,2}$/, "luma://");
  const items = localPanels.filter(([name]) => {
    const address = "luma://" + name;
    return address.startsWith(prefix) || address + "/" === prefix;
  });
  const r = (input === addr ? $("#omni") : $("#search")).getBoundingClientRect();
  const rows = items.map(([name, label, glyph], i) =>
    '<button class="row" id="localPanel' + i + '" role="option" aria-selected="false" tabindex="-1">' +
    icon(glyph) + '<span class="ellipsis">' + esc(tr(label)) + '<small dir="ltr">luma://' + name +
    '</small></span></button>').join("");
  show("scope", '<div id="scopeBox" style="max-height:' + Math.max(72, innerHeight - r.bottom - 30) + 'px">' +
    '<div id="scopeResults" role="listbox" aria-label="Luma" data-scope="internal">' + rows + '</div>' +
    (items.length ? "" : '<p role="status">' + esc(tr("Address unavailable")) + '</p>') + '</div>',
    {left:r.left, top:r.bottom + 3, width:r.width});
  const results = $("#scopeResults");
  const view = scopeView = {kind:"internal", input, raw, active, items, index:-1};
  input.setAttribute("role", "combobox");
  input.setAttribute("aria-autocomplete", "list");
  input.setAttribute("aria-expanded", "true");
  input.setAttribute("aria-controls", results.id);
  results.onmousedown = e => e.preventDefault();
  results.onclick = e => {
    e.stopPropagation();
    const row = e.target.closest("[role=option]");
    if (row) view.open([...results.children].indexOf(row));
  };
  view.open = index => {
    if (!items[index] || scopeView !== view || !results.isConnected || state.active !== active ||
        composingField === input || input.value !== raw) return;
    resetSearchField(input, input === addr ? current().url || "" : "");
    if (input === query) $("#qclear").hidden = true;
    input.blur();
    const cmd = items[index][3];
    action(cmd);
    if (cmd === "settings") $("#settingsSearch").focus();
    if (cmd === "about") $("#panel [data-action=hide]").focus();
  };
}
// Parse on every submission too. Escape can hide the popup without clearing the input.
function scopeKey(input, key, other = false) {
  if (panelAddress(input.value)) {
    if (scopeView?.kind !== "internal" || scopeView.input !== input || scopeView.raw !== input.value ||
        scopeView.active !== state.active) showLocalPanels(input);
    if (key === "Enter") {
      if (scopeView.index >= 0 || scopeView.items.length === 1) scopeView.open(Math.max(0, scopeView.index));
    } else if (key === "ArrowDown") markScope(scopeView.index + 1);
    else markScope(scopeView.index < 0 ? -1 : scopeView.index - 1);
    return true;
  }
  const scope = localScope(input.value);
  if (!scope) {
    const site = siteIntent(input);
    if (site) {
      const row = $("#siteSearchPreview");
      if (!row || scopeView?.input !== input || scopeView.raw !== input.value || scopeView.active !== state.active)
        showSitePreview(input, site);
      else if (key === "Enter") scopeView.submit(other);
      else row.classList.add("chosen");
      return true;
    }
    if (scopeView) hide();
    return false;
  }
  if (!scopeView || scopeView.input !== input || scopeView.raw !== input.value) showScope(input, scope);
  if (key === "Enter") {
    if (!scopeView.lost) chooseScope(scopeView, Math.max(0, scopeView.index), url => go(url, other));
  } else if (key === "ArrowDown") markScope(scopeView.index + 1);
  else markScope(scopeView.index < 0 ? -1 : scopeView.index - 1);
  return true;
}
function refreshSuggestions(change) {
  if (scopeView) {
    const view = scopeView;
    if (view.input.value !== view.raw || view.active !== state.active) return hide();
    if (view.kind === "internal") {
      if (change === "locale") showLocalPanels(view.input);
      return;
    }
    if (view.kind === "site") {
      if (change === "library" || change === "locale") showSitePreview(view.input, siteIntent(view.input));
      return;
    }
    if ((change === "state" && view.kind === "tabs") ||
        (change === "library" && view.kind !== "tabs") || change === view.kind || change === "locale")
      showScope(view.input, view, view);
  } else if (panel === "suggest" && change !== "state") {
    const input = pop.firstElementChild?.suggestionState?.input;
    if (!input) return;
    const prior = marked, url = pop.querySelector(".chosen")?.dataset.go;
    suggestions(input);
    if (prior < 0 || panel !== "suggest") return;
    const rows = $$("#panel [data-go]");
    marked = prior === 0 ? 0 : rows.findIndex((row, i) => i > 0 && row.dataset.go === url);
    rows[marked]?.classList.add("chosen");
  }
}
// Allocate only the rows actually shown, up to one query and six matches.
// Detached buttons keep the static icons but no query, URL, title or search index.
let suggestionPool, awaitingTabList = false;
function trimSuggestions(keep = 0) {
  while (pop.childElementCount > keep) {
    const row = suggestionPool[pop.childElementCount - 1];
    if (row.parentNode !== pop) row.parentNode.remove();
    row.remove();
    row.removeAttribute("data-go");
    row.className = "row";
    const label = row.lastElementChild;
    label.firstChild.textContent = "";
    label.lastChild.textContent = "";
  }
  if (!keep) suggestionPool[0].suggestionState = null;
}
function switchButton(row, {id, url, sleeping}) {
  const button = document.createElement("button");
  const label = tr("Switch to this tab");
  button.className = "switchTab";
  button.innerHTML = icon(sleeping ? "sleep" : "tabs") + "<span>" + esc(label) + "</span>";
  button.title = label + (sleeping ? tr(" · Loads when selected") : "");
  button.setAttribute("aria-label", button.title + " · " + url);
  button.switchTarget = {id, url, sleeping, locale};
  button.onmousedown = e => e.preventDefault();
  const choose = other => {
    if (!button.isConnected || panel !== "suggest" || row.dataset.go !== url) return;
    const view = pop.firstElementChild.suggestionState;
    const tab = state.tabs[tabIndex(id)];
    if (!view || view.input.value !== pop.firstElementChild.dataset.go || composingField === view.input ||
        view.index.targets?.get(url)?.id !== id || !tab || tab.id === state.active ||
        tab.busy || tab.url !== url || tab.sleeping !== sleeping) return;
    if (other) return go(url, true);
    hide();
    editing = false;
    view.input.blur();
    send("select", {id});
  };
  button.onclick = e => choose(e.altKey);
  button.onkeydown = e => {
    if (e.isComposing || e.ctrlKey || e.metaKey || !button.isConnected) return;
    if (e.altKey) {
      if (e.key === "Enter") {
        e.preventDefault();
        choose(true);
      }
      return;
    }
    if (e.key !== "Escape" && !(e.key === "Tab" && e.shiftKey)) return;
    e.preventDefault();
    e.stopPropagation();
    const input = pop.firstElementChild.suggestionState.input;
    if (e.key === "Escape") hide();
    input.focus();
  };
  return button;
}
function matchOpenTabs({rows, index}) {
  // Keep one lookup table per popup. Exact URLs include the query and fragment.
  // Prefer the first ready copy over a sleeping one, even in a collapsed group.
  if (!rows.length || (state.tabs.length < 2 && !index.switches)) return;
  if (!index.targets && !awaitingTabList) {
    const targets = index.targets = new Map();
    for (const tab of state.tabs) {
      if (tab.id === state.active || !tab.url || tab.busy || !Number.isSafeInteger(tab.id) || tab.id <= 0) continue;
      const prior = targets.get(tab.url);
      if (!prior || (prior.sleeping && !tab.sleeping)) targets.set(tab.url, tab);
    }
  }
  for (let i = 0; i < rows.length; i++) {
    const {url} = rows[i], target = index.targets?.get(url);
    if (!target && !index.switches) continue;
    const row = suggestionPool[i + 1], box = row.parentNode;
    const action = box !== pop && box.lastElementChild, old = action?.switchTarget;
    if (target && old && old.id === target.id && old.url === url && old.sleeping === target.sleeping &&
        old.locale === locale) continue;
    if (!target || !plainWebAddress(url)) {
      if (action) box.replaceWith(row);
    } else if (action) action.replaceWith(switchButton(row, target));
    else {
      const pair = document.createElement("div");
      pair.className = "switchResult";
      row.replaceWith(pair);
      pair.append(row, switchButton(row, target));
      index.switches = true;
    }
  }
}
function updateSuggestionTabs() {
  const view = pop.firstElementChild?.suggestionState;
  if (!view) return;
  view.index.targets = null;
  matchOpenTabs(view);
}
function drawSuggestions(view, prior) {
  const {input, rows} = view;
  const pool = suggestionPool ??= [];
  const count = rows.length + 1;
  if (prior) {
    pop.querySelector(".chosen")?.classList.remove("chosen");
    trimSuggestions(count);
  } else pop.replaceChildren();
  if (pool.length < count) {
    const query = pool.length ? "" :
      '<button class="row" data-query>' + icon("search") + '<span class="ellipsis"><bdi></bdi></span></button>';
    const link = '<button class="row">' + icon("history") + '<span class="ellipsis"> <small></small></span></button>';
    const missing = query + link.repeat(count - Math.max(1, pool.length));
    if (!pool.length) {
      pop.innerHTML = missing;
      pool.push(...pop.children);
    } else {
      const template = document.createElement("template");
      template.innerHTML = missing;
      pool.push(...template.content.children);
    }
  }
  const first = pool[0], label = first.lastElementChild;
  first.dataset.go = input.value;
  label.firstChild.textContent = input.value;
  if (prior?.engine !== searchEngine) {
    let suffix = " — " + searchEngine.label;
    if (searchEngine.host || !searchEngine.value) {
      suffix = document.createElement("small");
      suffix.dir = "ltr";
      suffix.textContent = searchEngine.label;
    }
    label.replaceChildren(label.firstChild, suffix);
  }
  for (let i = 0; i < rows.length; ++i) {
    const link = rows[i], row = pool[i + 1];
    if (link === prior?.rows[i]) continue;
    row.dataset.go = link.url;
    row.lastElementChild.firstChild.data = link.title ?? "";
    row.lastElementChild.lastChild.textContent = link.url;
  }
  for (let i = pop.childElementCount; i < count; ++i) pop.append(pool[i]);
  matchOpenTabs(view);
}
function suggestions(input) {
  if (panelAddress(input.value)) {
    input.shortcut = null;
    return showLocalPanels(input);
  }
  const scope = localScope(input.value);
  const site = siteIntent(input);
  if (scope) return showScope(input, scope);
  if (site) return showSitePreview(input, site);
  marked = -1;
  const q = input.value.trim().toLowerCase();
  if (!q) {
    hide();
    return;
  }
  // Keep normalized text only as long as this suggestion popup lives. The
  // host replaces entire arrays when bookmarks or history change.
  const first = panel === "suggest" && pop.firstElementChild;
  const prior = first?.suggestionState;
  const index = prior?.index ?? { sources: new WeakMap(), remaining: 512 * 1024 };
  const seen = new Set(), rows = [];
  for (const source of [db.stars, db.history]) {
    let cache = index.sources.get(source);
    if (!cache) {
      cache = {keys:[], matches:null, term:""};
      index.sources.set(source, cache);
    }
    const keys = cache.keys;
    // A complete earlier scan also covers narrower queries, including
    // duplicate addresses whose different titles may start matching later.
    const subset = cache.matches && q.includes(cache.term) ? cache.matches : null;
    const count = subset ? subset.length : source.length;
    const matches = [];
    for (let j = 0; j < count; ++j) {
      const i = subset ? subset[j] : j;
      const link = source[i];
      let text = keys[i];
      if (text === undefined) {
        text = (link.title + " " + link.url).toLowerCase();
        if (keys.length === i && i < 8192 && text.length <= index.remaining) {
          keys.push(text);
          index.remaining -= text.length;
        }
      }
      if (!text.includes(q)) continue;
      if (matches.length <= 64) matches.push(i);
      if (seen.has(link.url)) continue;
      seen.add(link.url);
      rows.push(link);
      if (rows.length === 6) break;
    }
    if (rows.length === 6) break;
    if (matches.length <= 64 && q.length <= 256 && (!subset || subset.length > matches.length)) {
      cache.matches = matches;
      cache.term = q;
    }
  }
  const r = (input === addr ? $("#omni") : $("#search")).getBoundingClientRect();
  // The single-line query can change without touching the six result rows.
  if (prior && prior.engine === searchEngine && prior.locale === locale && prior.input === input &&
      prior.width === r.width && prior.left === r.left &&
      prior.bottom === r.bottom && prior.height === innerHeight && prior.rows.length === rows.length &&
      rows.every((link, i) => link === prior.rows[i])) {
    first.dataset.go = input.value;
    first.lastElementChild.firstChild.textContent = input.value;
    pop.querySelector(".chosen")?.classList.remove("chosen");
    pop.scrollTop = 0;
    return;
  }
  const view = {
    input, rows, index, locale, engine:searchEngine, left:r.left, width:r.width, bottom:r.bottom, height:innerHeight
  };
  show("suggest", () => drawSuggestions(view, prior),
    { left: r.left, width: r.width, top: r.bottom + 3 });
  pop.firstElementChild.suggestionState = view;
}
let preparation = null;
function cancelPreparation(field) {
  if (!preparation || (field && field !== preparation.field)) return;
  const {id, inherited} = preparation;
  preparation = null;
  if (!inherited || (id === state.active && blankTab())) send("cancelPrepare", {id});
}
function blankTab() {
  // Home can also cover a live page reachable with Forward.
  if (!hasState || !state.home || state.forward) return false;
  const tab = current();
  return tab.id === state.active && tab.url === "" && !tab.busy && !tab.sleeping;
}
function prepareInput(field, composing) {
  if (!isWindows || (db.prepare_new_tabs !== true && !preparation?.inherited) || document.activeElement !== field) return;
  const text = field.value.trimStart();
  if (!text || text.startsWith("@") || panelAddress(text) || !blankTab()) return cancelPreparation(field);
  // With both options enabled the host reuses the same view, or prepares
  // one for this draft if the earlier reservation has already expired.
  if (db.prepare_new_tabs !== true || (preparation && !preparation.inherited) || composing || composingField === field) return;
  preparation = { id: state.active, field };
  send("preparePage", { id: state.active });
}
for (const field of [addr, query]) {
  field.onfocus = () => {
    if ((scopeView && scopeView.input !== field) ||
        (panel === "suggest" && pop.firstElementChild?.suggestionState?.input !== field)) hide();
    if (field === addr) editing = true;
  };
  field.addEventListener("compositionstart", () => { composingField = field; });
  field.addEventListener("blur", () => cancelPreparation(field));
  field.addEventListener("compositionend", e => {
    if (composingField === field) composingField = null;
    if (e.data) prepareInput(field);
  });
  field.oninput = e => {
    prepareInput(field, e?.isComposing);
    $("#qclear").hidden = !query.value;
    suggestions(field);
  };
  field.onkeydown = (e) => {
    if (e.isComposing || e.keyCode === 229 || composingField === field) return;
    // Holding Enter after choosing a keyword must not also open its first match.
    if (e.key === "Enter" && e.repeat && scopeView) return e.preventDefault();
    const arrow = (e.key === "ArrowDown" || e.key === "ArrowUp") &&
      !e.ctrlKey && !e.metaKey && !e.shiftKey && !e.altKey;
    if ((arrow || e.key === "Enter") && scopeKey(field, e.key, e.altKey)) {
      e.preventDefault();
      return;
    }
    const rows = $$("#panel [data-go]");
    if (e.key === "Tab" && !e.shiftKey && !e.altKey && !e.ctrlKey && !e.metaKey &&
        panel === "suggest" && marked > 0 && rows[marked]?.nextElementSibling?.classList.contains("switchTab")) {
      e.preventDefault();
      rows[marked].nextElementSibling.focus();
      return;
    }
    if (["ArrowDown", "ArrowUp"].includes(e.key) && panel === "suggest") {
      e.preventDefault();
      marked = (marked + (e.key === "ArrowDown" ? 1 : -1) + rows.length) % rows.length;
      rows.forEach((x, i) => x.classList.toggle("chosen", i === marked));
      rows[marked]?.scrollIntoView({ block: "nearest" });
      return;
    }
    if (e.key === "Enter") {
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
$("#qgo").onclick = () => {
  if (composingField !== query && !scopeKey(query, "Enter")) go(query.value);
};
$("#qclear").onclick = () => {
  resetSearchField(query);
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
  const page = shareSource();
  show(
    "site",
    '<div id="pageAddress">' + heading(tr("Page address")) +
      '<p dir="ltr">' + esc(page?.origin || tr("Address unavailable")) + '</p>' +
      item("duplicate", tr("Copy address"), "copy", "", page ? "" : "disabled") + shareItem(page) + '</div>',
    { left: $("#omni").offsetLeft },
  );
  const info = $("#pageAddress");
  info.current = () => info.isConnected && shareCurrent(page);
  const copy = info.querySelector("[data-action=copy]");
  (copy.disabled ? info.querySelector("[data-action=hide]") : copy).focus();
  copy.onclick = e => {
    e.stopPropagation();
    if (!info.current()) return;
    const ok = copyPageAddress(page.url);
    hide();
    $("#site").focus();
    notify(ok ? tr("Address copied.") : tr("Could not copy the address."));
  };
};
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape" && !e.isComposing && composingField !== e.target) {
    const search = panel === "settings" && $("#settingsSearch");
    if (search?.value) {
      e.preventDefault();
      search.value = "";
      search.oninput();
      search.focus();
      return;
    }
    cancelPreparation();
    if (panel === "find") closeFind();
    else if (panel) hide();
    else if (e.target === addr) {
      resetSearchField(addr, current().url);
      addr.select();
    } else if (current().busy) send("stop");
  }
  if (e.key === "Enter" && panel === "pin" && e.target.tagName === "INPUT") $("#save").click();
  if (e.key === "Enter" && e.target.getAttribute("role") === "button") e.target.click();
});
let pendingTabClick = 0, draggedMarks = null;
document.addEventListener("mousedown", (e) => {
  pendingTabClick = 0;
  // Match the nearest button first so edit/remove controls inside a link
  // remain independent. Preserve focus, popup and draft across repeated opens.
  if (backgroundClick(e)) {
    e.preventDefault();
    return;
  }
  const item = e.target.closest("[data-tab]");
  if (item && e.target.closest("[data-group-toggle]")) {
    e.preventDefault();
    return;
  }
  if (e.button === 1 && item) {
    e.preventDefault();
    send("close", { id: +item.dataset.tab });
    return;
  }
  if (e.button !== 0 || (item && isMac && e.ctrlKey)) return;
  if (panel && !e.target.closest("#panel,[data-action],#omni,#search")) hide();
  if (item && !e.target.closest("[data-close]")) {
    if (e.shiftKey || (isMac ? e.metaKey : e.ctrlKey)) {
      e.preventDefault();
      markTab(+item.dataset.tab, e.shiftKey);
      return;
    }
    // A plain click on the group selects one tab, but a drag keeps every mark.
    if (markedTabs.size > 1 && markedTabs.has(+item.dataset.tab)) {
      pendingTabClick = +item.dataset.tab;
      return;
    }
    clearMarks();
  }
  if (e.target.closest("#drag") || e.target.id === "strip") {
    if (e.detail === 2) send("maximize");
    else send(e.clientY < 5 && !state.max ? "topResize" : "drag");
  } else if (item && !e.target.closest("[data-close]") && +item.dataset.tab !== state.active) {
    send("select", { id: +item.dataset.tab });
  }
});
document.addEventListener("click", (e) => {
  if (pendingTabClick) {
    const id = pendingTabClick;
    pendingTabClick = 0;
    if (+e.target.closest("[data-tab]")?.dataset.tab === id && !e.target.closest("[data-close]")) {
      clearMarks();
      if (id !== state.active) send("select", {id});
      return;
    }
  }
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
    followLink(e, target);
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
// Linux can paste the primary selection at middle-button release even
// when mousedown did not focus the link. The draft must stay untouched.
document.addEventListener("mouseup", (e) => {
  if (e.button === 1 && backgroundClick(e, e.target.closest("button,[data-go]"))) e.preventDefault();
});
document.addEventListener("auxclick", (e) => {
  const el = e.target.closest("button,[data-go]");
  if (e.button === 1 && el?.dataset.go && !el.disabled) followLink(e, el);
});
tablist.ondragstart = (e) => {
  if (e.target.closest("[data-group-toggle]")) return e.preventDefault();
  const t = e.target.closest("[data-tab]");
  if (!t) return;
  pendingTabClick = 0;
  const id = +t.dataset.tab;
  if (markedTabs.size > 1) {
    const group = state.tabs.filter(tab => markedTabs.has(tab.id));
    if (!markedTabs.has(id) || group.length !== markedTabs.size ||
        group.some(tab => !!tab.pinned !== !!group[0].pinned)) return e.preventDefault();
    draggedMarks = group;
  }
  dragging = id;
  e.dataTransfer.setData("text/plain", String(dragging));
  e.dataTransfer.effectAllowed = "move";
};
function dropTarget(e) {
  const node = e.target.closest("[data-tab]");
  if (!node || !dragging) return null;
  const to = +node.dataset.tab;
  const source = state.tabs[tabIndex(dragging)], peer = state.tabs[tabIndex(to)];
  return source && peer && dragging !== to && !!source.pinned === !!peer.pinned &&
    !(draggedMarks && markedTabs.has(to)) ? node : null;
}
tablist.ondragover = (e) => {
  if (!dragging) return;
  const t = dropTarget(e);
  if (t) e.preventDefault();
  $$(".tab").forEach((x) => x.classList.toggle("dragover", x === t));
};
tablist.ondrop = (e) => {
  e.preventDefault();
  const t = dropTarget(e);
  if (!t) return;
  const fields = {id:dragging, to:+t.dataset.tab};
  if (draggedMarks) moveMarked(fields, dragging, draggedMarks);
  else send("move", fields);
};
tablist.ondragend = () => {
  dragging = 0;
  draggedMarks = null;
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
      (cmd === "new" ? "" : ` data-onid="${t.id}"`) + (disabled ? " disabled" : "") +
      (cmd === "tabGroup" ? ' aria-haspopup="dialog"' : ""));
  const hints = active && !isMac;
  const modifier = isMac ? tr("⌘+Click") : tr("Ctrl+Click");
  const marked = markedTabs.has(t.id);
  const targets = groupTargets(t.id), unpinned = targets.size;
  const items = marked
    ? entry("tabs", tr("Unmark tab"), "markTab", modifier) +
      entry("min", tr("Clear marks"), "clearMarks") + "<hr>" +
      (unpinned ? entry("group", tr("Group marked tabs"), "tabGroup") : "") +
      (unpinned ? entry("pin", tr("Pin marked tabs"), "pinMarked")
        : entry("pin", tr("Unpin marked tabs"), "unpinMarked")) +
      (canMoveMarked(-1) ? entry("back", tr("Move marked tabs left"), "moveMarkedLeft") : "") +
      (canMoveMarked(1) ? entry("forward", tr("Move marked tabs right"), "moveMarkedRight") : "") +
      (state.tabs.some(markedPage) ? entry("star", tr("Bookmark marked tabs"), "bookmarkMarked") : "") +
      (state.tabs.some(tab => markedTabs.has(tab.id) && canUnload(tab))
        ? entry("sleep", tr("Unload marked tabs"), "unloadMarked") : "") +
      "<hr>" + entry("cross", tr("Close marked tabs"), "closeMarked", "", !unpinned || unpinned === state.tabs.length)
    : entry("plus", tr("New tab"), "new", "Ctrl+T") +
      entry("tabs", tr("New tab to the right"), "newRight") +
      entry("duplicate", tr("Duplicate"), "duplicate") +
      entry("pin", t.pinned ? tr("Unpin tab") : tr("Pin tab"), "togglePinned") +
      (t.url && !isMac
        ? entry(t.mute ? "speaker" : "mute", t.mute ? tr("Unmute tab") : tr("Mute tab"), "mute")
        : "") +
      entry("tabs", tr("Mark tab"), "markTab", modifier) +
      (t.pinned ? "" : entry("group", tr("Tab group"), "tabGroup")) +
      (active && state.tabs.some(canUnload)
        ? entry("sleep", tr("Unload background tabs"), "unloadBackground")
        : canUnload(t) ? entry("sleep", tr("Unload tab"), "unloadTab") : "") +
      (canMove(-1) ? entry("back", tr("Move tab left"), "moveLeft", hints ? "Ctrl+Shift+PageUp" : "") : "") +
      (canMove(1) ? entry("forward", tr("Move tab right"), "moveRight", hints ? "Ctrl+Shift+PageDown" : "") : "") +
      "<hr>" +
      entry("cross", tr("Close tab"), "close", active ? "Ctrl+W" : "") +
      entry("tabs", tr("Close other tabs"), "closeOthers", "", !tabTargets("closeOthers", t.id).length) +
      entry("forward", tr("Close tabs to the right"), "closeRight", "", !tabTargets("closeRight", t.id).length);
  show(
    "context",
    `<div id="tabContext" role="menu" aria-label="${esc(t.title || tr("New tab"))}">${items}</div>`,
    { left, top, width: marked ? 348 : hints && (canMove(-1) || canMove(1)) ? 408 : 308 },
  );
  const menu = $("#tabContext"), options = [...menu.querySelectorAll("button:enabled")];
  menu.groupTargets = targets;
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
  if (e.key === "Escape" && markedTabs.size && !panel) {
    e.preventDefault();
    e.stopPropagation();
    clearMarks();
  } else if (el === e.target && e.key === " " && !e.altKey && !e.metaKey &&
             (e.shiftKey || (!isMac && e.ctrlKey))) {
    e.preventDefault();
    if (!e.repeat) markTab(+el.dataset.tab, false);
  } else if (el === e.target && e.shiftKey && !e.ctrlKey && !e.metaKey && !e.altKey &&
             (e.key === "ArrowLeft" || e.key === "ArrowRight")) {
    e.preventDefault();
    const next = el.ordinal + (e.key === "ArrowRight" ? 1 : -1);
    if (!strip.tabs[next]) return;
    if (strip.windowed) renderStrip(next);
    markTab(strip.tabs[next].id, true, +el.dataset.tab);
  } else if (e.key === "ContextMenu" || (e.key === "F10" && e.shiftKey)) {
    e.preventDefault();
    const r = el.getBoundingClientRect();
    tabContext(el, r.left, r.bottom);
  } else if (el === e.target && !e.altKey && !e.ctrlKey && !e.metaKey && !e.shiftKey) {
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      clearMarks();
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
function validTabRow(tab) {
  return Number.isSafeInteger(tab?.id) && tab.id > 0 && typeof tab.pinned === "boolean" &&
    typeof tab.url === "string" && typeof tab.title === "string" && typeof tab.icon === "string" &&
    typeof tab.busy === "boolean" && typeof tab.sleeping === "boolean" && typeof tab.mute === "boolean";
}
function validTabAppend(m) {
  const {index, count, added} = m;
  // Only a background append can keep the active page's retry action.
  const retry = "retry" in m;
  if (retry && (m.active !== state.active || m.retry !== state.retry || !canRetry(current()))) return false;
  if (Object.keys(m).length !== (retry ? 15 : 14) || index !== state.tabs.length || !index || !Array.isArray(added) ||
      !added.length || count !== index + added.length || count > 0xffffffff) return false;
  // The native hosts allocate IDs in ascending order within a folder.
  // Only pre-existing IDs need a lookup, even for thousands of new rows.
  const existing = tabPositions || new Set(state.tabs.map(tab => tab.id));
  let previous = 0;
  for (let i = 0; i < added.length; i++) {
    const tab = added[i], loading = i === 0 && m.active !== state.active;
    if (!validTabRow(tab) || tab.pinned || tab.busy !== loading || tab.sleeping === loading ||
        tab.id <= previous || existing.has(tab.id) || !/^https?:\/\/[^/?#@\\\s]+(?:[/?#]|$)/.test(tab.url)) return false;
    previous = tab.id;
  }
  return true;
}
function validCompactState(m) {
  if (!hasState || !Number.isSafeInteger(m.revision) || m.revision <= 0 ||
      "tabs" in m || !Number.isSafeInteger(state.revision) || state.revision <= 0 ||
      !Number.isSafeInteger(m.active) || m.active <= 0 ||
      !Number.isSafeInteger(m.recovery) || m.recovery < 0 ||
      !Number.isSafeInteger(m.zoom) || m.zoom <= 0) return false;
  for (const key of ["home", "back", "forward", "max", "full", "reopen"]) {
    if (typeof m[key] !== "boolean") return false;
  }
  if (m.revision !== state.revision + (m.kind === "selection" ? 0 : 1)) return false;
  const tabs = state.tabs;
  if (m.kind === "tabActivated") {
    // Eleven shared fields plus index and tab. Only the two lifecycle flags
    // may change on the row while switching to a sleeping page.
    const {index, tab} = m;
    if (Object.keys(m).length !== 13 || m.home || m.active === state.active ||
        !Number.isSafeInteger(index) || index < 0 || index >= tabs.length ||
        !validTabRow(tab) || Object.keys(tab).length !== 8) return false;
    const old = tabs[index];
    return old?.id === m.active && tab.id === m.active && (!tabPositions || tabPositions.get(tab.id) === index) &&
      old.sleeping === true && old.busy === false && !tab.sleeping && tab.busy &&
      !!tab.url && tab.url === old.url && tab.title === old.title && tab.pinned === old.pinned &&
      tab.mute === old.mute && tab.icon === old.icon;
  }
  let active = tabs[tabIndex(m.active)];
  if (m.kind === "tabsAppended") {
    if (!validTabAppend(m)) return false;
    if (m.active !== state.active) active = m.added[0];
  } else if ("added" in m) return false;
  else if (m.kind === "tabInserted" || m.kind === "tabRemoved") {
    const {index, count, id, tab} = m, insert = m.kind === "tabInserted";
    if (count !== tabs.length + (insert ? 1 : -1) || count < 1 ||
        !Number.isSafeInteger(index) || index < 0 || index >= (insert ? count : tabs.length) ||
        "from" in m || "to" in m || "target" in m) return false;
    if (insert) {
      if ("id" in m || !validTabRow(tab) || tab.pinned || tabs[index]?.pinned) return false;
      if (tab.sleeping) {
        // Background links only append. They cannot replace a row or change selection.
        if (m.active !== state.active || index !== tabs.length || tabIndex(tab.id) !== -1 ||
            tab.busy || !tab.url) return false;
      } else {
        if (active) return false;
        active = tab;
      }
    } else {
      if ("tab" in m || !Number.isSafeInteger(id) || id <= 0 || id !== tabs[index].id) return false;
      if (id === state.active) active = tabs[index + 1] || tabs[index - 1];
      else if (m.active !== state.active) return false;
    }
  } else if (m.kind === "tabMoved") {
    const {from, to, id, target} = m;
    if (m.active !== state.active || "tab" in m || "index" in m ||
        !Number.isSafeInteger(from) || from < 0 || from >= state.tabs.length ||
        !Number.isSafeInteger(to) || to < 0 || to >= state.tabs.length || from === to ||
        !Number.isSafeInteger(id) || id <= 0 || id !== state.tabs[from].id ||
        !Number.isSafeInteger(target) || target <= 0 || target !== state.tabs[to].id || id === target ||
        typeof state.tabs[from].pinned !== "boolean" || state.tabs[from].pinned !== state.tabs[to].pinned) return false;
  } else if (m.kind === "tabUpdated") {
    const {index, tab} = m;
    if (m.active !== state.active || !Number.isSafeInteger(index) || index < 0 || index >= tabs.length ||
        !validTabRow(tab) || tab.id !== tabs[index].id || tab.pinned !== tabs[index].pinned) return false;
    if (tab.id === m.active) active = tab;
  } else if ("tab" in m || "index" in m) return false;
  return active?.id === m.active && !active.sleeping && m.home === (active.url === "");
}
function receive(m) {
  // A group reply can only describe the whole batch immediately before it.
  const previousAppend = appendedStart;
  appendedStart = 0;
  if (m.kind === "folderGroup") return groupOpenedFolder(m, previousAppend);
  if (m.kind === "preparedHome") {
    const field = document.activeElement;
    if (isWindows && db.prepare_next_view === true && !preparation && m.id === state.active && blankTab()) {
      // Focus may have moved while the host was reserving the blank view.
      if (field === addr || field === query) preparation = {id:m.id, field, inherited:true};
      else send("cancelPrepare", {id:m.id});
    }
    return;
  }
  if (m.kind === "windowMode") {
    // Window geometry never changes the tab list, its revision or the address draft.
    if (!isWindows || !hasState || typeof m.max !== "boolean" || typeof m.full !== "boolean") return;
    state.full = m.full;
    if (state.max !== m.max) {
      state.max = m.max;
      updateMaximizeButton();
    }
    return;
  }
  const selection = m.kind === "selection", update = m.kind === "tabUpdated", move = m.kind === "tabMoved";
  const insert = m.kind === "tabInserted", remove = m.kind === "tabRemoved", append = m.kind === "tabsAppended";
  const activate = m.kind === "tabActivated";
  const compact = selection || update || move || insert || remove || append || activate;
  if (compact && !validCompactState(m)) {
    if (!activate && (panel === "sharePage" || panel === "site")) hide();
    awaitingTabList = true;
    if (panel === "tabs") $("#rows").updatePrevious();
    if (panel === "performance") refreshPerformance();
    if (panel === "suggest") updateSuggestionTabs();
    return send("syncTabs");
  }
  if (m.kind === "pageQr") {
    if (panel === "sharePage") $("#sharePage").reply(m);
    return;
  }
  if (m.kind === "pageHistory") {
    if (panel === "pageHistory") $("#pageHistory").reply(m);
    return;
  }
  if (panel === "pageHistory" && (m.kind === "library" || m.kind === "locale")) hide();
  if (m.kind === "recentTabs") return receiveRecentTabs(m);
  if (panel === "recentTabs" && (compact || ["state", "library", "historyUpdated", "historyPush"].includes(m.kind)))
    requestRecentTabs(m.reopen === false || m.kind === "library" || m.kind === "historyUpdated");
  if (m.kind === "bookmarkResult") bookmarkResult(m);
  if (m.kind === "readingResult") readingResult(m);
  if (m.kind === "startupResult") startupResult(m);
  if (m.kind === "homeSaved") homeSaved(m);
  if (m.kind === "siteSearchResult") siteSearchResult(m);
  if (m.kind === "memoryControl" && isWindows && memoryControl !== (m.available === true)) {
    memoryControl = m.available === true;
    if (panel === "settings") prefs();
    if (panel === "performance") showPerformance();
  }
  if (m.kind === "idleControl" && isWindows && idleControl !== (m.available === true)) {
    idleControl = m.available === true;
    if (panel === "settings") prefs();
    if (panel === "performance") showPerformance();
  }
  if (m.kind === "bookmarkPreview" || m.kind === "bookmarkTransfer") receiveBookmarkFile(m);
  if (m.kind === "downloadEvent") reportTransfer(m);
  if (m.kind === "findResult") showFindResult(m);
  if (m.kind === "locale") {
    if (isWindows && !hasState && !hasLibrary && m.controls) {
      memoryControl = m.controls.memory === true;
      idleControl = m.controls.idle === true;
      // The initial markup and icon labels already contain the English text.
      if (locale === "en" && m.locale === "en" && !Object.keys(m.labels || {}).length) return;
    }
    setLocale(m);
    refreshSuggestions("locale");
  }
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
  if (m.kind === "state" || compact) {
    if (append) appendedStart = m.index;
    // A full state can replace a compact append when the revision wraps.
    else if (!compact && hasState && m.revision === 1 && m.tabs.length > state.tabs.length &&
             state.tabs.every((tab, i) => tab.id === m.tabs[i].id))
      appendedStart = state.tabs.length;
    const old = update && state.tabs[m.index];
    const urlChanged = update && old.url !== m.tab.url;
    // A title or icon change alone needs neither an address rewrite nor a bookmark lookup.
    const toolbar = !compact || selection || m.active !== state.active || m.retry !== state.retry ||
      m.max !== state.max || m.back !== state.back || m.forward !== state.forward ||
      (update && m.tab.id === m.active && (urlChanged || m.tab.busy !== old.busy));
    if (panel === "find") {
      const loading = update ? m.tab.id === findTab && m.tab.busy :
        !compact && m.tabs.some(t => t.id === findTab && t.busy);
      if (m.active !== findTab || m.home || (loading && !current().busy)) hide();
    }
    if (panel === "suggest" && m.active !== state.active) hide();
    if (hasState && m.active !== state.active) previousTabId = state.active;
    if (compact) {
      const {index, tab, from, to, id, target, count, added, ...next} = m;
      next.kind = "state";
      next.tabs = state.tabs;
      // Keep a dragged strip frozen even if scrolling renders more rows.
      if (!selection && dragging && strip?.tabs === next.tabs) strip.tabs = next.tabs.slice();
      if (update || activate) next.tabs[index] = tab;
      if (append || insert || remove) {
        if (append) {
          // Large folders can exceed the engine's argument limit for push(...added).
          for (const row of added) next.tabs.push(row);
        } else if (insert) next.tabs.splice(index, 0, tab);
        else {
          next.tabs.splice(index, 1);
          tabPositions?.delete(id);
          if (previousTabId === id) previousTabId = 0;
          if (markAnchor === id) markAnchor = null;
          if (markedTabs.delete(id)) reportMarks();
          if (groupedTabs.has(id)) assignTabGroup(id, null);
        }
        indexTabs(next.tabs, index);
      }
      if (move) {
        const [row] = next.tabs.splice(from, 1);
        next.tabs.splice(to, 0, row);
        if (tabPositions) {
          for (let i = Math.min(from, to); i <= Math.max(from, to); i++) tabPositions.set(next.tabs[i].id, i);
        }
      }
      state = next;
    } else {
      const first = !hasState;
      state = m;
      hasState = true;
      if (first) {
        // Size the selected tab and bookmarks only after the first native state.
        $("#head").hidden = false;
        fitBar();
      }
      awaitingTabList = false;
      tabPositions = null;
      if (Number.isSafeInteger(m.revision) && m.revision > 0) indexTabs(m.tabs);
      if (previousTabId && tabIndex(previousTabId) < 0) previousTabId = 0;
    }
    if (preparation && (preparation.id !== state.active || !blankTab())) cancelPreparation();
    if (m.kind === "state" && (markedTabs.size || markAnchor != null)) reconcileMarks();
    if (m.kind === "state" && groupedTabs.size) reconcileGroups();
    if (panel === "tabGroup" && !$("#tabGroupEditor").isCurrent(m)) {
      hide();
      notify(tr("Open tabs changed. Try again."));
    }
    if (panel === "tabGroup") $("#tabGroupEditor").updateUnload(m);
    if (panel === "confirmMarked" && (!update || (urlChanged && markedTabs.has(m.tab.id))) &&
        !$("#confirmMarked").isCurrent()) {
      hide();
      notify(tr("Open tabs changed. Try again."));
    }
    if (panel === "pageHistory" && !$("#pageHistory").current()) hide();
    if (panel === "sharePage" && !$("#sharePage").current()) hide();
    if (panel === "site" && !$("#pageAddress").current()) hide();
    if (panel === "recovery" && !state.recovery) hide();
    refresh(selection, compact && !selection ? m : null, toolbar);
    if (panel === "performance" && (!update || urlChanged || m.tab.busy !== old.busy || m.tab.sleeping !== old.sleeping))
      refreshPerformance();
    if (scopeView) refreshSuggestions("state");
    else if (panel === "suggest" && !selection &&
        (!update || urlChanged || m.tab.busy !== old.busy || m.tab.sleeping !== old.sleeping))
      updateSuggestionTabs();
  }
  if (m.kind === "historyPush" || m.kind === "historyUpdated") {
    const next = m.historyRevision;
    if (Number.isSafeInteger(next) && next <= historyRevision) return;
    if (m.kind === "historyPush") {
      const visit = m.visit;
      if (!hasLibrary || !Number.isSafeInteger(next) || next !== historyRevision + 1 ||
          !Array.isArray(db.history) || typeof visit?.url !== "string" || !visit.url ||
          typeof visit.title !== "string" || !Number.isFinite(visit.time)) return send("syncHistory");
      // Match Library::visit, including duplicate URLs in imported history.
      const rows = [visit];
      for (const row of db.history) {
        if (row.url !== visit.url) rows.push(row);
        if (rows.length === 400) break;
      }
      db.history = rows;
    } else {
      if (panel === "pageHistory") hide();
      db.history = m.history;
    }
    historyRevision = next;
    refreshSuggestions("history");
    if (panel === "history") refreshHistory();
    if (panel === "profile") $("#panel [data-action=history] kbd").textContent = String(db.history.length);
  }
  if (m.kind === "library") {
    hasLibrary = true;
    folderCache = null;
    libraryRevision = m.revision;
    historyRevision = m.historyRevision;
    db = m.data;
    if ((preparation?.inherited ? db.prepare_next_view : db.prepare_new_tabs) !== true) cancelPreparation();
    syncStartupMode();
    $("#homeEditor")?.sync();
    library();
    if (panel === "siteSearch" && !pendingSiteSearch) $("#siteSearch").sync();
    for (const [k, v] of Object.entries({
      toggleSave: db.save_passwords,
      toggleMemory: db.reduce_background_memory === true,
      pauseIdleTabs: db.pause_idle_tabs === true,
      prepareNewTabs: db.prepare_new_tabs === true,
      prepareNextView: db.prepare_next_view === true,
      spareRenderer: db.spare_renderer === true,
      togglePins: db.show_pins,
      toggleBar: db.show_bar,
    })) {
      const el = document.querySelector('input[data-switch="' + k + '"]');
      if (el) el.checked = !!v;
    }
    if (hasState) refresh();
    refreshSuggestions("library");
  }
  if (m.kind === "dismiss") {
    cancelPreparation();
    editing = false;
    resetSearchField(addr, current().url || "");
    hide();
  }
  if (m.kind === "notice") notify(m.text);
  if (m.kind === "action") action(m.cmd);
  if (m.kind === "visitCheck") {
    const historyOK = m.historyUrls == null ? db.history.length === m.step + 1 :
      Array.isArray(m.historyUrls) && m.historyUrls.length === db.history.length &&
        m.historyUrls.every((url, i) => db.history[i].url === url);
    const ok = !state.home && state.active === m.id && state.tabs.length === 1 &&
      current().url === m.url && !current().busy && addr.value === m.url &&
      addr.offsetWidth > 0 && historyOK &&
      db.history[0]?.url === m.url && tablist.querySelector('[aria-selected="true"]')?.dataset.tab === String(m.id);
    send("visitReady", {id: m.id, step: m.step, ok});
  }
  if (m.kind === "benchmarkShell") {
    const report = async () => {
      await document.fonts.ready;
      const selected = tablist.querySelector('[aria-selected="true"]');
      const ok = hasLibrary && hasState && !state.home && state.active === m.id && addr.value === m.url &&
        selected?.dataset.tab === String(m.id) && selected.offsetWidth > 0 && selected.offsetHeight > 0 &&
        addr.offsetWidth > 0 && addr.offsetHeight > 0;
      send("benchmarkShellReady", { id: m.id, ok });
    };
    if (document.readyState === "complete") report();
    else window.addEventListener("load", report, { once: true });
  }
  /*SMOKE_MESSAGES*/
}
/*SMOKE_DRIVER*/
bridge?.addEventListener("message", ({data}) => {
  if (typeof data !== "string") return receive(data);
  if (!isWindows) return;
  // The shell alone receives full snapshots. Decode in order before
  // accepting subsequent tab or history updates.
  let snapshot;
  try { snapshot = JSON.parse(data); } catch { return; }
  if (snapshot?.kind === "library" && Array.isArray(snapshot.data?.stars) &&
      Array.isArray(snapshot.data.history) && Array.isArray(snapshot.data.pins) &&
      Number.isSafeInteger(snapshot.revision) && snapshot.revision > libraryRevision &&
      Number.isSafeInteger(snapshot.historyRevision) && snapshot.historyRevision >= historyRevision)
    receive(snapshot);
});
// The first native state draws the actual selected tab and toolbar.
send("ready");
