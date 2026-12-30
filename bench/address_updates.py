"""Measure the same Luma shell handling active address changes with full or compact tab messages."""
from pathlib import Path

from tab_updates import run


SCENARIOS = {str(n): dict(tabs=n, changes=12) for n in (8, 64, 1000, 5000)}
METHOD = (
    "Send twelve new addresses to the same active tab. In one current shell, compare full "
    "snapshots to single-row updates, with the same synthetic URLs, titles and no favicons. "
    "Each simulated submit includes dismissal, JSON decoding, synchronous bridge handling "
    "and toolbar layout. Bytes count only the changing state messages, in UTF-8. "
    "One untimed pair, then alternating order in fresh offline contexts."
)
EXCLUDES = (
    "Typing, startup, initial state, packet creation, native host, transport, page loads, "
    "paint, verification and asynchronous work. This measures shell processing only."
)

FIXTURE = """async ({work, candidate, diagnostic}) => {
  const check = (ok, reason) => { if (!ok) throw Error(reason); };
  const idle = () => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));
  const commands = () => sent.splice(0).filter(m => m.cmd !== "panel");
  const tabs = Array.from({length:work.tabs}, (_, i) => ({
    id:i + 1, title:"Page " + i, url:"https://library.invalid/page/" + i,
    busy:false, sleeping:false, pinned:i < 2, mute:false, icon:""
  }));
  const index = Math.floor(tabs.length / 2), active = tabs[index].id;
  const home = {url:"", title:"New tab", busy:false};
  tabs[index] = {...tabs[index], ...home};
  const packet = (revision, compact, onHome = false) => JSON.stringify({
    ...(compact ? {kind:"tabUpdated", index, tab:tabs[index]} : {kind:"state", tabs}),
    revision, active, home:onHome, back:!onHome, forward:onHome && revision > 1,
    max:false, full:false, recovery:0, zoom:100, reopen:false
  });
  const initial = packet(1, false, true);
  const packets = Array.from({length:work.changes}, (_, i) => {
    const url = "https://library.invalid/address/" + i;
    tabs[index] = {...tabs[index], url, title:url, busy:true};
    return {url, json:packet(i + 2, candidate)};
  });
  const encoder = new TextEncoder(), size = text => encoder.encode(text).length;
  const bytes = packets.reduce((sum, p) => sum + size(p.json), 0);
  check(JSON.stringify(commands()) === '[{"cmd":"ready"}]', "No ready handshake");
  deliver({kind:"locale", locale:"en", labels:{}});
  deliver({kind:"library", revision:1, historyRevision:1, data:{history:[], stars:[], pins:[],
    theme:"system", engine:"Google", show_bar:false, show_pins:true, startup:"new",
    save_passwords:false, accent:"", languages:[], locale:"en", site_zoom:{}}});
  deliver(JSON.parse(initial));
  await document.fonts.ready;
  await idle();
  const row = () => tabNodes.get(active), reload = $("#reload");
  const original = state.tabs, positions = tabPositions;
  check(!document.hidden && state.home && !$("#home").hidden && !commands().length &&
        row()?.offsetWidth && addr.offsetWidth && !addr.value, "Invalid start");
  const frames = new Array(packets.length);
  const start = performance.now();
  for (let i = 0; i < packets.length; ++i) {
    deliver({kind:"dismiss"});
    deliver(JSON.parse(packets[i].json));
    frames[i] = {revision:state.revision, title:row()?.title, selected:row()?.getAttribute("aria-selected"),
      home:state.home, hidden:$("#home").hidden, address:addr.value, action:reload.dataset.action,
      width:addr.getBoundingClientRect().width};
  }
  const batch_ms = performance.now() - start;
  frames.forEach((frame, i) => {
    const {url} = packets[i];
    check(frame.revision === i + 2 && frame.selected === "true" && frame.title?.includes(url) &&
      !frame.home && frame.hidden && frame.address === url && frame.action === "stop" && frame.width > 0,
      "Incorrect address state at step " + i);
  });
  await idle();
  check(batch_ms > 0 && !commands().length && state.active === active &&
    JSON.stringify(state.tabs) === JSON.stringify(tabs), "Unexpected final state");
  if (candidate) check(state.tabs === original && tabPositions === positions, "Tab index rebuilt");
  if (diagnostic) {
    const last = tabs[index];
    const apply = (tab, onHome) => {
      tabs[index] = tab;
      deliver({kind:"dismiss"});
      deliver(JSON.parse(packet(state.revision + 1, true, onHome)));
      if (onHome) deliver({kind:"action", cmd:"address"});
      check(state.home === onHome && $("#home").hidden !== onHome && addr.value === tab.url &&
            $("#back").disabled === onHome && $("#forward").disabled !== onHome &&
            row()?.getAttribute("aria-selected") === "true" && state.tabs === original &&
            current().busy === tab.busy && !commands().length, "Home or forward failed");
    };
    apply({...last, ...home}, true);
    apply(last, false);
    const stale = packet(state.revision, true);
    deliver(JSON.parse(stale));
    check(JSON.stringify(commands()) === '[{"cmd":"syncTabs"}]', "Missing resync");
  }
  return {batch_ms, bytes, initial_bytes:size(initial)};
}"""


if __name__ == "__main__":
    run(FIXTURE, SCENARIOS, METHOD, EXCLUDES, None, 12, Path(__file__), __doc__)
