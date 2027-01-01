// Loaded only by native --self-test, before the shell announces readiness.
let frameValid = false, memoryTargets = null, blankStatus = null, idleState = null;
let captured = false,
  regionOK = false;
let saveState = null,
  sessionStatus = null;
let homeAttached = 0;
let warmSelection = 0, wakingTab = 0, spareWake = 0, completedRow = 0, opening = null, movedRow = null, closedRow = null;

function receiveCheck(m) {
  if ((m.kind === "state" || m.kind === "tabInserted") && opening && state.tabs.length === opening.size && !opening.first)
    opening.first = {id:m.active, home:m.home, url:current().url, kind:m.kind, index:m.index, count:m.count};
  if (m.kind === "tabRemoved" && state.revision === m.revision && state.tabs.length === m.count &&
      !state.tabs.some(t => t.id === m.id)) closedRow = m;
  if (m.kind === "tabUpdated" && m.tab.id === m.active && !m.tab.busy &&
      state.revision === m.revision && current().id === m.tab.id && current().title === m.tab.title &&
      tabNodes.get(m.active)?.getAttribute("aria-selected") === "true" && addr.value === m.tab.url)
    completedRow = m.tab.id;
  if (m.kind === "tabActivated" && state.revision === m.revision && state.active === m.active &&
      current().id === m.tab.id && current().busy && !current().sleeping && addr.value === m.tab.url &&
      tabNodes.get(m.active)?.getAttribute("aria-selected") === "true") wakingTab = m.active;
  if (m.kind === "selection" && state.active === m.active && state.revision === m.revision &&
      tabNodes.get(m.active)?.getAttribute("aria-selected") === "true" && addr.value === current().url)
    warmSelection = m.active;
  if (m.kind === "tabMoved" && m.revision === state.revision && state.tabs[m.to]?.id === m.id)
    movedRow = m;
  if (m.kind === "sessionStatus") sessionStatus = m;
  if (m.kind === "memoryTargets") memoryTargets = m.targets;
  if (m.kind === "idleState") idleState = m.tabs;
  if (m.kind === "preparation") blankStatus = m;
  if (m.kind === "wakeSpare") spareWake = m.id;
  if (m.kind === "homeAttached") homeAttached = m.id;
  if (m.kind === "testFrame") frameValid = m.ok;
  if (m.kind === "saveStatus") saveState = m.value;
  if (m.kind === "captured") captured = m.ok;
  if (m.kind === "region") regionOK = m.ok;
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
    // Narrowing a query can change which copy of a duplicate address wins.
    const link = (title, suffix = "a") => ({title, url:"https://library.invalid/" + suffix});
    db = {...db, stars:[link("Bird"), link("Birdsong"), link("Seashell", "b")],
      history:[link("Birds of prey", "c")]};
    function checkMatches(term, titles) {
      query.value = term;
      suggestions(query);
      const hits = $$("#panel [data-go]").slice(1);
      if (hits.length !== titles.length ||
          hits.some((row, i) => row.querySelector("span").firstChild.textContent !== titles[i]))
        throw Error("Incorrect suggestions for " + term);
    }
    checkMatches("bir", ["Bird", "Birds of prey"]);
    checkMatches("birds", ["Birdsong", "Birds of prey"]);
    checkMatches("birds xyz", []);
    checkMatches("birds", ["Birdsong", "Birds of prey"]);
    checkMatches("sea", ["Seashell"]);
    db.stars = [link("Seascape", "d")];
    checkMatches("seas", ["Seascape"]);
    db.stars = [...Array.from({length:75}, () => link("Seashell")), link("Seasons")];
    checkMatches("sea", ["Seashell"]);
    checkMatches("seasons", ["Seasons"]);
    db = {...previous, stars, show_bar:true};
    query.value = "@bookmarks Nested";
    suggestions(query);
    const found = $$('#scopeResults[data-scope="bookmarks"] [data-go]');
    if (found.length !== 1 || found[0].dataset.go !== stars[1].url)
      throw Error("Bookmark scope");
    query.value = "@history nonexistent.test";
    suggestions(query);
    if (!$("#scopeEmpty") || $("#panel [data-go]")) throw Error("Empty local search");
    query.value = "@tabs";
    suggestions(query);
    if (!$("#scopeResults [data-select]") || +$("#scopeResults [data-select]").dataset.select !== state.tabs[0].id)
      throw Error("Tab scope");
  } finally {
    hide();
    query.value = text;
    db = previous;
    renderBar();
  }
}
async function checkHistoryMenu(wait, url) {
  const id = state.active;
  for (const [control, offset, title, expected] of [
    ["back", -1, "Luma First", url],
    ["forward", 1, "Luma Second", url + "second"],
  ]) {
    const selector = '#pageHistoryRows [data-history-offset="' + offset + '"]';
    $("#" + control).dispatchEvent(new MouseEvent("contextmenu", {bubbles:true, cancelable:true}));
    await wait("read " + control + " history for this tab", () => $(selector) &&
      $(selector).textContent.includes("127.0.0.1") && state.active === id);
    $(selector).click();
    await wait("jump via " + control + " history", () => !panel && state.active === id &&
      current().url === expected && current().title === title && !current().busy && db.history[0]?.url === expected);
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
  $("#groupHistory").click();
  await wait("group matching visits by site", () => $("#groupHistory").getAttribute("aria-pressed") === "true" &&
    $("#rows summary")?.dataset.historyHost === "127.0.0.1" && !$("#rows [data-go]"));
  $("#rows summary").click();
  await wait("expand history site", () => $("#rows details[open] [data-go]")?.dataset.go === url + "second");
  $("#groupHistory").click();
  await wait("ungroup matching visits", () => !$("#rows summary") && $("#rows [data-go]")?.dataset.go === url + "second");
  hide();
}
async function checkReadingList(wait, url) {
  const stars = db.stars, first = libraryRevision;
  action("readingList");
  if (document.activeElement !== $("#readingFilter") || $("#readingAdd").disabled)
    throw Error("Reading list opens for the selected page");
  $("#readingAdd").click();
  await wait("save a separate unread link", () => libraryRevision === first + 1 &&
    db.reading?.length === 1 && db.reading[0].url === url && !db.reading[0].read &&
    $("#readingRows [data-go]")?.dataset.go === url && $("#readingAdd").disabled);
  hide();
  addr.focus();
  addr.value = "@";
  addr.dispatchEvent(new Event("input"));
  await wait("pick a local search", () => $$('#scopeResults[data-scope="picker"] [data-scope-key]').length === 4);
  $('#scopeResults [data-scope-key="reading"]').click();
  if (addr.value !== "@reading " || document.activeElement !== addr)
    throw Error("Reading scope should be ready for typing");
  await wait("find a reading link from the address bar", () =>
    $('#scopeResults[data-scope="reading"] [data-go]')?.dataset.go === url && !db.reading[0].read);
  hide();
  addr.value = url;
  addr.blur();
  action("readingList");
  $("#readingRows [data-reading-mark]").click();
  await wait("mark saved link read", () => libraryRevision === first + 2 && db.reading[0]?.read &&
    !!$('#readingRows [data-read="true"]'));
  $("#readingRows [data-reading-mark]").click();
  await wait("mark saved link unread", () => libraryRevision === first + 3 && db.reading[0]?.read === false);
  $("#readingRows [data-reading-remove]").click();
  await wait("remove only the saved link", () => libraryRevision === first + 4 &&
    !db.reading.length && !$("#readingRows [data-go]") && !$("#readingAdd").disabled);
  if (stars !== db.stars || current().url !== url) throw Error("Reading list touched unrelated data");
  hide();
}
async function checkBookmarkEdits(wait, url) {
  await wait("saved bookmark icon", () => {
    const glyph = $("#star.saved svg");
    return glyph && glyph.getBoundingClientRect().width > 0 && getComputedStyle(glyph).fill !== "none";
  });
  await checkReadingList(wait, url);
  action("stars");
  $("#rows [data-action=editBookmark]").click();
  $("#bookmarkTitle").value = "First page";
  $("#bookmarkFolder").value = "new";
  $("#bookmarkFolder").dispatchEvent(new Event("change"));
  $("#newFolder").value = "Saved & edited";
  $("#saveBookmark").click();
  await wait("edit bookmark", () => !panel && db.stars[0]?.title === "First page" &&
    db.stars[0].folders?.[0] === "Saved & edited" && db.stars[0].url === url);
  action("stars");
  $("#exportBookmarks").click();
  await wait("export confirmation defaults to cancel", () => document.activeElement === $("#reviewCancel"));
  $("#reviewConfirm").click();
  await wait("export test HTML", () => $("#bookmarkMessage")?.textContent === "Bookmarks exported: 1");
  $("#importBookmarks").click();
  await wait("skip identical HTML bookmark", () => !!$("#reviewCancel") && !$("#reviewConfirm") &&
    $("#reviewDetails").textContent.includes("No new bookmarks"));
  $("#reviewCancel").click();
  hide();
  send("unstar", {index:0, url});
  await wait("remove test bookmark", () => db.stars.length === 0);
  action("stars");
  $("#importBookmarks").click();
  await wait("HTML preview before saving", () => !!$("#reviewConfirm") && db.stars.length === 0 &&
    document.activeElement === $("#reviewCancel"));
  $("#reviewConfirm").click();
  await wait("restore bookmark and folder from HTML", () => db.stars.length === 1 &&
    db.stars[0].title === "First page" && db.stars[0].folders[0] === "Saved & edited" &&
    db.stars[0].url === url && $("#bookmarkMessage")?.textContent === "Bookmarks imported: 1");
  hide();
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
  $("#chooseFolder").click();
  const moving = pathOf(db.stars[0]), chooser = $("#folderChoice");
  chooser.value = [...chooser.options].find(o => o.textContent === moving).value;
  chooser.dispatchEvent(new Event("change"));
  if (!$("#moveFolderUp").disabled || $("#moveFolderDown").disabled)
    throw Error("Check folder boundaries before moving");
  $("#moveFolderDown").click();
  await wait("move a folder down and keep it selected", () =>
    db.stars[1].folders?.[0] === "Open pages" && $("#moveFolderDown")?.disabled &&
    !$("#moveFolderUp").disabled && $("#folderChoice").selectedOptions[0]?.textContent === moving);
  $("#moveFolderUp").click();
  await wait("restore folder order and keep the selected path", () =>
    db.stars[0].folders?.[0] === "Open pages" && db.stars[1].title === "First page" &&
    $("#moveFolderUp")?.disabled && !$("#moveFolderDown").disabled &&
    $("#folderChoice").selectedOptions[0]?.textContent === moving);
  hide();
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
  $("#renameFolder").click();
  if ($("#folderCount").textContent !== "2" || $("#newFolder").value !== "Open pages")
    throw Error("Check folder membership before rename");
  $("#newFolder").value = "Reading list";
  $("#saveBookmark").click();
  await wait("rename the two saved pages", () => !panel && db.stars[0].folders?.[0] === "Reading list" &&
    db.stars[2].folders?.[0] === "Reading list" && !db.stars[1].folders?.length &&
    db.stars[3].folders?.[0] === "Saved & edited");
  action("stars");
  $("#chooseFolder").click();
  const renamed = [...$("#folderChoice").options].find(o => o.textContent === pathOf(db.stars[0]));
  if (!renamed) throw Error("Find the renamed folder");
  $("#folderChoice").value = renamed.value;
  $("#openFolder").click();
  if ($("#folderCount").textContent !== "2" || document.activeElement !== $("#panel .actions [data-action=hide]"))
    throw Error("Confirm opening the saved folder");
  if ($("#folderBackground").checked || $("#folderGroup").checked) throw Error("Unexpected folder defaults");
  $("#folderGroup").click();
  $("#folderBackground").click();
  $("#confirmFolder").click();
  await wait("open a folder without loading pages or switching tabs", () =>
    !panel && state.tabs.length === before + 2 && state.active === original && current().url === url &&
    state.tabs[before].url === url + "second" && state.tabs[before + 1].url === url &&
    state.tabs.slice(before).every(tab => tab.sleeping && !tab.busy && !tab.pinned));
  await wait("open both pages in one named group", () =>
    groupedTabs.get(state.tabs[before].id)?.name === "Reading list" &&
    groupedTabs.get(state.tabs[before].id) === groupedTabs.get(state.tabs[before + 1].id) &&
    groupedTabs.get(state.tabs[before].id).members.size === 2 && state.active === original);
  action("closeRight", priorIds.at(-1));
  $("#confirmTabs").click();
  await wait("close just the background folder", () => state.active === original &&
    state.tabs.length === before && state.tabs.every((tab, i) => tab.id === priorIds[i]));
  action("stars");
  $("#chooseFolder").click();
  $("#folderChoice").value = renamed.value;
  $("#openFolder").click();
  if ($("#folderBackground").checked || $("#folderGroup").checked) throw Error("Folder options did not reset");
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
  $("#tabmenu").click();
  const filterMode = $("#tabFilterMode");
  const filterTabsBy = value => {
    filterMode.value = value;
    filterMode.dispatchEvent(new Event("change"));
    return [...$$("#rows [data-select]")].map(row => +row.dataset.select);
  };
  await wait("filter pinned tabs by identity", () => {
    const ids = filterTabsBy("pinned");
    return ids.length === 1 && ids[0] === keep;
  });
  if (filterTabsBy("duplicates").length || filterTabsBy("sleeping").length ||
      filterTabsBy("all").length !== 3 || state.active !== middle)
    throw Error("Empty tabs must not appear as duplicate or sleeping pages");
  hide();
  movedRow = null;
  choose(last, "moveLeft", ["moveRight"]);
  await wait("move background tab left", () => state.active === middle &&
    state.tabs[1].id === last && state.tabs[2].id === middle &&
    movedRow?.id === last && movedRow.target === middle && movedRow.to === 1 && movedRow.from === 2);
  choose(last, "moveRight", ["moveLeft"]);
  await wait("move background tab right", () => state.active === middle &&
    state.tabs[1].id === middle && state.tabs[2].id === last &&
    movedRow?.id === last && movedRow.target === middle && movedRow.to === 2 && movedRow.from === 1);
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
  const opened = [];
  for (let i = 1; i <= 3; i++) {
    send("new");
    await wait("add tab to mark " + i, () => state.tabs.length === i + 1 && !current().pinned);
    opened.push(state.active);
  }
  const [a, b, c] = opened;
  function mark(...ids) {
    for (const id of ids) tabNodes.get(id).dispatchEvent(new MouseEvent("mousedown", {
      bubbles:true, cancelable:true, button:0, metaKey:isMac, ctrlKey:!isMac,
    }));
  }
  const ordered = ids => ids.every((id, index) => state.tabs[index].id === id &&
    tablist.children[index].dataset.tab === String(id)) && state.active === c &&
    markedTabs.size === 2 && markedTabs.has(a) && markedTabs.has(b) && state.tabs[0].pinned;
  mark(b, a);
  choose(b, "tabGroup", []);
  $("#tabGroupName").value = "Test & notes";
  $("#tabGroupName").dispatchEvent(new Event("input"));
  $('input[name="tabGroupColor"][value="teal"]').click();
  $("#saveTabGroup").click();
  const grouped = () => {
    const group = tabNodes.get(a).dataset.group;
    return group && tabNodes.get(b).dataset.group === group && !tabNodes.get(c).dataset.group &&
      [a, b].every(id => tabNodes.get(id).dataset.groupColor === "teal" &&
        tabNodes.get(id).getAttribute("aria-label").includes("Test & notes"));
  };
  await wait("assign a color and name to marked tabs", () => !panel && grouped());
  clearMarks();
  const groupButton = id => tabNodes.get(id)?.querySelector("[data-group-toggle]");
  groupButton(a).click();
  await wait("collapse two tabs and keep all four open", () => state.active === c &&
    state.tabs.length === 4 && tablist.children.length === 3 && !tabNodes.get(b)?.isConnected &&
    groupButton(a)?.getAttribute("aria-expanded") === "false" && groupButton(a).textContent === "2");
  send("select", {id:b});
  await wait("select a hidden tab and reveal its group", () => state.active === b &&
    tablist.children.length === 4 && grouped() && groupButton(b)?.getAttribute("aria-expanded") === "true");
  groupButton(a).click();
  await wait("keep the active group member visible", () => state.active === b &&
    !tabNodes.get(a)?.isConnected && groupButton(b)?.getAttribute("aria-expanded") === "false");
  groupButton(b).click();
  await wait("expand the group without changing tabs", () =>
    state.active === b && tablist.children.length === 4 && grouped());
  send("select", {id:c});
  await wait("return to the ungrouped tab", () => state.active === c && grouped());
  choose(a, "tabGroup", []);
  $("#markGroup").click();
  await wait("select a named group without switching pages", () => !panel && ordered([keep, a, b, c]));
  choose(b, "moveMarkedRight", ["moveMarkedLeft"]);
  await wait("move two marked tabs right without changing selection", () => ordered([keep, c, a, b]));
  choose(a, "moveMarkedLeft", ["moveMarkedRight"]);
  await wait("move marked tabs back to pin boundary", () => ordered([keep, a, b, c]));
  const drag = (from, to) => {
    tablist.ondragstart({target:tabNodes.get(from), dataTransfer:{setData() {}}});
    tablist.ondrop({target:tabNodes.get(to), preventDefault() {}, stopPropagation() {}});
    tablist.ondragend();
  };
  drag(a, c);
  await wait("drop marked tabs together", () => ordered([keep, c, a, b]));
  drag(b, c);
  await wait("reverse marked drag", () => grouped() && ordered([keep, a, b, c]));
  clearMarks();
  const order = [keep, a, c, b];
  mark(c, a);
  choose(c, "pinMarked", []);
  await wait("pin marked tabs in strip order", () => !markedTabs.size && state.active === c &&
    state.tabs.every((t, i) => t.id === order[i] && t.pinned === (i < 3)));
  if (tabNodes.get(a).dataset.group || !tabNodes.get(b).dataset.group)
    throw Error("Pinning should remove only the pinned tab from its group");
  mark(a, c);
  choose(a, "unpinMarked", []);
  await wait("unpin without selecting or reordering", () => !markedTabs.size && state.active === c &&
    state.tabs.every((t, i) => t.id === order[i] && t.pinned === (i === 0)));
  mark(a, keep, c);
  choose(c, "closeMarked", []);
  if (!$("#markedSummary").textContent.includes("2") ||
      document.activeElement !== $("#panel .actions [data-action=hide]")) throw Error("Marked close prompt");
  $("#confirmMarked").click();
  await wait("close marked tabs except pins and select nearest survivor", () =>
    !markedTabs.size && state.active === b && state.tabs.length === 2 && state.tabs[0].id === keep && state.tabs[0].pinned);
  closedRow = null;
  send("close", {id:b});
  await wait("return to pinned tab", () => state.tabs.length === 1 && state.active === keep &&
    closedRow?.id === b && closedRow.count === 1 && closedRow.index === 1);
  send("togglePinned", { id: keep });
  await wait("return to original tab", () => !current().pinned);
}
async function checkBackgroundLink(wait, origin) {
  const url = origin + "queued-link", id = state.active, count = state.tabs.length;
  const unvisited = () => !db.history.some(link => link.url === url);
  const revision = state.revision;
  send("openBackground", { id: id + 1, url });
  send("openBackground", { id, url: "ignored text" });
  send("openBackground", { id, url });
  await wait("append a background link without loading it", () => {
    const last = state.tabs.at(-1);
    return state.revision === revision + 1 && state.active === id && state.tabs.length === count + 1 &&
      last.url === url && last.sleeping && !last.busy && !last.pinned && unvisited() &&
      tabNodes.get(last.id)?.getAttribute("aria-selected") === "false";
  });
  const added = state.tabs.at(-1).id;
  if (isWindows) {
    sessionStatus = null;
    send("testSession");
    await wait("no added Windows page controller before selection", () =>
      sessionStatus?.views === count && unvisited());
  }
  wakingTab = spareWake = 0;
  send("select", {id:added});
  await wait("activate only the selected sleeping row", () => wakingTab === added);
  await wait("load a background link on selection", () =>
    state.active === added && !current().busy && !current().sleeping && current().title === "Luma First" &&
    current().url === url && db.history[0]?.url === url);
  if (spareWake) throw Error("Used a spare while disabled");
  send("select", {id});
  await wait("reselect original after background link", () => state.active === id);
  send("close", {id:added});
  await wait("close background link", () => state.active === id && state.tabs.length === count &&
    !state.tabs.some(t => t.id === added));
}
async function checkPreparation(wait, testExpiry) {
  const original = state.active;
  const type = value => {
    addr.focus();
    addr.value = value;
    addr.dispatchEvent(new InputEvent("input", { bubbles:true, inputType:"insertText", data:value }));
  };
  const status = async (label, expected) => {
    blankStatus = null;
    send("testPreparation");
    await wait(label, () => blankStatus?.pending === expected && !blankStatus.view && !blankStatus.busy &&
      state.home && current().url === "" && !current().busy && original === state.active);
  };
  send("preparePage", {id:original});
  await status("new tab preparation defaults to off", false);
  action("settings");
  const toggle = $('#prepareSetting input[data-switch="prepareNewTabs"]');
  if (!toggle || toggle.checked || !$("#prepareNote")?.textContent) throw Error("Missing new tab preparation");
  toggle.click();
  await wait("enable new tab preparation", () => db.prepare_new_tabs && toggle.checked);
  hide();
  type("@tabs");
  await status("no preparation for tab search", false);
  type("a");
  await status("prepare one blank view without navigating", true);
  send("cancelPrepare", {id:original + 1});
  await status("ignore a stale cancellation", true);
  if (testExpiry) {
    // Leave the draft focused for the real Win32 timer, with no blur or cancellation.
    await new Promise(resolve => setTimeout(resolve, 11000));
    if (document.activeElement !== addr || addr.value !== "a") throw Error("Lost idle address draft");
    await status("release the idle blank view after ten seconds", false);
    type("");
    type("a");
    await status("prepare a fresh view after expiry", true);
  }
  type("");
  await status("release the view when the draft is cleared", false);
  type("a");
  await status("prepare again after clearing", true);
  // A hidden self-test window can be inactive throughout, so Chromium may
  // skip the focus event when the DOM focus moves away.
  addr.blur();
  addr.dispatchEvent(new FocusEvent("blur"));
  await status("release the view on blur", false);
  type("ab");
  await status("prepare after refocusing", true);
  send("prepareNewTabs", {enabled:false});
  await wait("disable new tab preparation", () => !db.prepare_new_tabs);
  await status("release the view when disabled", false);
  type("");
  hide();
}
async function checkNextView(wait, url) {
  const original = state.active, count = state.tabs.length;
  const status = async (label, enabled, home = false) => {
    blankStatus = null;
    send("testPreparation");
    await wait(label, () => blankStatus?.nextEnabled === enabled && !blankStatus.busy &&
      blankStatus.view !== home && state.home === home && !current().busy);
    return blankStatus;
  };
  const toggle = async enabled => {
    action("settings");
    const input = $('#nextViewSetting input[data-switch="prepareNextView"]');
    if (!input || input.checked === enabled || !$("#nextViewNote")?.textContent)
      throw Error("Next tab preference");
    input.click();
    await wait("save next tab setting " + enabled, () =>
      (db.prepare_next_view === true) === enabled && !db.prepare_new_tabs && input.checked === enabled);
    hide();
  };
  const empty = await status("no initial next view", false);
  if (empty.pending || empty.source || empty.reserved) throw Error("Prepared by default");
  await toggle(true);
  const live = await status("prepare on the current page", true);
  if (!live.pending || live.source !== "next" || !(live.reserved > Math.max(...state.tabs.map(t => t.id))))
    throw Error("Missing reservation");
  send("new");
  await wait("inherit the reservation on Home", () => state.home && state.active === live.reserved &&
    state.tabs.length === count + 1 && !current().url && document.activeElement === addr);
  const home = await status("keep Home empty", true, true);
  if (!home.pending || home.reserved !== live.reserved || home.source !== "next") throw Error("Wrong Home reservation");
  addr.blur();
  addr.dispatchEvent(new FocusEvent("blur"));
  const released = await status("cancel inherited view on blur", true, true);
  if (released.pending || released.reserved || released.source) throw Error("Kept inherited view");
  send("close", {id:live.reserved});
  await wait("back to original after cancelling", () => state.active === original && !state.home);
  const none = await status("no spare after returning to the previous tab", true);
  if (none.pending || none.source || none.reserved) throw Error("Rearmed on selection");
  send("new");
  await wait("focus a fresh tab without a spare", () => state.home && state.active > live.reserved &&
    state.tabs.length === count + 1 && !current().url && document.activeElement === addr);
  const fresh = await status("prepare after opening a fresh tab", true, true);
  if (!fresh.pending || fresh.reserved !== state.active || fresh.source !== "next")
    throw Error("Missing fresh Home reservation");
  send("cancelPrepare", {id:live.reserved});
  if ((await status("ignore cancellation for closed tab", true, true)).reserved !== fresh.reserved)
    throw Error("Stale cancellation removed the new reservation");
  send("close", {id:fresh.reserved});
  await wait("return from newly prepared Home", () => state.active === original && !state.home);
  if ((await status("release reservation on close", true)).pending) throw Error("Retained closed tab");
  // Start from a fresh Home and wait for a blank before submitting.
  // The host confirms attachment before publishing the selected page.
  send("new");
  await wait("focus Home for prepared Enter", () => state.home && document.activeElement === addr &&
    state.tabs.length === count + 1 && !current().url);
  const draft = state.active;
  blankStatus = null;
  await wait("prepare a blank for Enter", () => {
    if (blankStatus?.ready && blankStatus.reserved === draft && !blankStatus.view) return true;
    send("testPreparation");
    return false;
  });
  addr.value = url + "second";
  addr.dispatchEvent(new InputEvent("input", {bubbles:true, inputType:"insertFromPaste"}));
  addr.dispatchEvent(new KeyboardEvent("keydown", {key:"Enter", bubbles:true, cancelable:true}));
  await wait("attach Home before the first page layout", () => homeAttached === draft && state.active === draft &&
    !state.home && !current().busy && current().url === url + "second" &&
    current().title === "Luma Second" && state.tabs.length === count + 1);
  send("close", {id:draft});
  await wait("return from prepared Enter", () => state.active === original && state.tabs.length === count);
  const queued = url + "spare-wake";
  send("openBackground", {id:original, url:queued});
  await wait("queue a link without loading it", () => state.active === original &&
    state.tabs.length === count + 1 && state.tabs.at(-1).url === queued && state.tabs.at(-1).sleeping);
  const sleeper = state.tabs.at(-1).id;
  send("open", {url});
  await wait("navigate with preparation enabled", () => current().url === url &&
    current().title === "Luma First" && !current().busy && state.tabs.length === count + 2);
  const first = state.active, armed = await status("prepare just one more view", true);
  if (armed.source !== "next" || !armed.pending || armed.reserved !== first + 1) throw Error("New reservation");
  send("open", {url:url + "second"});
  await wait("open the reserved tab without a duplicate", () => state.active === armed.reserved &&
    state.tabs.length === count + 3 && current().url === url + "second" &&
    current().title === "Luma Second" && !current().busy);
  blankStatus = sessionStatus = null;
  send("testSession");
  await wait("complete a spare before manual selection", () => {
    if (blankStatus?.ready && blankStatus.source === "next" &&
        blankStatus.reserved === armed.reserved + 1 && sessionStatus?.views === count + 2) return true;
    send("testPreparation");
    return false;
  });
  const later = url + "still-asleep";
  send("openBackground", {id:armed.reserved, url:later});
  await wait("keep the same spare across a background insertion", () =>
    state.active === armed.reserved && state.tabs.length === count + 4 &&
    state.tabs.at(-1).url === later && state.tabs.at(-1).sleeping);
  const queuedId = state.tabs.at(-1).id, retained = await status("keep spare without requesting a page", true);
  if (retained.source !== "queued" || !retained.ready || retained.reserved !== queuedId)
    throw Error("Lost the prepared view on background insertion");
  if (!state.tabs.find(t => t.id === sleeper)?.sleeping || db.history.some(link => link.url === queued))
    throw Error("Loaded a queued page before selection");
  wakingTab = spareWake = 0;
  const row = tabNodes.get(sleeper);
  row.focus();
  row.dispatchEvent(new KeyboardEvent("keydown", {key:"Enter", bubbles:true, cancelable:true}));
  await wait("reuse a completed spare when selecting a sleeping tab", () =>
    spareWake === sleeper && wakingTab === sleeper && state.active === sleeper && !current().busy &&
    !current().sleeping && current().title === "Luma First" && current().url === queued &&
    db.history[0]?.url === queued && state.tabs.length === count + 4 && state.tabs.at(-1).sleeping);
  await toggle(false);
  const off = await status("disable next views", false);
  if (off.pending || off.reserved || off.source) throw Error("Kept spare after disabling");
  send("select", {id:original});
  for (const id of [first, armed.reserved, sleeper, queuedId]) send("close", {id});
  await wait("restore original after preparation", () => state.active === original && state.tabs.length === count);
}
async function checkWindowSize(wait, home) {
  const width = innerWidth, active = state.active, revision = state.revision;
  const page = current().url, label = home ? "home" : "page";
  const button = $("#max"), title = button.title;
  addr.focus();
  addr.value = "Unsubmitted address";
  const sameTab = () => state.active === active && current().url === page &&
    state.home === home && button.title === title && addr.value === "Unsubmitted address";
  send("testResize", {wider:true});
  await wait("widen hidden " + label, () => innerWidth > width && sameTab());
  send("testResize", {wider:false});
  await wait("restore hidden " + label, () => innerWidth === width && sameTab());
  // Home has no asynchronous favicon or page-title traffic.
  if (home && state.revision !== revision) throw Error("Resize republished the tabs");
  resetSearchField(addr, page || "");
  addr.blur();
}
async function checkIdlePause(wait, previous, draft, targets) {
  const field = () => $('#panel input[data-switch="pauseIdleTabs"]');
  const snapshot = async (label, id = 0) => {
    idleState = null;
    await wait(label, () => {
      if (idleState?.length === 2 && idleState.every(row => row.paused === (row.id === id)) &&
          idleState.some(row => row.id === previous) && idleState.some(row => row.id === draft)) return true;
      send("testIdleState");
      return false;
    });
  };
  const select = async () => {
    send("select", {id:draft});
    await wait("resume without losing the unsent form", () => state.active === draft &&
      current().title === "Draft retained" && !current().busy && !current().sleeping);
  };
  const background = async () => {
    send("select", {id:previous});
    await wait("hide draft before pausing", () => state.active === previous && !current().busy &&
      state.tabs.some(t => t.id === draft && !t.sleeping && !t.busy && t.title === "Draft hidden"));
  };
  await background();
  send("testIdleSweep");
  await snapshot("idle tabs stay awake by default");
  action("settings");
  if (!field()?.matches(":enabled") || field().checked || !$("#idleNote").textContent)
    throw Error("Missing idle pause control");
  field().click();
  await wait("opt into idle tab pausing", () => db.pause_idle_tabs && field()?.checked);
  hide();
  await snapshot("enabling pause leaves recent tabs awake");
  send("testIdleSweep");
  await snapshot("only the hidden page pauses", draft);
  await select();
  await snapshot("selection resumes the page");
  await background();
  send("testIdleSweep");
  await snapshot("the same page can pause again", draft);
  send("toggleMemory");
  await wait("switch to live background memory reduction", () => db.reduce_background_memory && !db.pause_idle_tabs);
  await snapshot("switching to live memory reduction wakes paused tabs");
  await targets("use the live memory target", true);
  send("pauseIdleTabs", {enabled:true});
  await wait("switch back to idle pausing", () => !db.reduce_background_memory && db.pause_idle_tabs);
  await targets("reset memory before pausing", false);
  send("testIdleSweep");
  await snapshot("pause again after swapping modes", draft);
  send("pauseIdleTabs", {enabled:false});
  await wait("turn off idle pause", () => !db.pause_idle_tabs);
  await snapshot("turning off idle pause wakes hidden tabs");
  await select();
}
async function checkLiveDraft(wait, url) {
  const previous = state.active;
  const targets = async (label, low) => {
    memoryTargets = null;
    send("testMemoryTargets");
    await wait(label, () => memoryTargets?.length === 2 &&
      memoryTargets.some(t => t.id === state.active && t.low === false) &&
      memoryTargets.some(t => t.id !== state.active && t.low === low));
  };
  send("open", { url: url + "live-draft" });
  await wait("open an unsent draft", () => current().title === "Draft ready" && !current().busy);
  const draft = state.active;
  await targets("normal memory targets by default", false);
  action("settings");
  const memorySwitch = $('#panel input[data-switch="toggleMemory"]');
  if (!memorySwitch || memorySwitch.checked) throw Error("Expected memory control off");
  memorySwitch.click();
  await wait("enable background memory reduction", () => db.reduce_background_memory && memorySwitch.checked);
  hide();
  await targets("lower the previous page target", true);
  send("select", { id: previous });
  await wait("keep draft page running in the background", () => state.active === previous &&
    state.tabs.some(t => t.id === draft && !t.sleeping && t.title === "Draft hidden"));
  await targets("lower the background draft target", true);
  send("select", { id: draft });
  await wait("keep form contents after switching back", () =>
    state.active === draft && current().title === "Draft retained" && !current().busy);
  await targets("restore normal target for the draft", true);
  send("toggleMemory");
  await wait("disable background memory reduction", () => !db.reduce_background_memory);
  await targets("clear background memory targets", false);
  if (isWindows) await checkIdlePause(wait, previous, draft, targets);
  send("close", { id: draft });
  await wait("close draft and return to original tab", () => state.active === previous &&
    !state.tabs.some(t => t.id === draft));
}
async function checkHomeControl(wait, url) {
  const count = state.tabs.length, original = state.active;
  const button = () => $("#homeButton");
  if (db.show_home || db.home_url || button()?.offsetWidth) throw Error("Home defaults");
  action("settings");
  const search = $("#settingsSearch");
  if (document.activeElement !== search) throw Error("Settings search focus");
  search.value = tr("Show Home button");
  search.dispatchEvent(new Event("input", {bubbles:true}));
  const enter = new KeyboardEvent("keydown", {key:"Enter", bubbles:true, cancelable:true});
  search.dispatchEvent(enter);
  if (!enter.defaultPrevented || document.activeElement !== $("#showHome") ||
      !$("#showHome").offsetWidth || $("#language").offsetWidth || db.show_home)
    throw Error("Settings search target");
  $("#showHome").click();
  $("#saveHome").click();
  await wait("show Home without changing the startup page", () => db.show_home && !db.home_url &&
    db.startup === "new" && button()?.offsetWidth && $("#homeStatus")?.textContent);
  hide();
  const rows = state.tabs;
  button().click();
  await wait("go Home in the current tab", () => state.home && state.forward &&
    state.active === original && state.tabs.length === count);
  if (state.tabs !== rows || addr.value || !current().title) throw Error("Home tab update");
  $("#forward").click();
  await wait("return from Home without losing this page", () => !state.home && state.active === original &&
    current().title === "Luma Second" && !current().busy);
  if (state.tabs !== rows || addr.value !== current().url) throw Error("Forward tab update");
  send("setHome", {enabled:true, url});
  await wait("set the isolated test Home address", () => db.home_url === url && db.show_home);
  $("#newtab").click();
  await wait("new tab stays blank with a configured Home", () => state.active !== original &&
    state.tabs.length === count + 1 && state.home && !current().busy);
  const added = state.active, newRows = state.tabs;
  button().click();
  await wait("use the configured Home address in this tab", () => current().title === "Luma First" &&
    state.active === added && !state.home && !current().busy && state.tabs.length === count + 1);
  if (state.tabs !== newRows || addr.value !== current().url) throw Error("Custom Home tab update");
  $("#site").click();
  $('#panel [data-action="sharePage"]').click();
  if ($("#shareAddress").value !== current().url.split(/[?#]/)[0] || $("#pageQr"))
    throw Error("Check the address before creating a QR code");
  $("#createQr").click();
  await wait("generate the page QR code locally", () => $("#pageQr")?.width > 0 &&
    document.activeElement === $("#pageQr") && state.active === added);
  send("select", {id:original});
  await wait("reselect the original page after testing Home", () => state.active === original && !$("#pageQr"));
  send("close", {id:added});
  await wait("return to the original page after testing Home", () => state.active === original &&
    state.tabs.length === count && current().title === "Luma Second");
  send("setHome", {enabled:false, url:""});
  await wait("clear the Home address and hide its button", () =>
    !db.show_home && !db.home_url && !button()?.offsetWidth);
}
async function checkSiteSearch(wait) {
  const template = "https://library.invalid/find?q=%s";
  action("settings");
  $("#panel [data-action=siteSearch]").click();
  $("#addSiteSearch").click();
  for (const [id, value] of [["#siteKeyword", "books"], ["#siteTemplate", template]]) {
    $(id).value = value;
    $(id).dispatchEvent(new Event("input", {bubbles:true}));
  }
  $("#saveSiteSearch").click();
  await wait("save search shortcut", () => db.site_search?.length === 1 &&
    db.site_search[0].template === template && $("#siteSearchRows [data-edit-site]"));
  hide();
  action("settings");
  const chooseEngine = name => {
    const select = $("#engine");
    select.value = name;
    select.dispatchEvent(new Event("change"));
  };
  chooseEngine("@books");
  await wait("choose a saved shortcut as the default", () => db.engine === "@books" &&
    db.default_site?.template === template && $("#engineDestination")?.textContent.includes("library.invalid") &&
    $("#engine").value === "@books" && addr.placeholder.includes("library.invalid") &&
    $("#logo").textContent.includes("@books") && state.home);
  chooseEngine("Google");
  await wait("restore the original provider", () => db.engine === "Google" && !db.default_site &&
    $("#engine").value === "Google" && addr.placeholder.includes("Google") && state.home);
  hide();
  addr.focus();
  addr.value = "@books A & B";
  addr.dispatchEvent(new Event("input", {bubbles:true}));
  await wait("preview search host without navigating", () => state.home &&
    $("#siteSearchHost")?.textContent.includes("library.invalid"));
  hide();
  addr.value = "";
  addr.blur();
  action("settings");
  $("#panel [data-action=siteSearch]").click();
  $("#siteSearchRows [data-remove-site]").click();
  $("#confirmSiteRemoval").click();
  await wait("remove search shortcut", () => !db.site_search?.length && $("#addSiteSearch") &&
    !$("#siteSearchRows [data-edit-site]"));
  hide();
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
  // Check the compact message itself even if a later page event sends a full snapshot.
  warmSelection = 0;
  send("select", { id: original });
  await wait("warm switch before unloading", () => warmSelection === original && state.active === original &&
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
  send("select", { id: second });
  await wait("reload the other copy", () => state.active === second && !current().sleeping &&
    !current().busy && current().title === "Luma First" && current().url === url);
  send("select", { id: original });
  await wait("prepare marked tab unload", () => state.active === original &&
    canUnload(tab(first)) && canUnload(tab(second)));
  for (const id of [pinned, first]) {
    tabNodes.get(id).dispatchEvent(new MouseEvent("mousedown", {
      bubbles:true, cancelable:true, button:0, metaKey:isMac, ctrlKey:!isMac,
    }));
  }
  tabNodes.get(first).dispatchEvent(new MouseEvent("contextmenu", { bubbles:true, cancelable:true }));
  $('#tabContext [data-action="unloadMarked"]').click();
  if ($("#unloadBackgroundCount").textContent !== "1" ||
      document.activeElement !== $("#panel .actions [data-action=hide]")) throw Error("Marked unload prompt");
  $("#confirmUnloadBackground").click();
  await wait("unload marked copy only and protect the pinned page", () =>
    state.active === original && tab(first).sleeping && !tab(pinned).sleeping && !tab(second).sleeping &&
    !markedTabs.size && state.tabs.every((t, i) => t.id === order[i]));
  const saved = db.stars.length;
  for (const id of [pinned, first]) {
    tabNodes.get(id).dispatchEvent(new MouseEvent("mousedown", {
      bubbles:true, cancelable:true, button:0, metaKey:isMac, ctrlKey:!isMac,
    }));
  }
  tabNodes.get(pinned).dispatchEvent(new MouseEvent("contextmenu", { bubbles:true, cancelable:true }));
  $('#tabContext [data-action="bookmarkMarked"]').click();
  if (document.activeElement !== $("#newFolder")) throw Error("Marked bookmark folder focus");
  $("#newFolder").value = "Marked pages";
  $("#saveBookmark").click();
  await wait("save the pinned and sleeping copies only", () =>
    !panel && !markedTabs.size && db.stars.length === saved + 2 &&
    db.stars.slice(0, 2).every(b => b.url === url && b.folders?.[0] === "Marked pages") &&
    state.active === original && tab(first).sleeping && tab(pinned).pinned && !tab(second).sleeping);
  for (const id of [second, first]) {
    tabNodes.get(id).dispatchEvent(new MouseEvent("mousedown", {
      bubbles:true, cancelable:true, button:0, metaKey:isMac, ctrlKey:!isMac,
    }));
  }
  const editGroup = () => {
    tabNodes.get(first).dispatchEvent(new MouseEvent("contextmenu", { bubbles:true, cancelable:true }));
    $('#tabContext [data-action="tabGroup"]').click();
  };
  editGroup();
  $("#tabGroupName").value = "Saved & sleeping";
  $("#saveTabGroup").click();
  await wait("group a sleeping tab with a live copy", () => !panel &&
    groupedTabs.get(first)?.name === "Saved & sleeping" && groupedTabs.get(second) === groupedTabs.get(first));
  editGroup();
  $("#bookmarkGroup").click();
  if (document.activeElement !== $("#newFolder") || $("#newFolder").value !== "Saved & sleeping" ||
      $("#bookmarkGroupCount").textContent !== tr("Open pages to save: {count}", {count:2})) throw Error("Group bookmark preview");
  $("#newFolder").value = "Saved group";
  $("#saveBookmark").click();
  await wait("bookmark both copies without waking or renaming the group", () =>
    !panel && markedTabs.size === 2 && markedTabs.has(first) && markedTabs.has(second) &&
    db.stars.length === saved + 4 && db.stars.slice(0, 2).every(b => b.url === url && b.folders?.[0] === "Saved group") &&
    groupedTabs.get(first)?.name === "Saved & sleeping" && groupedTabs.get(second) === groupedTabs.get(first) &&
    state.active === original && tab(first).sleeping && !tab(second).sleeping && tab(pinned).pinned);
  clearMarks();
  for (const id of opened) send("close", { id });
  await wait("restore tabs after background unload", () => state.active === original &&
    state.tabs.length === before.length && state.tabs.every((t, i) => t.id === before[i]));
  action("menu");
  $("#panel [data-action=recentTabs]").click();
  await wait("list three recently closed copies", () => !$("#recentRows").hasAttribute("aria-busy") &&
    [0, 1, 2].every(i => $("#recentRows").children[i]?.title === url));
  const filter = $("#recentFilter");
  filter.value = new URL(url).host;
  filter.dispatchEvent(new Event("input"));
  $("#recentRows").children[1].click();
  await wait("reopen a selected closed copy", () => !panel && state.tabs.length === before.length + 1 &&
    current().url === url && !current().busy && current().title === "Luma First" && !before.includes(state.active));
  const reopened = state.active;
  await wait("keep the selected copy unpinned", () => !current().pinned &&
    state.tabs[before.length].id === reopened && !opened.includes(reopened));
  send("reopen");
  await wait("reopen the pinned copy at the start", () => current().pinned && current().url === url &&
    !current().busy && current().title === "Luma First" && state.tabs[0].id === state.active &&
    !opened.includes(state.active) && state.tabs.length === before.length + 2);
  const restoredPin = state.active;
  send("reopen");
  await wait("reopen the earlier copy before its neighbor", () => current().url === url && !current().pinned &&
    !current().busy && state.tabs.length === before.length + 3 && state.tabs.at(-2).id === state.active &&
    state.tabs.at(-1).id === reopened && state.tabs[0].id === restoredPin && !opened.includes(state.active));
  const earlier = state.active;
  send("select", { id: original });
  for (const id of [restoredPin, earlier, reopened]) send("close", {id});
  await wait("return after reopening", () => state.active === original &&
    state.tabs.length === before.length && state.tabs.every((t, i) => t.id === before[i]));
  send("open", {url:url + "second"});
  await wait("open a page over Home", () => current().title === "Luma Second" && !current().busy &&
    state.tabs.length === before.length + 1);
  const homeId = state.active;
  send("back");
  await wait("Home has a forward page", () => state.home && state.forward && state.active === homeId);
  send("close", {id:homeId});
  // Unpinning can move the original page ahead of another tab. Closing
  // the rightmost tab selects its neighbor, regardless of previous focus.
  await wait("close Home with a hidden page", () => state.active === before.at(-1) &&
    state.tabs.length === before.length && state.tabs.every((t, i) => t.id === before[i]));
  if (state.active !== original) {
    send("select", {id:original});
    await wait("return to the original page after closing Home", () => state.active === original);
  }
  action("recentTabs");
  await wait("exclude Home's hidden page from recently closed", () =>
    !$("#recentRows").hasAttribute("aria-busy") && $("#recentRows").firstElementChild?.title === url);
  hide();
}
async function checkUnloadTab(wait, url) {
  const original = state.active, count = state.tabs.length;
  opening = {size:count + 1};
  completedRow = 0;
  send("open", { url });
  await wait("open page to unload", () => state.tabs.length === count + 1 &&
    current().url === url && !current().busy && current().title === "Luma First");
  const id = state.active;
  await wait("new tab publishes the destination without a blank Home", () =>
    opening.first?.id === id && !opening.first.home && opening.first.url === url);
  await wait("insert one busy page row", () => opening.first.kind === "tabInserted" &&
    opening.first.count === count + 1 && opening.first.index === count);
  opening = null;
  await wait("single-row update completes the visible tab", () => completedRow === id);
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
  closedRow = null;
  send("close", { id });
  await wait("close restored page", () => state.active === original && state.tabs.length === count && !target() &&
    closedRow?.id === id && closedRow.index === count && closedRow.count === count);
}
async function checkRetry(wait, url) {
  const original = state.active, count = state.tabs.length;
  const direct = url + "retry-direct", target = url + "retry-target", submit = url + "retry-submit";
  send("open", {url:direct});
  await wait("offer retry after a direct connection reset", () => state.tabs.length === count + 1 &&
    current().url === direct && !current().busy && canRetry(current()) && $("#reload").dataset.action === "retry");
  if (db.history.some(t => t.url === direct)) throw Error("Failed page became a visit");
  const id = state.active, token = state.retry;
  send("open", {url:url + "retry-arm"});
  await wait("arm retry from a separate tab", () => state.active !== id && !state.retry &&
    current().url === url + "retry-arm" && !current().busy && /^Ready [1-9]\d*$/.test(current().title));
  const control = state.active, hits = Number(current().title.split(" ")[1]) + 1;
  send("retry", {id, token});
  send("select", {id});
  send("close", {id:control});
  send("retry", {id, token:token + 1});
  send("retry", {id, token, url:submit});
  send("syncTabs");
  await wait("reject background and altered retries", () => state.active === id &&
    state.tabs.length === count + 1 && state.retry === token);
  $("#reload").click();
  send("retry", {id, token});
  await wait("retry original address once", () => state.active === id && current().url === direct &&
    !current().busy && !state.retry && current().title === "Direct " + hits && db.history[0]?.url === direct);
  if (!isWindows) {
    send("select", {id:original});
    send("close", {id});
    await wait("close WebKit retry probe", () => state.active === original && state.tabs.length === count);
    return;
  }
  go(url + "retry-redirect");
  await wait("no retry on redirected failure", () => state.active === id && current().url === target &&
    !current().busy && !state.retry && $("#reload").dataset.action === "reload");
  const counts = async (label, path, tab, expected) => {
    await wait(label, () => state.active === tab && current().url === url + path &&
      !current().busy && /^Requests(?: \d+){5}$/.test(current().title));
    const observed = current().title.split(" ").slice(1).map(Number);
    const names = ["direct GET", "redirected GET", "accepted POST", "interrupted POST", "wrong method"];
    expected.forEach((value, i) => {
      if (value === null ? observed[i] < 1 : observed[i] !== value)
        throw Error(label + " — " + names[i] + " expected " + (value ?? "at least one") + ", observed " + observed[i]);
    });
    return observed;
  };
  go(url + "retry-counts");
  const [, redirects] = await counts("record redirected GET attempts", "retry-counts", id, [hits, null, 0, 0, 0]);
  go(url + "retry-valid-form");
  await wait("exactly one successful form POST", () => state.active === id && !current().busy &&
    current().url === url + "retry-accept" && !state.retry && current().title === "Accepted 1");
  send("retry", {id, token});
  go(url + "retry-form");
  await wait("no retry after POST", () => state.active === id && current().url === submit &&
    !current().busy && !state.retry && $("#reload").dataset.action === "reload");

  // WebView2 can reconnect internally before reporting the interrupted POST.
  // Read the resulting counters in another tab, leaving the failed form open.
  send("open", {url:url + "retry-counts"});
  await wait("read failed POST attempts from another tab", () => state.active !== id && state.tabs.length === count + 2);
  const audit = state.active;
  const baseline = await counts("capture interrupted POST baseline", "retry-counts", audit, [hits, redirects, 1, null, 0]);
  send("select", {id});
  await wait("return to failed form", () => state.active === id && current().url === submit && !state.retry);
  const revision = state.revision;
  action("retry");
  send("retry", {id, token});
  send("syncTabs");
  await wait("stale retry leaves failed form in place", () => state.revision > revision &&
    state.active === id && current().url === submit && !current().busy && !state.retry);
  send("select", {id:audit});
  await wait("return to counter tab", () => state.active === audit);
  go(url + "retry-audit");
  await counts("no extra GET or POST after retry", "retry-audit", audit, baseline);
  send("select", {id:original});
  send("close", {id:audit});
  send("close", {id});
  await wait("close retry probe", () => state.active === original && state.tabs.length === count);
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
    if (isMac) send("testStep", { label });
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
    await checkSiteSearch(wait);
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
    await checkHistoryMenu(wait, url);
    await checkHomeControl(wait, url);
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
    await checkBackgroundLink(wait, url);
      await checkRetry(wait, url);
    send("finishCheck", { ok: true });
  } catch (e) {
    send("finishCheck", { ok: false, error: String(e) });
  }
}
async function checkWindowsShell(wait) {
  if (top !== self || document.URL !== "about:blank" ||
      document.doctype?.name !== "html" || document.compatMode !== "CSS1Compat")
    throw Error("Unexpected Windows shell document");
  if (!$('#head #tabs[role="tablist"]') || !$("#head input#address") || !$("#home") || !$("#panel"))
    throw Error("Incomplete Windows shell markup");
  const policy = $('meta[http-equiv="Content-Security-Policy"]')?.content;
  if (!policy?.includes("script-src 'none'")) throw Error("Missing Windows shell script policy");

  const probe = document.createElement("script");
  probe.textContent = "document.currentScript.dataset.ran = 'yes'";
  probe.addEventListener("error", e => e.stopPropagation());
  let blocked = false;
  const violation = e => {
    if (e.disposition === "enforce" && e.blockedURI === "inline" &&
        (e.effectiveDirective === "script-src-elem" || e.effectiveDirective === "script-src")) blocked = true;
  };
  document.addEventListener("securitypolicyviolation", violation);
  try {
    document.head.append(probe);
    if (probe.dataset.ran) throw Error("Windows shell allowed an inline script");
    await wait("Windows shell CSP blocks inline scripts", () => blocked);
  } finally {
    document.removeEventListener("securitypolicyviolation", violation);
    probe.remove();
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
    if (isWindows) await checkWindowsShell(wait);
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
    await checkSiteSearch(wait);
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
    await checkWindowSize(wait, true);
    $("#keyBtn").click();
    await wait("passwords menu", () => panel === "vault");
    $("#panel [data-action=importGuide]").click();
    await wait("CSV wizard", () => panel === "importGuide" && !!$("#panel [data-action=importCSV]"));
    hide();
    captured = false;
    $("#newtab").click();
    await wait("plus", () => state.tabs.length === 2);
    if (isWindows) await checkPreparation(wait, !online);
    const last = state.active;
    addr.value = url;
    addr.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter" }));
    await wait("page", () => current().title === "Luma First" && !current().busy);
    await checkWindowSize(wait, false);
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
    await checkHistoryMenu(wait, url);
    await checkHomeControl(wait, url);
    await checkReloadBypass(wait, url);
    await checkUnloadTab(wait, url);
    await checkUnloadBackground(wait, url);
    await checkLiveDraft(wait, url);
    await checkRetry(wait, url);
    $("#back").click();
    await wait("back", () => current().title === "Luma First" && !current().busy && state.forward);
    $("#forward").click();
    await wait("forward", () => current().title === "Luma Second" && !current().busy);
    $("#menu").click();
    await wait("menu", () => !!$("#panel [data-action=history]"));
    $("#panel [data-action=history]").click();
    await wait("history", () => $$("#rows .row").length >= 2);
    const rect = pop.getBoundingClientRect();
    const point = [rect.left + rect.width / 2, rect.bottom - 18].map(n => Math.round(n * devicePixelRatio));
    regionOK = false;
    send("testRegion", {point, covered:true});
    await wait("history panel covers the page", () => regionOK);
    hide();
    regionOK = false;
    send("testRegion", {point, covered:false});
    await wait("history dismissal returns input to the page", () => regionOK);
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
    action("recentTabs");
    await wait("clear recently closed tabs with history", () =>
      $("#recentStatus")?.textContent === "No recently closed tabs" && !$("#recentRows").childElementCount);
    hide();
    await checkSession("no stale tabs after clear", 1, false);
    go(url + "second");
    await wait("store again after subsequent visit", () => db.history[0]?.url === url + "second");
    await checkSession("new address recorded", 1, true);
    await startupMode("new");
    await checkSession("disabling removes existing snapshot", 1, false);
    action("settings");
    const startup = $("#startup");
    startup.value = "pages";
    startup.dispatchEvent(new Event("change"));
    const sites = $("#startupPages");
    if (sites.value || db.startup !== "new") throw Error("Unexpected startup draft");
    sites.value = "https://example.org/login";
    $("#saveStartupPages").click();
    await wait("reject sign-in path without changing startup", () => db.startup === "new" &&
      $("#startupPagesError").textContent.length && sites.value.endsWith("/login"));
    sites.value = "https://one.example\nhttps://two.example/help";
    $("#saveStartupPages").click();
    await wait("save startup sites without opening them", () => db.startup === "pages" &&
      db.startup_pages?.[0] === "https://one.example/" && db.startup_pages?.[1] === "https://two.example/help" &&
      $("#startupPagesStatus").textContent === "Startup pages saved." && state.tabs.length === 1);
    hide();
    // Replace the example addresses with the isolated test server before restarting.
    send("startup", {value:"pages", pages:[url, url + "second"]});
    await wait("use only fixture pages", () => db.startup_pages?.[0] === url && db.startup_pages[1] === url + "second");
    send("testRestart", { clean: true });
    await wait("first startup page loads and second stays asleep", () =>
      state.tabs.length === 2 && current().url === url && !current().busy && current().title === "Luma First" &&
      state.tabs[1].sleeping && !state.tabs.some(t => t.pinned) && !state.recovery);
    await checkSession("custom startup creates no tab snapshot", 1, false);
    send("select", { id: state.tabs[1].id });
    await wait("select second startup page", () => current().title === "Luma Second" && !current().busy);
    await checkSession("custom pages stay out of recovery", 2, false);
    await startupMode("new");
    await wait("clear saved startup sites", () => !db.startup_pages?.length);
    await checkBackgroundLink(wait, url);
    await checkNextView(wait, url);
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
