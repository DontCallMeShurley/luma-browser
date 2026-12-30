"""Compare full snapshots and compact sleeping-tab activations in the same offline Luma shell."""
from pathlib import Path

from tab_updates import run


SCENARIOS = {
    str(n): dict(tabs=n, pinned=2, initial_index=0, wake_indices=[n - 1, 1, n // 2, 2, n - 2, 3])
    for n in (8, 64, 1000, 5000)
}
METHOD = (
    "Rapidly select six different sleeping tabs, including one pinned tab. Earlier selections "
    "remain busy. Compare full state snapshots with tabActivated messages in fresh offline "
    "contexts. Time JSON decoding, synchronous shell dispatch, toolbar and focus readback and "
    "forced selected-row layout. Bytes count the six changing UTF-8 packets only."
)
EXCLUDES = (
    "Startup, initial snapshot, packet creation, native host, IPC, actual page creation and "
    "loading, paint, asynchronous callbacks and verification. Tabs are synthetic shell rows."
)

FIXTURE = """async ({work, candidate, diagnostic}) => {
  const check = (ok, reason) => { if (!ok) throw Error(work.tabs + ": " + reason); };
  const commands = () => sent.splice(0).filter(m => m.cmd !== "panel");
  const idle = () => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));
  const tabs = Array.from({length:work.tabs}, (_, i) => ({
    id:61003 - 7 * i, title:"Reading " + i, url:"https://library.invalid/page/" + i,
    busy:false, sleeping:i !== work.initial_index && i !== 5, pinned:i < work.pinned,
    mute:i === 2, icon:""
  }));
  const controls = (index, revision) => ({revision, active:tabs[index].id, home:false,
    back:true, forward:false, max:false, full:false, recovery:0, zoom:100, reopen:false});
  const full = (index, rev) => ({kind:"state", ...controls(index, rev), tabs});
  const wake = (index, rev) => ({kind:"tabActivated", ...controls(index, rev), index,
    tab:{...tabs[index], sleeping:false, busy:true}});
  const initial = JSON.stringify(full(work.initial_index, 1));
  const packets = work.wake_indices.map((index, i) => {
    check(tabs[index].sleeping && !tabs[index].busy, "Invalid wake sequence");
    const message = wake(index, i + 2);
    tabs[index] = message.tab;
    return JSON.stringify(candidate ? message : full(index, message.revision));
  });
  const encoder = new TextEncoder(), size = s => encoder.encode(s).length;
  const bytes = packets.reduce((sum, s) => sum + size(s), 0);
  check(JSON.stringify(commands()) === '[{"cmd":"ready"}]', "No ready handshake");
  deliver({kind:"locale", locale:"en", labels:{}});
  deliver({kind:"library", revision:1, historyRevision:1, data:{history:[], stars:[], pins:[],
    theme:"system", engine:"Google", show_bar:false, show_pins:true, startup:"new",
    save_passwords:false, accent:"", languages:[], locale:"en", site_zoom:{}}});
  deliver(JSON.parse(initial));
  await document.fonts.ready;
  await idle();
  const rows = state.tabs, positions = tabPositions, node = i => tabNodes.get(tabs[i].id);
  const reload = $("#reload"), back = $("#back"), forward = $("#forward");
  node(work.initial_index).focus({preventScroll:true});
  check(!document.hidden && !commands().length && addr.offsetWidth &&
    document.activeElement === node(work.initial_index) && reload.dataset.action === "reload",
    "Invalid start");
  const frames = new Array(packets.length);
  const start = performance.now();
  for (let i = 0; i < packets.length; i++) {
    deliver(JSON.parse(packets[i]));
    const row = tabNodes.get(state.active);
    frames[i] = {active:state.active, revision:state.revision, selected:row.getAttribute("aria-selected"),
      ordinal:+row.getAttribute("aria-posinset"), title:row.title, sleeping:row.classList.contains("sleeping"),
      focused:document.activeElement === row, address:addr.value, action:reload.dataset.action,
      back:!back.disabled, forward:!forward.disabled, box:row.getBoundingClientRect(),
      viewport:tablist.getBoundingClientRect()};
  }
  const batch_ms = performance.now() - start;
  frames.forEach((f, i) => {
    const index = work.wake_indices[i], tab = tabs[index];
    check(f.revision === i + 2 && f.active === tab.id && f.selected === "true" && f.ordinal === index + 1 &&
      f.focused && !f.sleeping && f.title === tab.title + (tab.pinned ? " · Pinned" : "") &&
      f.address === tab.url && f.action === "stop" && f.back && !f.forward && f.box.width > 0 &&
      f.box.height > 0 && f.box.left >= f.viewport.left - 1 && f.box.right <= f.viewport.right + 1,
      "Incorrect wake at " + i + " " + JSON.stringify(f));
  });
  await idle();
  check(batch_ms > 0 && !commands().length && JSON.stringify(state.tabs) === JSON.stringify(tabs) &&
    tabs.every((t, i) => tabIndex(t.id) === i) && $$("#tabs [aria-selected=true]").length === 1,
    "Unexpected final state");
  if (candidate) check(state.tabs === rows && tabPositions === positions, "Rebuilt tab index");
  const result = {batch_ms, bytes, initial_bytes:size(initial)};
  if (!diagnostic) return result;

  // Validate strict rejection and recovery outside the measured pairs.
  const emit = m => deliver(JSON.parse(JSON.stringify(m)));
  const reset = () => emit({...JSON.parse(initial), revision:state.revision + 1});
  reset();
  const next = i => wake(i, state.revision + 1);
  const reject = m => {
    const before = JSON.stringify(state), list = state.tabs, map = tabPositions, focus = document.activeElement;
    emit(m);
    check(JSON.stringify(commands()) === '[{"cmd":"syncTabs"}]' && JSON.stringify(state) === before &&
      state.tabs === list && tabPositions === map && focus === document.activeElement &&
      addr.value === current().url, "Failed rejection " + JSON.stringify(m));
  };
  const good = next(2);
  for (const patch of [{revision:state.revision}, {revision:state.revision - 1},
    {revision:state.revision + 2}, {revision:undefined}, {index:3}, {index:-1}, {index:tabs.length},
    {index:2.5}, {index:undefined}, {active:state.active}, {active:tabs[3].id}, {home:true},
    {back:1}, {forward:undefined}, {recovery:-1}, {zoom:0}, {tabs:[]}, {count:1}, {tab:null}])
    reject({...good, ...patch});
  for (const patch of [{id:tabs[3].id}, {title:"Changed"}, {url:""}, {url:tabs[3].url}, {icon:"x"},
    {mute:false}, {pinned:true}, {sleeping:true}, {busy:false}, {busy:1}, {icon:undefined}, {extra:0}])
    reject({...good, tab:{...good.tab, ...patch}});
  reject(next(5)); // Awake background page.
  const invalid = JSON.parse(initial);
  invalid.tabs[2].busy = true;
  invalid.tabs[3].url = "";
  emit({...invalid, revision:state.revision + 1});
  reject(next(2));
  reject({...next(3), tab:{...next(3).tab, url:""}});
  reset();

  const group = {id:nextGroupId++, name:"Reading", color:"blue", members:new Set()};
  tabGroups.set(group.id, group);
  for (const i of [2, 4]) assignTabGroup(tabs[i].id, group);
  refresh();
  toggleGroup(tabs[2].id);
  markTab(tabs[2].id, false);
  const visible = next(3);
  emit(visible);
  check(collapsedGroups.has(group.id) && !node(4) && strip.tabs[strip.selected] === current() &&
        current().busy && !current().sleeping, "Stale collapsed projection");
  reject(visible);
  emit(next(2));
  check(!collapsedGroups.has(group.id) && node(2).classList.contains("marked") &&
    !node(2).classList.contains("sleeping") && current().mute, "Lost marked group member");
  emit(next(1));
  toggleGroup(tabs[2].id);
  check(!node(4), "Group did not collapse");
  emit(next(4));
  check(!collapsedGroups.size && node(4).getAttribute("aria-selected") === "true" &&
    document.activeElement === node(4) && node(2).classList.contains("marked"), "Hidden member not revealed");

  const last = tabs.length - 1;
  check(tabs.length <= 128 || !node(last), "Expected unmounted drag destination");
  tablist.ondragstart({target:node(4), dataTransfer:{setData() {}}});
  emit(next(last));
  check(state.active === tabs[last].id && node(4).getAttribute("aria-selected") === "true", "Drag repainted");
  tablist.ondragend();
  check(document.activeElement === node(last) && node(last).getAttribute("aria-selected") === "true" &&
    !node(last).classList.contains("sleeping"), "Drag lost selection");
  action("tabs");
  const mode = $("#tabFilterMode"), resultRow = () => $('#rows [data-select="' + tabs[6].id + '"]');
  mode.value = "sleeping";
  mode.dispatchEvent(new Event("change"));
  check(resultRow(), "Missing sleeping search result");
  emit(next(6));
  check(!resultRow() && mode.isConnected && mode.value === "sleeping" && !commands().length,
    "Stale sleeping search results");
  return result;
}"""


if __name__ == "__main__":
    run(FIXTURE, SCENARIOS, METHOD, EXCLUDES, None, 6, Path(__file__), __doc__)
