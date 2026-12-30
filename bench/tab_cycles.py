"""Compare full states and single-tab inserts and closes in offline Luma shells."""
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
    str(n): dict(tabs=n, pinned=2, sleeping=0, initial_index=2, cycles=[
        [n, n, "url"], [3, 4, "home"], [n // 2, n // 2, "home"], [n, n - 1, "home"],
        [2, 2, "home"], [n // 2, 3, "home"], [n, n, "url"], [4, n, "home"],
    ]) for n in (64, 5000)
}
METHOD = (
    "One fresh offline context per batch. Each cycle gives the zero-based insertion index, "
    "close index after insertion and inserted page type. All eight inserts select the new row. "
    "Closes alternate between active and background tabs. Each of 16 steps includes JSON "
    "decoding, shell dispatch, fixed-size strip and toolbar readback, and synchronous layout. "
    "Bytes are UTF-8 batch totals for full states or tabInserted and tabRemoved packets."
)
EXCLUDES = (
    "Startup, initial snapshot, packet preparation, input, dismiss and focus commands, native "
    "work, IPC, actual page creation or loading, asynchronous callbacks, paint and validation. "
    "Tab counts model shell rows only."
)

FIXTURE = """async ({work, candidate, diagnostic}) => {
  const check = (ok, why) => { if (!ok) throw Error(why); };
  const idle = () => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));
  const commands = () => sent.splice(0).filter(m => m.cmd !== "panel");
  const emit = m => deliver(JSON.parse(JSON.stringify(m)));
  const rows = n => Array.from({length:n}, (_, i) => ({
    id:61003 - 7 * i, title:"Reading " + i, url:"https://library.invalid/page/" + i,
    busy:false, sleeping:false, pinned:i < work.pinned, mute:false, icon:""
  }));
  let tabs = rows(work.tabs), active = tabs[work.initial_index], rev = 1, seq = 62000, reopen = false;
  const controls = t => ({active:t.id, home:!t.url, back:!!t.url && !t.busy, forward:false,
    max:false, full:false, recovery:0, zoom:100, reopen});
  const full = () => ({kind:"state", revision:rev, tabs, ...controls(active)});
  function insert(index, type = "home") {
    const id = ++seq, url = type === "url" ? "https://new.invalid/" + id : "";
    const tab = {id, title:url || "New tab", url, busy:!!url, sleeping:false, pinned:false, mute:false, icon:""};
    return {kind:"tabInserted", revision:rev+1, count:tabs.length+1, index, tab, ...controls(tab)};
  }
  function close(index) {
    const row = tabs[index], next = row === active ? tabs[index+1] || tabs[index-1] : active;
    return {kind:"tabRemoved", revision:rev+1, count:tabs.length-1, index, id:row.id,
      ...controls(next), reopen:reopen || !!row.url};
  }
  function apply(m) {
    if (m.tab) tabs.splice(m.index, 0, m.tab);
    else tabs.splice(m.index, 1);
    rev = m.revision;
    reopen = m.reopen;
    active = tabs.find(t => t.id === m.active);
    check(active && !active.sleeping && m.count === tabs.length, "Invalid fixture");
  }

  // Prepare both encodings identically, before delivering the initial snapshot.
  const initial = JSON.stringify(full()), expected = [], packets = [];
  function enqueue(m) {
    apply(m);
    const compact = JSON.stringify(m), snapshot = JSON.stringify(full());
    packets.push(candidate ? compact : snapshot);
    expected.push({...m, selected:tabs.indexOf(active), row:active, at:tabs[m.index]?.id});
  }
  work.cycles.forEach(([at, remove, type], i) => {
    check((at === remove) === (i % 2 === 0) && at >= work.pinned, "Invalid cycle");
    enqueue(insert(at, type));
    enqueue(close(remove));
  });
  const encoder = new TextEncoder(), size = text => encoder.encode(text).length;
  const bytes = packets.reduce((sum, text) => sum + size(text), 0);
  check(JSON.stringify(commands()) === '[{"cmd":"ready"}]', "Missing ready handshake");
  deliver({kind:"locale", locale:"en", labels:{}});
  deliver({kind:"library", revision:1, historyRevision:1, data:{history:[], stars:[], pins:[],
    theme:"system", engine:"Google", show_bar:false, show_pins:true, startup:"new",
    save_passwords:false, accent:"", languages:[], locale:"en", site_zoom:{}}});
  deliver(JSON.parse(initial));
  await document.fonts.ready;
  await idle();
  const original = state.tabs, positions = tabPositions, area = tablist.getBoundingClientRect();
  const home = $("#home"), back = $("#back"), reload = $("#reload");
  check(!document.hidden && pop.hidden && area.width && addr.offsetWidth && !commands().length, "Unready shell");

  const frames = new Array(packets.length);
  const start = performance.now();
  for (let i = 0; i < packets.length; i++) {
    deliver(JSON.parse(packets[i]));
    const m = expected[i], node = tabNodes.get(state.active);
    frames[i] = {revision:state.revision, count:state.tabs.length, at:state.tabs[m.index]?.id,
      index:tabIndex(m.id ?? m.tab.id), active:state.active, selected:node.getAttribute("aria-selected"),
      ordinal:+node.getAttribute("aria-posinset")-1, total:+node.getAttribute("aria-setsize"),
      title:node.title, address:addr.value, home:!home.hidden, back:!back.disabled, action:reload.dataset.action,
      rendered:tablist.childElementCount, box:node.getBoundingClientRect()};
  }
  const batch_ms = performance.now() - start;
  frames.forEach((f, i) => {
    const m = expected[i], r = f.box;
    check(f.revision === m.revision && f.count === m.count && f.total === m.count &&
          f.at === m.at && f.index === (m.tab ? m.index : -1), "Wrong count, index or order at " + i);
    check(f.active === m.active && f.selected === "true" && f.ordinal === m.selected &&
          f.title === m.row.title && f.address === m.row.url && f.home === m.home && f.back === m.back &&
          f.action === (m.row.busy ? "stop" : "reload"), "Stale selection or toolbar at " + i);
    check(f.rendered > 1 && f.rendered <= Math.min(m.count,128) && r.width > 0 && r.height > 0 &&
          r.left >= area.left-0.6 && r.right <= area.right+0.6, "Clipped selection at " + i);
  });
  function verify() {
    check(state.kind === "state" && state.revision === rev && !["index","count","tab","id"].some(k => k in state) &&
          Object.entries(controls(active)).every(([k,v]) => state[k] === v) &&
          JSON.stringify(state.tabs) === JSON.stringify(tabs) &&
          tabs.every((t,i) => tabIndex(t.id) === i), "Wrong state or positions");
    const n = tabs.length, windowed = n > 128;
    check(strip.windowed === windowed && strip.pinned === tabs.filter(t => t.pinned).length &&
          (windowed ? tabPositions?.size === n && tabNodes.size < n : !tabPositions && tabNodes.size === n),
          "Wrong strip mode or pin boundary");
    let previous = -1;
    for (const el of tablist.children) {
      const i = +el.getAttribute("aria-posinset")-1, t = tabs[i];
      check(i > previous && +el.dataset.tab === t.id && +el.getAttribute("aria-setsize") === n &&
            el.getAttribute("aria-selected") === String(t === active) && el.title.includes(t.title) &&
            el.classList.contains("marked") === markedTabs.has(t.id), "Stale strip at " + i);
      previous = i;
    }
    check(!commands().length, "Unexpected host command");
  }
  await idle();
  verify();
  check(Number.isFinite(batch_ms) && batch_ms > 0, "Invalid batch time");
  if (candidate) check(state.tabs === original && tabPositions === positions, "Rebuilt tab index");
  const result = {batch_ms, bytes, initial_bytes:size(initial), peak_rendered:Math.max(...frames.map(f => f.rendered))};
  if (!diagnostic) return result;

  // Candidate warm-up only. A bad message must request one resync without any partial edit.
  function reject(m) {
    const prior = state.tabs, map = tabPositions;
    emit(m);
    check(JSON.stringify(commands()) === '[{"cmd":"syncTabs"}]' && state.tabs === prior && tabPositions === map,
          "Bad resync for " + JSON.stringify(m));
    verify();
  }
  function reset(n, selected = 2, sleeper = -1) {
    tabs = rows(n);
    active = tabs[selected];
    if (sleeper >= 0) tabs[sleeper].sleeping = true;
    rev += 2;
    emit(full());
    verify();
  }
  const sendEdit = m => { apply(m); emit(m); };
  reject({...insert(2), revision:rev});
  reject({...close(3), revision:rev+2});
  tabNodes.get(active.id).focus();
  for (const edit of [() => insert(tabs.length), () => close(tabs.length-1)]) {
    sendEdit(edit());
    verify();
    check(document.activeElement === tabNodes.get(active.id), "Keyboard focus lost on active change");
  }
  reset(1, 0);
  reject({kind:"tabRemoved", revision:rev+1, index:0, count:0, id:active.id, ...controls(active)});
  sendEdit(insert(1));
  verify();
  reset(5);
  const add = insert(2), drop = close(2);
  for (const m of [add, drop]) {
    for (const patch of [{revision:undefined}, {revision:rev}, {revision:rev+2}, {count:5}, {count:undefined},
                         {index:-1}, {index:2.5}, {index:6}, {active:active.id}, {home:!m.home},
                         {tabs:[]}, {zoom:0}, {forward:0}]) reject({...m,...patch});
  }
  for (const patch of [{pinned:true}, {sleeping:true}, {id:0}, {id:tabs[3].id}, {url:1}, {title:null},
                       {icon:undefined}, {busy:0}, {mute:1}]) {
    const tab = {...add.tab,...patch};
    reject({...add, tab, active:tab.id});
  }
  reject(insert(1));
  reject({...add, id:add.tab.id});
  reject({...drop, tab:active});
  reject({...drop, id:tabs[4].id});
  reject({...drop, ...controls(tabs[1])});
  reject({...close(4), ...controls(tabs[3])});
  sendEdit(insert(2));
  verify();
  sendEdit(close(0));
  verify();
  reset(5, 3, 4);
  reject(close(3));
  sendEdit(close(4));
  verify();
  sendEdit(close(3));
  verify();

  // Cross the virtualization boundary, preserve surviving marks and freeze a drag.
  reset(128);
  const kept = tabs[3].id, removed = tabs[4].id;
  markTab(kept, false);
  markTab(removed, false);
  sendEdit(insert(2));
  verify();
  sendEdit(close(5));
  verify();
  check(markedTabs.size === 1 && markedTabs.has(kept) && tabIndex(removed) === -1, "Stale mark");
  clearMarks();
  const dragged = tabNodes.get(kept);
  tablist.ondragstart({target:dragged, dataTransfer:{setData() {}}});
  sendEdit(insert(2));
  tablist.dispatchEvent(new Event("scroll"));
  check(dragged.getAttribute("aria-setsize") === "128", "Strip changed during drag");
  tablist.ondragend();
  verify();
  sendEdit(close(2));
  verify();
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
    for variant in pages:
        if len({s["bytes"] for s in warmup + samples if s["variant"] == variant}) != 1:
            raise RuntimeError("Inconsistent packet sizes")
        if pairs:
            summary[variant] = {}
            for metric in ("batch_ms", "bytes"):
                values = [s[metric] for s in samples if s["variant"] == variant]
                summary[variant][metric] = dict(median=median(values), min=min(values), max=max(values))
    if pairs:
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
                  cycles_per_batch=8, events_per_batch=16, pairs=args.pairs, warmup_pairs=1,
                  viewport=VIEWPORT, metric=METHOD, excludes=EXCLUDES, playwright=version("playwright"),
                  engines={}, fixture_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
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
