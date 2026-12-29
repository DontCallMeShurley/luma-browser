"use strict";
const $ = (s) => document.querySelector(s),
  $$ = (s) => [...document.querySelectorAll(s)];
const bridge = window.chrome?.webview,
  send = (cmd, extra = {}) => bridge?.postMessage({ cmd, ...extra });
window.addEventListener("error", (e) => send("interfaceError", { message: e.message, line: e.lineno }));
const marks = LUMA_BUILTIN_MARKS;
const ico = {
  key: "M10.5 14a6 6 0 1 1 3 3H11l-2 2H6l-2 2H2v-4l3-3zM17 8.5h.01",
  external: "M10 5H4v15h15v-6M13 4h7v7M20 4 9 15",
  down: "M6 9l6 6 6-6",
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
  history: "M4 10a8.4 8.4 0 1 1 1 7M3 4v6h6m3-3v5l3 2",
  tabs: "M3 4h18v16H3zM3 9h18m-9-5v5",
  globe: "M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0ZM3 12h18M12 3a15 15 0 0 0 0 18 15 15 0 0 0 0-18Z",
  settings:
    "M10 2h4l.7 2.3 2 .9 2.1-1.1 2.4 3.5-1.6 1.9.4 2.4 2 1-1.2 4.2-2.4-.2-1.6 1.8.2 2.2-4 1.1-1.2-2-2.4-.4-1.8 1.6-3.5-2.5 1-2.2-.9-2L2 14v-4l2.3-.7.9-2-1-2L7.6 3l1.8 1.5ZM15.5 12a3.5 3.5 0 1 1-7 0 3.5 3.5 0 1 1 7 0Z",
  full: "M4 9V4h5m6 0h5v5m0 6v5h-5m-6 0H4v-5",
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
const urlHost = (url) => {
  try {
    return new URL(url).hostname.replace(/^www\./, "");
  } catch {
    return "";
  }
};
let db = { stars: [], history: [], pins: [], theme: "system", engine: "Google" },
  state = { active: 1, tabs: [{ id: 1, title: "Новая вкладка", url: "" }], home: true, zoom: 100 },
  panel = "",
  editing = false,
  marked = -1,
  dragging = 0,
  toastTimer,
  lastTabs = "",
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
    "ru.wikipedia.org": ["wiki", "wiki"],
  };
  return map[h] ? img(...map[h]) : esc((link.title || h)[0]?.toUpperCase());
}
function pathOf(l) {
  const group =
    l.group === "other"
      ? "Другие закладки"
      : l.group === "synced"
        ? "Мобильные закладки"
        : "Панель закладок";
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
    "ru.wikipedia.org": "wiki",
  };
  if (Object.hasOwn(known, h)) return img(known[h]);
  return `<span class="initial">${esc([...(h || l.title || "•")][0].toUpperCase())}</span>`;
}
const folderMark =
  '<svg class="folderIcon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M2.5 6Q2.5 4 4.5 4H10L13 7H20Q22 7 22 9V18Q22 20 20 20H4Q2.5 20 2.5 18Z"/></svg>';
let barItems = [],
  barLimit = 0,
  barToken = "";
function renderBar() {
  const enabled = !!db.show_bar;
  document.body.classList.toggle("withbar", enabled);
  $("#bookmarkbar").hidden = !enabled;
  $("#pins").hidden = db.show_pins === false;
  if (!enabled) {
    barToken = "";
    return;
  }
  const key = JSON.stringify(db.stars);
  if (barToken === key) return;
  barToken = key;
  barItems = [];
  for (const l of db.stars) {
    if (l.group === "other" || l.group === "synced") continue;
    if (l.folders?.length) {
      let item = barItems.find((b) => b.children && b.title === l.folders[0]);
      if (!item) {
        item = { title: l.folders[0], children: [] };
        barItems.push(item);
      }
      item.children.push(l);
    } else barItems.push(l);
  }
  $("#barlinks").innerHTML = barItems
    .map(
      (l, i) =>
        `<button title="${esc(l.title)}" ${l.children ? `data-folder="${i}"` : `data-go="${esc(l.url)}"`}>${l.children ? folderMark : prettyIcon(l)}<span class="ellipsis">${esc(l.title)}</span></button>`,
    )
    .join("");
  $("#allstars").innerHTML = folderMark + "Все закладки";
  fitBar();
}
function fitBar() {
  if (!db.show_bar) return;
  const wrap = $("#barlinks"),
    more = $("#overflow"),
    all = [...wrap.children];
  all.forEach((b) => (b.hidden = false));
  more.hidden = true;
  if (wrap.scrollWidth <= wrap.clientWidth) {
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
function barPopup(items, at) {
  show(
    "folder",
    items
      .map((l) => {
        const label = l.folders?.length > 1 ? l.folders.slice(1).join(" / ") + " / " + l.title : l.title;
        return `<button class="row" title="${esc(l.title)}" ${l.children ? `data-folder="${barItems.indexOf(l)}"` : `data-go="${esc(l.url)}"`}>${l.children ? folderMark : icon("globe")}<span class="ellipsis">${esc(label)}</span>${l.children ? "›" : ""}</button>`;
      })
      .join(""),
    { left: at, top: 119, width: 328 },
  );
}
document.addEventListener("click", (e) => {
  const el = e.target.closest("[data-folder],#overflow");
  if (!el) return;
  const x = el.getBoundingClientRect().left;
  const group = el.id === "overflow" ? barItems.slice(barLimit) : barItems[+el.dataset.folder]?.children;
  if (group) barPopup(group, x);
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
  const q = `Введите поисковый запрос в ${db.engine} или укажите URL`;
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
            `<div class="pin"><button data-go="${esc(l.url)}" title="${esc(l.url)}"><span class="orb">${symbol(l)}</span><span>${esc(l.title)}</span></button><button data-edit="${i}" class="pinopts" title="Изменить ярлык">${icon("dots")}</button></div>`,
        )
        .join("") +
      (db.pins.length < 10
        ? `<div class="pin"><button data-action="pin"><span class="orb add">${icon("plus")}</span><span>Добавить ярлык</span></button></div>`
        : "");
  }
  updateStar();
  if (panel === "stars" || panel === "history") list(panel);
}
function updateStar() {
  const saved = db.stars.some((l) => l.url === current().url),
    star = $("#star");
  star.classList.toggle("saved", saved);
  star.title = (saved ? "Удалить закладку" : "Добавить в закладки") + " (Ctrl+D)";
  star.hidden = state.home;
}
function refresh() {
  const t = current(),
    key = JSON.stringify([state.tabs, state.active]);
  if (key !== lastTabs && !dragging) {
    lastTabs = key;
    tablist.innerHTML = state.tabs
      .map(
        (tab) =>
          `<div role="tab" aria-selected="${tab.id === state.active}" class="tab${tab.sleeping ? " sleeping" : ""}" title="${esc(tab.title)}${tab.sleeping ? " · Загрузится при выборе" : ""}" data-tab="${tab.id}" draggable="true">${favicon(tab)}<span dir="auto">${esc(tab.title)}</span>${tab.mute ? icon("mute") : ""}<button class="close" title="Закрыть вкладку (Ctrl+W)" data-close="${tab.id}">${icon("cross")}</button></div>`,
      )
      .join("");
    tabSize();
  }
  $("#max").innerHTML = icon(state.max ? "restore" : "max");
  $("#max").title = state.max ? "Восстановить" : "Развернуть";
  $("#home").hidden = !state.home;
  $("#back").disabled = !state.back;
  $("#forward").disabled = !state.forward;
  $("#reload").dataset.action = t.busy ? "stop" : "reload";
  $("#reload").innerHTML = icon(t.busy ? "cross" : "reload");
  $("#reload").title = t.busy ? "Остановить" : "Обновить (Ctrl+R)";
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
  if (panel === "tabs") list("tabs");
  if (panel === "menu" && $("#percent")) $("#percent").textContent = state.zoom + "%";
}
function tabSize() {
  tablist.classList.toggle("tiny", tablist.clientWidth / state.tabs.length < 86);
}
window.addEventListener("resize", () => {
  tabSize();
  if (panel) hide();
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
  panel = type;
  pop.hidden = false;
  pop.style.width = width + "px";
  pop.style.left = left == null ? "auto" : Math.max(6, Math.min(innerWidth - width - 6, left)) + "px";
  pop.style.right = left == null ? right + "px" : "auto";
  pop.style.top = top + "px";
  pop.innerHTML = html;
  pop.scrollTop = 0;
  const space = Math.max(5, Math.min(innerHeight - pop.offsetHeight - 8, top));
  pop.style.top = space + "px";
  bounds();
}
const heading = (title) =>
  `<h3>${esc(title)}<button class="icon" title="Закрыть" data-action="hide">${icon("cross")}</button></h3>`;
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
      "Открыть в Luma</button>" +
      '<button id="originalBrowser" class="row">' +
      icon("external") +
      "Открыть в Chrome</button>",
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
    item("plus", "Новая вкладка", "new", "Ctrl+T") +
      (state.recovery ? item("restore", "Восстановить вкладки", "recovery", String(state.recovery)) : "") +
      item(
        "history",
        "Открыть закрытую вкладку",
        "reopen",
        "Ctrl+Shift+T",
        state.reopen ? "" : "disabled",
      ) +
      "<hr>" +
      item("external", "Открыть в Chrome", "openChrome") +
      item("key", "Пароли и импорт", "vault") +
      item("history", "История", "history", "Ctrl+H") +
      item("download", "Загрузки", "downloads", "Ctrl+J") +
      item("star", "Закладки", "stars", "Ctrl+Shift+O") +
      `<hr><div class="zoom"><span>Масштаб</span><button class="icon" data-action="out" title="Уменьшить" ${disabled}>${icon("min")}</button><button id="percent" data-action="reset" ${disabled}>${state.zoom}%</button><button class="icon" data-action="in" title="Увеличить" ${disabled}>${icon("plus")}</button><button class="icon" title="Полный экран (F11)" data-action="fullscreen" ${disabled}>${icon("full")}</button></div><hr>` +
      item("code", "Инструменты разработчика", "devtools", "F12", disabled) +
      item("settings", "Настройки", "settings") +
      item("info", "О браузере Luma", "about") +
      "<hr>" +
      item("cross", "Выход", "closeWindow", "Alt+F4"),
    { width: 344 },
  );
}
function list(which) {
  const tabs = which === "tabs",
    hist = which === "history",
    title = tabs ? "Поиск по вкладкам" : hist ? "История" : "Закладки";
  const a = tabs ? state.tabs : hist ? db.history : db.stars;
  const old = panel === which ? $("#filter")?.value || "" : "";
  show(
    which,
    heading(title) +
      `<input class="input" id="filter" placeholder="Поиск" value="${esc(old)}" aria-label="Поиск"><div id="rows"></div>` +
      (hist && a.length ? "<hr>" + item("bin", "Очистить историю", "clear") : ""),
    tabs ? { top: 40, left: 7, width: 370 } : { width: 384 },
  );
  const field = $("#filter");
  function fill() {
    const q = field.value.toLowerCase();
    $("#rows").innerHTML =
      a
        .filter((l) =>
          [l.title, l.url, which === "stars" ? pathOf(l) : ""].join(" ").toLowerCase().includes(q),
        )
        .map((l) => {
          const id = tabs ? `data-select="${l.id}"` : `data-go="${esc(l.url)}"`;
          const remove = tabs
            ? `data-close="${l.id}"`
            : `data-remove="${hist ? "forget" : "unstar"}" data-target="${esc(l.url)}" data-index="${hist ? -1 : db.stars.indexOf(l)}"`;
          const when = hist
            ? new Date(l.time * 1000).toLocaleDateString("ru-RU", { day: "numeric", month: "short" }) +
              " · "
            : "";
          return `<div class="row" role="button" tabindex="0" ${id} title="${esc(l.url)}">${tabs ? favicon(l) : icon(hist ? "history" : "star")}<span class="ellipsis">${esc(l.title)}<small>${which === "stars" ? esc(pathOf(l)) + " · " : ""}${when}${esc(urlHost(l.url))}</small></span><button class="icon" title="Убрать" ${remove}>${icon("cross")}</button></div>`;
        })
        .join("") ||
      `<p>${q ? "Совпадений нет" : hist ? "Нет посещённых страниц" : "Добавляйте страницы в закладки с помощью Ctrl+D."}</p>`;
    bounds();
  }
  field.oninput = fill;
  fill();
  field.focus();
}
function recovery() {
  const n = state.recovery;
  if (!n) return;
  const word = { one: "вкладку", few: "вкладки", many: "вкладок" }[new Intl.PluralRules("ru").select(n)];
  show(
    "recovery",
    heading(`Восстановить ${n} ${word}?`) +
      "<p>Luma закрылась неожиданно. Фоновые страницы загрузятся при выборе вкладки.</p>" +
      '<div class="actions"><button data-action="discardTabs">Не открывать</button>' +
      '<button class="primary" data-action="restoreTabs">Восстановить</button></div>',
    { width: 354, top: db.show_bar ? 125 : 91 },
  );
  $("#panel [data-action=restoreTabs]").focus();
}
function prefs() {
  const themes = [
    ["system", "Как в Windows", "linear-gradient(90deg,#eee 50%,#222 50%)"],
    ["light", "Светлая", "#fff"],
    ["dark", "Тёмная", "#28282c"],
    ["blue", "Синяя", "#4879b6"],
    ["green", "Зелёная", "#389682"],
    ["violet", "Сиреневая", "#9978c7"],
  ];
  show(
    "settings",
    heading("Настроить Luma") +
      '<label>Тема</label><div class="themes">' +
      themes
        .map(
          ([k, n, c]) =>
            `<button title="${n}" aria-label="${n}" data-themeid="${k}" style="background:${c}" class="${k === db.theme ? "on" : ""}"></button>`,
        )
        .join("") +
      '</div><label for="engine">Поисковая система</label><select id="engine">' +
      ["Google", "Яндекс", "DuckDuckGo"]
        .map((e) => `<option ${db.engine === e ? "selected" : ""}>${e}</option>`)
        .join("") +
      '</select><label for="startup">При запуске</label><select id="startup">' +
      '<option value="new">Новая вкладка</option>' +
      '<option value="recover">Предлагать вкладки после сбоя</option>' +
      '<option value="continue">Открывать прошлые вкладки</option></select>' +
      '<p id="startupNote" class="note">Для восстановления Luma хранит на компьютере до 64 адресов HTTPS без параметров. После сбоя всегда спрашивает, открыть ли их.</p><hr>' +
      optionSwitch("toggleBar", "Панель закладок", db.show_bar) +
      optionSwitch("togglePins", "Ярлыки на новой вкладке", db.show_pins !== false) +
      optionSwitch("toggleSave", "Предлагать сохранять пароли", db.save_passwords) +
      '<p class="note">Пароли сохраняет WebView2 в профиле Luma после вашего подтверждения. Отключение убирает новые предложения, уже сохранённые данные остаются.</p><hr>' +
      item("key", "Пароли и импорт", "vault") +
      item("history", "История просмотров", "history") +
      item("star", "Закладки", "stars") +
      item("info", "О браузере Luma", "about"),
    { width: 341 },
  );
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
    heading(link ? "Изменить ярлык" : "Добавить ярлык") +
      `<label for="pname">Название</label><input id="pname" class="input" maxlength="50" value="${esc(link?.title)}"><label for="purl">Адрес сайта</label><input id="purl" class="input" placeholder="example.com" value="${esc(link?.url)}"><div class="actions">${link ? '<button id="del">Удалить</button>' : ""}<button data-action="hide">Отмена</button><button class="primary" id="save">Готово</button></div>`,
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
    ? `<div class="vaultlead">${icon("key")}<span>Пароли Luma</span><strong>${m.total}</strong></div>`
    : "";
  const matching = m.accounts
    .map(
      (a) => `<div class="acc"><span class="ellipsis">${esc(a.label)}</span>
  ${a.hasLogin ? `<button data-entry="${a.index}" data-what="copyLogin">Логин</button>` : ""}
  <button data-entry="${a.index}" data-what="copySecret">Пароль</button></div>`,
    )
    .join("");
  const atSite = m.site
    ? `<p class="sitename">${esc(m.site)}</p>` +
      (matching
        ? matching +
          '<p class="note">Выберите поле для копирования на 30 секунд. Вставьте его с помощью Ctrl+V.</p>'
        : "<p>Нет импортированных записей для этого адреса.</p>")
    : "<p>Откройте нужный HTTPS-сайт и нажмите на ключ, чтобы выбрать логин и пароль.</p>";
  const all = m.total
    ? '<hr><input class="input" id="vaultFilter" placeholder="Найти сайт" aria-label="Поиск по сайтам"><div id="siteRows"></div>'
    : "";
  show(
    "vault",
    heading("Пароли и импорт") +
      info +
      '<div id="importResult" role="status" hidden></div>' +
      (m.total
        ? atSite
        : "<p>Перенесите пароли из CSV, который вы экспортировали в Chrome. Логины и пароли защищаются для вашей учётной записи Windows.</p>") +
      '<div class="actions"><button class="primary" data-action="importGuide">Импорт из Chrome</button></div>' +
      "<hr>" +
      item("external", "Открыть в Chrome", "openChrome") +
      '<p class="note">Для действующих входов откройте страницу в Chrome. Импорт не переносит сеансы и не подключает пароли к автозаполнению WebView2.</p>' +
      all +
      (m.total ? "<hr>" + item("bin", "Удалить импортированные пароли", "deleteImported") : ""),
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
          .join("") || (q ? "<p>Совпадений нет</p>" : "");
      if (hits.length > 60)
        $("#siteRows").insertAdjacentHTML(
          "beforeend",
          '<p class="note">Первые 60 сайтов. Введите часть адреса для поиска.</p>',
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
    heading("Импорт из Chrome") +
      (message ? `<p class="vaultError" role="alert">${esc(message)}</p>` : "") +
      '<div class="guide"><b>1. Экспортируйте CSV</b><p>В Google Менеджере паролей выберите «Экспортировать пароли» и подтвердите действие в Windows.</p>' +
      '<button data-action="chromePasswords" class="link">Открыть настройки Chrome</button>' +
      "<b>2. Выберите файл в Luma</b><p>После выбора Luma покажет количество записей и попросит подтверждение. Совпадающие логины на том же сайте не заменяются.</p>" +
      "<b>3. Удалите CSV после проверки</b><p>Пароли в файле видны открытым текстом. Не отправляйте файл в чат. Храните его только локально.</p></div>" +
      '<div class="actions"><button data-action="vault">Назад</button><button data-action="importCSV" class="primary">Выбрать CSV…</button></div>',
    { width: 374 },
  );
}

function action(cmd, id) {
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
        heading("Очистить историю?") +
          '<p>Luma удалит историю и список вкладок для восстановления. Открытые страницы, закладки и данные сайтов сохранятся.</p><div class="actions"><button data-action="hide">Отмена</button><button class="primary" data-action="clearHistory">Очистить</button></div>',
      );
      break;
    case "about":
      show(
        "about",
        heading("Luma") +
          "<p>Версия LUMA_BUILD_VERSION · Windows x64</p><p>Управление вкладками на Rust. Отображение страниц в Microsoft Edge WebView2.</p><p>Тестовая версия с отдельным локальным профилем. Синхронизация Chrome и магазин расширений недоступны.</p>",
      );
      break;
    case "profile":
      show(
        "profile",
        '<div class="profile"><span class="avatar">Л</span><div>Локальный профиль<small>Luma · На этом компьютере</small></div></div><hr>' +
          item("star", "Закладки", "stars", String(db.stars.length)) +
          item("history", "История", "history", String(db.history.length)) +
          item("settings", "Настройки", "settings"),
      );
      break;
    case "apps":
      show(
        "apps",
        Object.entries({
          Поиск: "https://google.com",
          Gmail: "https://mail.google.com",
          YouTube: "https://www.youtube.com/",
          Карты: "https://www.google.com/maps",
          Диск: "https://drive.google.com/",
          Календарь: "https://calendar.google.com/",
        })
          .map(([t, url]) => `<button class="row" data-go="${url}">${esc(t)}</button>`)
          .join(""),
        { width: 205, top: 141, right: 15 },
      );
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
  const rows = [...db.stars, ...db.history]
    .filter((l) => {
      if (seen.has(l.url) || !(l.title + " " + l.url).toLowerCase().includes(q)) return false;
      seen.add(l.url);
      return true;
    })
    .slice(0, 6);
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
    heading("Адрес страницы") +
      `<p>${esc(u.split("/").slice(0, 3).join("/"))}</p>` +
      item("duplicate", "Копировать адрес", "copy"),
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
  if (e.key === "Escape") {
    if (panel) hide();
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
  if (e.button !== 0) return;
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
  lastTabs = "";
  refresh();
};
tablist.oncontextmenu = (e) => {
  e.preventDefault();
  const el = e.target.closest("[data-tab]");
  if (!el) return;
  const t = state.tabs.find((t) => t.id === +el.dataset.tab),
    id = `data-onid="${t.id}"`;
  show(
    "context",
    item("plus", "Новая вкладка", "new", "Ctrl+T") +
      item("duplicate", "Дублировать", "duplicate", "", id) +
      (t.url
        ? item(t.mute ? "speaker" : "mute", t.mute ? "Включить звук" : "Отключить звук", "mute", "", id)
        : "") +
      "<hr>" +
      item("cross", "Закрыть вкладку", "close", "Ctrl+W", id),
    { left: e.clientX, top: e.clientY, width: 274 },
  );
};
let captured = false,
  regionOK = false;
let saveState = null,
  sessionStatus = null;
function receive(m) {
  if (m.kind === "sessionStatus") sessionStatus = m;
  if (m.kind === "testFrame") frameValid = m.ok;
  if (m.kind === "vault") passwords(m);
  if (m.kind === "vaultError") importGuide(m.message);
  if (m.kind === "imported" && $("#importResult")) {
    const el = $("#importResult"),
      r = m.report;
    el.hidden = false;
    el.textContent = `Добавлено — ${r.added}. Совпадений — ${r.duplicate}. Пропущено — ${r.skipped}. Проверьте записи и удалите CSV.`;
    bounds();
  }
  if (m.kind === "saveStatus") saveState = m.value;
  if (m.kind === "captured") captured = m.ok;
  if (m.kind === "state") {
    state = m;
    if (panel === "recovery" && !state.recovery) hide();
    refresh();
  }
  if (m.kind === "library") {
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
    refresh();
  }
  if (m.kind === "dismiss") {
    editing = false;
    addr.value = current().url || "";
    hide();
  }
  if (m.kind === "notice") notify(m.text);
  if (m.kind === "action") action(m.cmd);
  if (m.kind === "region") regionOK = m.ok;
  if (m.kind === "check") check(m.url, m.online);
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
    await wait("new tab", () => state.home && $("#logo img").naturalWidth > 0 && $$(".pin").length > 1);
    await new Promise((r) => setTimeout(r, 240));
    send("capture");
    await wait("preview", () => captured);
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
    $("#star").click();
    await wait("bookmark", () => db.stars.some((v) => v.url === url));
    go(url + "second");
    await wait("second page", () => current().title === "Luma Second" && !current().busy);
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
      () => db.show_bar && !$("#bookmarkbar").hidden && $("#barlinks").children.length > 0,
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
    await checkSession("session saved", 2, true);
    const beforeRestart = state.active;
    send("testRestart", { clean: true });
    await wait("resume active tab", () =>
      state.active !== beforeRestart && state.tabs.length === 2 && current().title === "Luma First" &&
      !current().busy && !!state.tabs[0].sleeping && !state.recovery);
    await checkSession("no background controller", 1, true);
    send("select", { id: state.tabs[0].id });
    await wait("wake tab on selection", () => current().title === "Luma Second" && !current().busy);
    await checkSession("both controllers active", 2, true);
    send("testRestart", { clean: false });
    await wait("crash recovery prompt", () =>
      state.home && panel === "recovery" && state.recovery === 2 && $("#panel h3").textContent.includes("2 вкладки"));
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
      panel === "recovery" && state.recovery === 1 && $("#panel h3").textContent.includes("1 вкладку"));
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
library();
refresh();
send("ready");
