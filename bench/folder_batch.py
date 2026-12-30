"""Compare full snapshots and suffix messages for opening bookmark folders in the background."""
from pathlib import Path

from tab_updates import run


SCENARIOS = {str(n): dict(tabs=n, changes=12, folder_size=8) for n in (8, 64, 1000, 5000)}
METHOD = (
    "Append twelve folders of eight sleeping pages each in the same offline Luma shell. "
    "Each batch measures JSON decoding, synchronous handling and forced tab strip layout. "
    "Bytes count the twelve updates in UTF-8. Alternate order in fresh offline contexts "
    "after one excluded warm-up pair."
)
EXCLUDES = (
    "Startup, initial state, user input, packet creation, native work, transport, page loads, "
    "paint, verification and asynchronous work. Initial tab counts are synthetic."
)

FIXTURE = """async ({work, candidate}) => {
  const check = (ok, reason) => { if (!ok) throw Error(reason); };
  const idle = () => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));
  const commands = () => sent.splice(0).filter(m => m.cmd !== "panel");
  const row = (id, sleeping) => ({
    id, title:"Page " + id, url:"https://library.invalid/page/" + id,
    busy:false, sleeping, pinned:id <= 2, mute:false, icon:""
  });
  const tabs = Array.from({length:work.tabs}, (_, i) => row(i + 1, false));
  const target = tabs[Math.floor(tabs.length / 2)];
  const controls = {active:target.id, home:false, back:true, forward:false, max:false, full:false,
    recovery:0, zoom:100, reopen:false};
  const initial = JSON.stringify({kind:"state", revision:1, tabs, ...controls});
  const packets = Array.from({length:work.changes}, (_, i) => {
    const index = tabs.length, revision = i + 2;
    const added = Array.from({length:work.folder_size}, (_, n) => row(index + n + 1, true));
    tabs.push(...added);
    return JSON.stringify({...(candidate ? {kind:"tabsAppended", index, count:tabs.length, added} :
      {kind:"state", tabs}), revision, ...controls});
  });
  const encoder = new TextEncoder(), size = text => encoder.encode(text).length;
  const bytes = packets.reduce((sum, text) => sum + size(text), 0);
  check(JSON.stringify(commands()) === '[{"cmd":"ready"}]', "No ready handshake");
  deliver({kind:"locale", locale:"en", labels:{}});
  deliver({kind:"library", revision:1, historyRevision:1, data:{history:[], stars:[], pins:[],
    theme:"system", engine:"Google", show_bar:false, show_pins:true, locale:"en", site_zoom:{}}});
  deliver(JSON.parse(initial));
  await document.fonts.ready;
  await idle();
  const selected = () => tabNodes.get(target.id), original = state.tabs, positions = tabPositions;
  check(!document.hidden && selected()?.offsetWidth && !commands().length, "Invalid start");
  const frames = new Array(packets.length);
  const start = performance.now();
  for (let i = 0; i < packets.length; ++i) {
    deliver(JSON.parse(packets[i]));
    const node = selected();
    frames[i] = {revision:state.revision, count:state.tabs.length, active:state.active,
      address:addr.value, title:node?.title, selected:node?.getAttribute("aria-selected"),
      width:node?.getBoundingClientRect().width};
  }
  const batch_ms = performance.now() - start;
  frames.forEach((frame, i) => {
    check(frame.revision === i + 2 && frame.count === work.tabs + (i + 1) * work.folder_size &&
      frame.active === target.id && frame.address === target.url && frame.title.includes(target.title) &&
      frame.selected === "true" && frame.width > 0, "Unexpected change at step " + i);
  });
  await idle();
  check(batch_ms > 0 && !commands().length && Object.keys(controls).every(k => controls[k] === state[k]) &&
        JSON.stringify(state.tabs) === JSON.stringify(tabs) && tabs.every((t, i) => tabIndex(t.id) === i),
        "Wrong tab order or controls");
  if (candidate) {
    const crossed = work.tabs <= 128 && tabs.length > 128;
    check(original === state.tabs && (crossed ? !positions && tabPositions?.size === tabs.length :
      positions === tabPositions), "Rebuilt tab index");
  }
  tablist.scrollLeft = tablist.scrollWidth;
  await idle();
  const last = tabNodes.get(tabs.at(-1).id);
  check(last?.offsetWidth && last.title.includes(tabs.at(-1).title) && last.getAttribute("aria-selected") === "false",
        "Missing final background tab");
  return {batch_ms, bytes, initial_bytes:size(initial)};
}"""


if __name__ == "__main__":
    run(FIXTURE, SCENARIOS, METHOD, EXCLUDES, None, 12, Path(__file__), __doc__)
