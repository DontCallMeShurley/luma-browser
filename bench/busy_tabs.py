"""Compare full snapshots and compact selections of tabs already loading in one offline shell."""
from pathlib import Path

from tab_updates import run


SCENARIOS = {
    str(n): dict(tabs=n, pinned=2, initial_index=2, busy_indices=[1, 2, n // 2, n - 1],
                 loaded_indices=[0, 3], selection_indices=[n - 1, 2, 1, 2, n // 2, 2])
    for n in (8, 64, 5000)
}
METHOD = (
    "Leave a loading tab for the last, pinned and middle loading tabs, returning before "
    "completion each time. All other rows except two loaded tabs are asleep. Compare full "
    "states with revision-preserving selections in fresh offline contexts. Each batch times "
    "six switches including dismiss, JSON decoding, synchronous shell dispatch, toolbar and "
    "focus readback and forced selected-row layout. Bytes sum the same twelve UTF-8 packets."
)
EXCLUDES = (
    "Startup, initial snapshot, packet preparation, native serialization and IPC, page loading, "
    "asynchronous work, paint, completion, retry and validation. Tabs are synthetic shell rows."
)

FIXTURE = """async ({work, candidate, diagnostic}) => {
  const check = (ok, reason) => { if (!ok) throw Error(work.tabs + ": " + reason); };
  const commands = () => sent.splice(0).filter(m => m.cmd !== "panel");
  const idle = () => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));
  const tabs = Array.from({length:work.tabs}, (_, i) => {
    const busy = work.busy_indices.includes(i);
    return {id:61003 - 7 * i, title:"Reading " + i, url:"https://library.invalid/page/" + i,
      busy, sleeping:!busy && !work.loaded_indices.includes(i), pinned:i < work.pinned,
      mute:i === 1, icon:""};
  });
  const origin = work.initial_index;
  const controls = i => ({active:tabs[i].id, home:false, back:true, forward:i === origin,
    max:false, full:false, recovery:0, zoom:i === origin ? 125 : 100, reopen:false});
  const full = (i, revision) => ({kind:"state", revision, tabs, ...controls(i)});
  const initial = JSON.stringify(full(origin, 1)), dismiss = JSON.stringify({kind:"dismiss"});
  const packets = work.selection_indices.map((i, j) => JSON.stringify(candidate ?
    {kind:"selection", revision:1, ...controls(i)} : full(i, j + 2)));
  const encoder = new TextEncoder(), size = s => encoder.encode(s).length;
  const bytes = packets.reduce((total, s) => total + size(s) + size(dismiss), 0);
  check(JSON.stringify(commands()) === '[{"cmd":"ready"}]', "Missing ready handshake");
  deliver({kind:"locale", locale:"en", labels:{}});
  deliver({kind:"library", revision:1, historyRevision:1, data:{history:[], stars:[], pins:[],
    theme:"system", engine:"Google", show_bar:false, show_pins:true, startup:"new",
    save_passwords:false, accent:"", languages:[], locale:"en", site_zoom:{}}});
  deliver(JSON.parse(initial));
  await document.fonts.ready;
  await idle();
  const rows = state.tabs, positions = tabPositions, node = () => tabNodes.get(state.active);
  const reload = $("#reload"), back = $("#back"), forward = $("#forward");
  node().focus({preventScroll:true});
  check(!document.hidden && !commands().length && addr.offsetWidth && current().busy &&
    document.activeElement === node() && reload.dataset.action === "stop", "Invalid start");

  const frames = new Array(packets.length);
  const start = performance.now();
  for (let j = 0; j < packets.length; j++) {
    deliver(JSON.parse(dismiss));
    deliver(JSON.parse(packets[j]));
    const row = node();
    frames[j] = {active:state.active, revision:state.revision, selected:row.getAttribute("aria-selected"),
      ordinal:+row.getAttribute("aria-posinset"), title:row.title, spinner:!!row.querySelector(".spin"),
      focused:document.activeElement === row, address:addr.value, action:reload.dataset.action,
      back:!back.disabled, forward:!forward.disabled, zoom:state.zoom, box:row.getBoundingClientRect(),
      area:tablist.getBoundingClientRect()};
  }
  const batch_ms = performance.now() - start;
  frames.forEach((f, j) => {
    const i = work.selection_indices[j], tab = tabs[i], expected = controls(i);
    check(f.active === tab.id && f.revision === (candidate ? 1 : j + 2) && f.ordinal === i + 1 &&
      f.selected === "true" && f.focused && f.spinner && f.action === "stop" &&
      f.title === tab.title + (tab.pinned ? " · Pinned" : "") && f.address === tab.url &&
      f.zoom === expected.zoom && f.back && f.forward === expected.forward && f.box.width > 0 &&
      f.box.height > 0 && f.box.left >= f.area.left - 1 && f.box.right <= f.area.right + 1,
      "Incorrect selection at " + j);
  });
  await idle();
  check(batch_ms > 0 && !commands().length && JSON.stringify(state.tabs) === JSON.stringify(tabs) &&
    tabs.every((t, i) => tabIndex(t.id) === i) && $$("#tabs [aria-selected=true]").length === 1 &&
    state.active === tabs[origin].id && document.activeElement === node(), "Lost tab state");
  if (candidate) check(rows === state.tabs && positions === tabPositions, "Rebuilt tab index");

  // A background completion must not clear Stop. The active completion must clear it.
  const finish = (index, retry) => {
    const tab = tabs[index] = {...tabs[index], busy:false, title:retry ? "Failed" : "Ready"};
    deliver(JSON.parse(JSON.stringify({kind:"tabUpdated", revision:state.revision + 1, index, tab,
      ...controls(origin), retry})));
  };
  finish(1);
  check(!state.tabs[1].busy && current().busy && reload.dataset.action === "stop", "Lost active load");
  finish(origin, diagnostic ? 73 : undefined);
  check(!current().busy && !node().querySelector(".spin") && node().title === tabs[origin].title &&
    addr.value === current().url && reload.dataset.action === (diagnostic ? "retry" : "reload") &&
    !commands().length, "Stale toolbar after completion");
  if (diagnostic) {
    reload.click();
    check(JSON.stringify(commands()) === JSON.stringify([{cmd:"retry", id:state.active, token:73}]),
      "Retry targeted the wrong tab");
  }
  return {batch_ms, bytes, initial_bytes:size(initial)};
}"""


if __name__ == "__main__":
    run(FIXTURE, SCENARIOS, METHOD, EXCLUDES, None, 6, Path(__file__), __doc__)
