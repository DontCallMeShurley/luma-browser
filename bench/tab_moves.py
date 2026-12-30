"""Compare full states and single-tab reorders in offline Luma 0.27 and workspace shells."""
import argparse
import hashlib
from importlib.metadata import version
import json
import os
from pathlib import Path
from statistics import median
import subprocess

import psutil
from playwright.sync_api import sync_playwright

from bookmark_folder import VIEWPORT, document, offline
from bookmarks import ROOT, shell


BASELINE = "6ffb70b267883388d170cbe5874aa018a5f1d6ee"
SCENARIOS = {
    str(n): dict(tabs=n, pinned=2, sleeping=0, initial_index=2, moves=[
        [2, 3], [3, 4], [4, 3], [0, 1], [6, 2], [5, 9], [4, 8], [8, 5],
        [n - 1, n - 2], [n // 2, n // 2 + 4], [5, n - 1], [n - 1, n - 2],
        [n - 5, n - 1], [n // 2 - 2, 4], [n - 2, 3], [n - 2, 4],
    ]) for n in (64, 5000)
}
METHOD = (
    "One fresh offline context per batch. Sixteen single-row moves use zero-based source "
    "and final indices. Eight move the active tab and eight move background tabs, including "
    "one pinned move. The active ID stays fixed. Each step includes JSON decoding, synchronous "
    "shell dispatch, fixed-size order and toolbar readback, and forced layout. Bytes are "
    "UTF-8 batch totals for full states (baseline) or tabMoved packets (candidate)."
)
EXCLUDES = (
    "Startup, initial state, pointer or keyboard handling, packet preparation, native work, "
    "IPC, asynchronous callbacks, paint and validation. Tab counts model shell rows only."
)

FIXTURE = """async ({work, candidate, diagnostic}) => {
  const check = (ok, reason) => { if (!ok) throw Error(reason); };
  const idle = () => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));
  const commands = () => sent.splice(0).filter(m => m.cmd !== "panel");
  const emit = m => deliver(JSON.parse(JSON.stringify(m)));
  const tabs = Array.from({length:work.tabs}, (_, i) => ({
    id:61003 - 7 * i, title:"Reading " + i, url:"https://library.invalid/page/" + i,
    busy:false, sleeping:false, pinned:i < work.pinned, mute:false, icon:""
  }));
  const active = tabs[work.initial_index], last = tabs.length - 1;
  const controls = (row = active) => ({active:row.id, home:false, back:true, forward:false,
    max:false, full:false, recovery:0, zoom:100, reopen:false});
  const full = revision => ({kind:"state", revision, tabs, ...controls()});
  const packet = (revision, from, to) => ({kind:"tabMoved", revision, from, to,
    id:tabs[from].id, target:tabs[to].id, ...controls()});
  const move = (from, to) => tabs.splice(to, 0, tabs.splice(from, 1)[0]);
  const initial = JSON.stringify(full(1)), expected = [];
  const packets = work.moves.map(([from, to], j) => {
    const m = packet(j + 2, from, to);
    check(from !== to && tabs[from].pinned === tabs[to].pinned, "Invalid test move");
    move(from, to);
    expected.push({...m, source:tabs[from].id, selected:tabs.indexOf(active)});
    return JSON.stringify(candidate ? m : full(m.revision));
  });
  check(expected.filter(m => m.id === active.id).length === 8, "Wrong active move count");
  const encoder = new TextEncoder(), size = text => encoder.encode(text).length;
  const bytes = packets.reduce((sum, text) => sum + size(text), 0);
  check(JSON.stringify(commands()) === '[{"cmd":"ready"}]', "Missing ready handshake");
  deliver({kind:"locale", locale:"en", labels:{}});
  deliver({kind:"library", revision:1, historyRevision:1, data:{history:[], stars:[], pins:[],
    theme:"system", engine:"Google", show_bar:false, show_pins:true, startup:"new",
    save_passwords:false, accent:"", languages:[], locale:"en", site_zoom:{}}});
  if (diagnostic) {
    deliver(JSON.parse(packets[0]));
    check(JSON.stringify(commands()) === '[{"cmd":"syncTabs"}]' && !hasState, "Accepted an unbased move");
  }
  deliver(JSON.parse(initial));
  await document.fonts.ready;
  await idle();
  const originalRows = state.tabs, positions = tabPositions, area = tablist.getBoundingClientRect();
  const back = $("#back"), forward = $("#forward"), reload = $("#reload");
  check(!document.hidden && pop.hidden && addr.offsetWidth && area.width && tablist.scrollWidth > area.width &&
        !commands().length && (work.tabs <= 128 || positions?.size === work.tabs), "Unready shell");

  // Read a fixed number of fields per message. Never retain a decoded snapshot.
  const frames = new Array(packets.length);
  const start = performance.now();
  for (let j = 0; j < packets.length; j++) {
    deliver(JSON.parse(packets[j]));
    const {from, to, id, target} = expected[j], el = tabNodes.get(active.id);
    frames[j] = {revision:state.revision, active:state.active, ordinal:+el.getAttribute("aria-posinset") - 1,
      selected:el.getAttribute("aria-selected"), title:el.title, address:addr.value,
      back:!back.disabled, forward:!forward.disabled, action:reload.dataset.action,
      source:state.tabs[from].id, destination:state.tabs[to].id, moved:tabIndex(id), prior:tabIndex(target),
      rendered:tablist.childElementCount, box:el.getBoundingClientRect()};
  }
  const batch_ms = performance.now() - start;
  frames.forEach((f, j) => {
    const m = expected[j], r = f.box;
    check(f.revision === m.revision && f.source === m.source && f.destination === m.id && f.moved === m.to &&
          f.prior === m.to + (m.from < m.to ? -1 : 1), "Wrong move at " + j);
    check(f.active === active.id && f.ordinal === m.selected && f.selected === "true" &&
          f.title === active.title && f.address === active.url && f.back && !f.forward && f.action === "reload" &&
          f.rendered > 1 && f.rendered <= Math.min(work.tabs, 128) && r.width > 0 && r.height > 0 &&
          r.left >= area.left - 0.6 && r.right <= area.right + 0.6, "Stale or clipped selection at " + j);
  });
  function verify() {
    check(state.kind === "state" && !["from","to","id","target"].some(k => k in state) &&
          Object.entries(controls()).every(([k,v]) => state[k] === v) &&
          JSON.stringify(state.tabs) === JSON.stringify(tabs) &&
          tabs.every((t, i) => tabIndex(t.id) === i), "Wrong order or positions");
    let previous = -1;
    for (const el of tablist.children) {
      const i = +el.getAttribute("aria-posinset") - 1, t = tabs[i];
      check(i > previous && +el.dataset.tab === t.id && el.title.includes(t.title) &&
            el.getAttribute("aria-selected") === String(t === active) &&
            el.classList.contains("marked") === markedTabs.has(t.id), "Wrong strip row " + i);
      previous = i;
    }
    check(!commands().length, "Unexpected host command");
  }
  await idle();
  verify();
  check(Number.isFinite(batch_ms) && batch_ms > 0, "Invalid batch time");
  if (candidate) check(state.tabs === originalRows && tabPositions === positions, "Rebuilt tab index");
  const result = {batch_ms, bytes, initial_bytes:size(initial), peak_rendered:Math.max(...frames.map(f => f.rendered))};
  if (!diagnostic) return result;

  // Candidate warm-up only. Reject stale or mismatched packets without changing the current order.
  const rev = state.revision, good = packet(rev + 1, 3, 6);
  const bad = [{revision:rev}, {revision:rev-1}, {revision:rev+2}, {revision:undefined},
    {from:-1}, {to:tabs.length}, {from:3.5}, {to:undefined}, {from:2}, {to:7},
    {id:0}, {target:undefined}, {id:good.target}, {target:good.id}, {tabs:[]}, {tab:tabs[3]}, {index:3},
    {home:true}, {active:tabs[3].id}, {back:1}, {zoom:0}, {recovery:-1},
    packet(rev + 1, 3, 3), packet(rev + 1, 1, 2), packet(rev + 1, 2, 1)];
  for (const patch of bad) {
    emit({...good, ...patch});
    check(JSON.stringify(commands()) === '[{"cmd":"syncTabs"}]' && state.revision === rev &&
          state.tabs === originalRows && tabPositions === positions && addr.value === active.url,
          "Bad resync for " + JSON.stringify(patch));
    verify();
  }
  // A fresh full state replaces the stale index and can be followed by all three compact messages.
  const removed = tabs[3].id;
  tabs[3] = {...tabs[3], id:92001, title:"Reading replacement"};
  emit(full(rev + 2));
  check(state.revision === rev + 2 && tabIndex(removed) === -1, "Stale index after full sync");
  verify();
  const apply = (from, to) => {
    const m = packet(state.revision + 1, from, to);
    move(from, to);
    emit(m);
    check(state.revision === m.revision && state.tabs[to].id === m.id, "Dropped reorder");
  };
  apply(last, 3);
  tabs[3] = {...tabs[3], title:"Reading moved"};
  emit({kind:"tabUpdated", revision:state.revision+1, index:3, tab:tabs[3], ...controls()});
  for (const row of [tabs[3], active]) {
    emit({kind:"selection", revision:state.revision, ...controls(row)});
    check(state.active === row.id && tabNodes.get(row.id).title === row.title && addr.value === row.url,
          "Selection after move");
  }
  verify();

  const dragged = tabNodes.get(tabs[4].id);
  tablist.ondragstart({target:dragged, dataTransfer:{setData() {}}});
  apply(4, 8);
  tablist.dispatchEvent(new Event("scroll"));
  check(dragged.getAttribute("aria-posinset") === "5", "Drag strip changed during move");
  tablist.ondragend();
  verify();

  const marked = [tabs[3].id, tabs[6].id];
  for (const id of marked) markTab(id, false);
  action("closeMarked", marked[0]);
  check($("#confirmMarked"), "Missing marked confirmation");
  apply(3, 7);
  check(pop.hidden && markedTabs.size === 2 && marked.every(id => markedTabs.has(id)), "Stale marked order");
  verify();
  clearMarks();

  // Search order must follow the new indices even while the field is being edited.
  for (const [scope, from, to] of [[true, 5, 2], [false, 3, 7]]) {
    if (!scope) action("tabs");
    const input = scope ? addr : $("#filter"), text = scope ? "@tabs Reading" : "Reading";
    input.focus();
    input.value = text;
    input.dispatchEvent(new Event("input", {bubbles:true}));
    input.setSelectionRange(1, 3);
    apply(from, to);
    const rows = $$(scope ? "#scopeResults [data-select]" : "#rows [data-select]");
    check(document.activeElement === input && input.value === text && input.selectionStart === 1 &&
          input.selectionEnd === 3 && rows.length >= 6 && rows.every((el, i) => +el.dataset.select === tabs[i].id),
          "Lost search text or stale result order");
    emit({kind:"dismiss"});
    verify();
  }
  return result;
}"""


def compare(browser, host, pages, work, pairs):
    warmup, samples, summary = [], [], {}
    for pair in range(pairs + 1):
        for variant in (pages if pair % 2 else reversed(pages)):
            candidate = variant == "candidate"
            with offline(browser, pages[variant], host) as page:
                values = page.evaluate(FIXTURE, dict(work=work, candidate=candidate, diagnostic=candidate and not pair))
            (samples if pair else warmup).append(dict(pair=pair, variant=variant, **values))
    if len({s["initial_bytes"] for s in warmup + samples}) != 1:
        raise RuntimeError("Initial state differs between samples")
    if pairs:
        for variant in pages:
            summary[variant] = {}
            for metric in ("batch_ms", "bytes"):
                times = [s[metric] for s in samples if s["variant"] == variant]
                if metric == "bytes" and len(set(times)) != 1:
                    raise RuntimeError("Inconsistent packet sizes")
                summary[variant][metric] = dict(median=median(times), min=min(times), max=max(times))
        print(host, work["tabs"], summary, flush=True)
    return dict(warmup=warmup, samples=samples, summary=summary)


def main():
    cli = argparse.ArgumentParser(description=__doc__, epilog=METHOD)
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--pairs", type=int, default=6, help="Even number of measured pairs per scenario")
    mode.add_argument("--check", action="store_true", help="Only validate the warm-up pair")
    cli.add_argument("--output", type=Path)
    args = cli.parse_args()
    if args.pairs < 2 or args.pairs % 2 or (args.check and args.output):
        cli.error("Use --check alone or an even --pairs count of at least 2")
    if os.name == "nt":
        psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    os.environ["GIT_NO_LAZY_FETCH"] = "1"
    source = {"baseline": shell(BASELINE), "candidate": shell(None)}
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True,
                                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).strip()
    report = dict(revision=revision, baseline=BASELINE, candidate="workspace", scenarios=SCENARIOS,
                  moves_per_batch=16, pairs=args.pairs, warmup_pairs=1, viewport=VIEWPORT, metric=METHOD,
                  excludes=EXCLUDES, playwright=version("playwright"), engines={},
                  fixture_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    flags = ["--disable-background-networking", "--disable-component-update", "--disable-sync",
             "--no-proxy-server", "--host-resolver-rules=MAP * ~NOTFOUND"]
    with sync_playwright() as p:
        for engine, host in ((p.chromium, "windows"), (p.webkit, "linux")):
            pages = {key: document(html, host) for key, html in source.items()}
            browser = engine.launch(headless=True, args=flags if engine == p.chromium else [])
            try:
                cases = {k: compare(browser, host, pages, work, 0 if args.check else args.pairs)
                         for k, work in SCENARIOS.items()}
                report["engines"][engine.name] = dict(
                    host=host, version=browser.version, scenarios=cases,
                    html_sha256={k: hashlib.sha256(v.encode()).hexdigest() for k, v in pages.items()})
                print(engine.name, browser.version, host, "passed", flush=True)
            finally:
                browser.close()
    if args.output:
        args.output.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
