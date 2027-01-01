"""Compare full states and single-tab updates in offline Luma 0.24 and workspace shells."""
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


BASELINE = "db5851c7aeeca8c528fd617ea243f2bc05c54ae0"
SCENARIOS = {
    str(n): dict(tabs=n, pinned=2, sleeping=0, initial_index=2,
                 update_indices=[3, 2, n - 1] * 3 + [1, n // 2, 2] * 3)
    for n in (64, 5000)
}
METHOD = (
    "One fresh offline context per batch. Two groups of three synthetic page loads each "
    "interleave loading, address/title and completion events. Six updates are active and "
    "twelve are in the background. Each step includes JSON decoding, synchronous shell "
    "dispatch, fixed-size state and toolbar readback, and forced layout. Bytes are UTF-8 "
    "batch totals for full state packets (baseline) or tabUpdated packets (candidate)."
)
EXCLUDES = (
    "Startup, initial full state, packet preparation, native serialization, IPC, navigation, "
    "paint, asynchronous callbacks and validation. Tab counts model shell rows only."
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
  const active = work.initial_index, last = tabs.length - 1, middle = tabs.length / 2;
  const controls = (i = active) => ({active:tabs[i].id, home:false, back:true, forward:false,
    max:false, full:false, recovery:0, zoom:100, reopen:false});
  const full = revision => ({kind:"state", revision, tabs, ...controls()});
  const update = (revision, index, tab) => ({kind:"tabUpdated", revision, index, tab, ...controls()});
  const initial = JSON.stringify(full(1)), expected = [];
  const packets = work.update_indices.map((index, j) => {
    const phase = Math.floor(j / 3) % 3, ticket = index + "-" + Math.floor(j / 9);
    const changes = [
      {busy:true},
      {title:"Chapter " + ticket, url:"https://library.invalid/chapter/" + ticket},
      {busy:false, title:'Chapter ' + ticket + ' <guide> & "notes"'}
    ];
    const tab = tabs[index] = {...tabs[index], ...changes[phase]};
    expected.push({index, tab, selected:tabs[active]});
    return JSON.stringify(candidate || work.compact ? update(j + 2, index, tab) : full(j + 2));
  });
  const encoder = new TextEncoder(), size = text => encoder.encode(text).length;
  const bytes = packets.reduce((sum, text) => sum + size(text), 0);
  check(JSON.stringify(commands()) === '[{"cmd":"ready"}]', "Missing ready handshake");
  deliver({kind:"locale", locale:"en", labels:{}});
  deliver({kind:"library", revision:1, historyRevision:1, data:{history:[], stars:[], pins:[],
    theme:"system", engine:"Google", show_bar:false, show_pins:true, startup:"new",
    save_passwords:false, accent:"", languages:[], locale:"en", site_zoom:{}}});
  if (diagnostic) {
    emit(update(1, active, tabs[active]));
    check(JSON.stringify(commands()) === '[{"cmd":"syncTabs"}]' && !hasState, "Missing base state");
  }
  deliver(JSON.parse(initial));
  await document.fonts.ready;
  await idle();
  const node = i => tabNodes.get(tabs[i].id), reload = $("#reload");
  const originalRows = state.tabs, positions = tabPositions, area = tablist.getBoundingClientRect();
  check(!document.hidden && pop.hidden && addr.offsetWidth && area.width && tablist.scrollWidth > area.width &&
        !commands().length && (work.tabs <= 128 || positions?.size === work.tabs), "Unready shell");

  // Retain only scalar values and one rectangle per step, never previous parsed arrays.
  const frames = new Array(packets.length);
  const start = performance.now();
  for (let j = 0; j < packets.length; j++) {
    deliver(JSON.parse(packets[j]));
    const index = work.update_indices[j], row = state.tabs[index], el = node(index), current = node(active);
    frames[j] = {revision:state.revision, title:row.title, busy:row.busy, url:row.url,
      label:el?.title, spin:!!el?.querySelector(".spin"), selected:current.getAttribute("aria-selected"),
      activeTitle:current.title, address:addr.value, action:reload.dataset.action,
      box:current.getBoundingClientRect(), rendered:tablist.childElementCount};
  }
  const batch_ms = performance.now() - start;
  frames.forEach((f, j) => {
    const {index, tab, selected} = expected[j], r = f.box;
    const mounted = work.tabs <= 128 || index < 4;
    check(f.revision === j + 2 && f.title === tab.title && f.url === tab.url && f.busy === tab.busy &&
          (mounted ? f.label?.includes(tab.title) && f.spin === tab.busy : f.label === undefined),
          "Stale updated row at " + j);
    check(f.rendered > 1 && f.rendered <= Math.min(work.tabs, 128) &&
          f.selected === "true" && f.activeTitle === selected.title && f.address === selected.url &&
          f.action === (selected.busy ? "stop" : "reload") && r.width > 0 && r.height > 0 &&
          r.left >= area.left - 0.6 && r.right <= area.right + 0.6, "Stale active tab at " + j);
  });
  await idle();
  check(Number.isFinite(batch_ms) && batch_ms > 0 && state.kind === "state" && !commands().length &&
        !("index" in state || "tab" in state) && Object.entries(controls()).every(([k,v]) => state[k] === v) &&
        JSON.stringify(state.tabs) === JSON.stringify(tabs),
        "Wrong final state or timing");
  if (candidate) check(state.tabs === originalRows && tabPositions === positions, "Rebuilt tab index");
  const result = {batch_ms, bytes, initial_bytes:size(initial), peak_rendered:Math.max(...frames.map(f => f.rendered))};
  if (!diagnostic) return result;

  // Excluded warm-up only. Invalid messages must never partially mutate local state.
  const rev = state.revision, before = JSON.stringify(state);
  const good = update(rev + 1, active, {...tabs[active], title:"Untrusted"});
  const bad = [{revision:rev}, {revision:rev-1}, {revision:rev+2}, {revision:undefined},
    {index:3}, {index:-1}, {index:tabs.length}, {index:2.5}, {index:undefined}, {tab:null}, {tabs:[]},
    {active:tabs[3].id}, {home:true}, {recovery:-1}, {back:1}, {zoom:0}];
  for (const row of [{id:tabs[3].id}, {pinned:true}, {sleeping:true}, {url:""}, {url:null},
                     {title:undefined}, {busy:1}, {mute:null}, {icon:false}])
    bad.push({tab:{...good.tab, ...row}});
  for (const patch of bad) {
    emit({...good, ...patch});
    check(JSON.stringify(commands()) === '[{"cmd":"syncTabs"}]' && JSON.stringify(state) === before &&
          state.tabs === originalRows && tabPositions === positions && node(active).title === tabs[active].title &&
          addr.value === tabs[active].url, "Invalid update changed state " + JSON.stringify(patch));
  }
  emit(full(rev + 2));
  const apply = (i, changes) => {
    tabs[i] = {...tabs[i], ...changes};
    emit(update(state.revision + 1, i, tabs[i]));
    check(JSON.stringify(state.tabs[i]) === JSON.stringify(tabs[i]), "Dropped update " + i);
  };
  const select = i => {
    emit({kind:"selection", revision:state.revision, ...controls(i)});
    check(state.active === tabs[i].id && node(i).title.includes(tabs[i].title) &&
          addr.value === tabs[i].url, "Failed selection after update");
  };
  // The selected tab's close control must survive navigation, even with keyboard focus.
  const row = node(active), close = row.querySelector("[data-close]"), label = row.querySelector("span");
  close.focus({preventScroll:true});
  apply(active, {busy:true});
  const spinner = row.firstElementChild;
  const title = '<svg onload="throw 0"> & preview';
  apply(active, {title, url:"https://changed.invalid/loading", icon:marks.g.split(",")[1]});
  check(row.firstElementChild === spinner && spinner.classList.contains("spin") &&
        label.textContent === title && label.childElementCount === 0 && label.isConnected &&
        document.activeElement === close, "Rebuilt the loading tab or parsed page text as markup");
  apply(active, {busy:false});
  const loaded = row.firstElementChild;
  apply(active, {title:"Final title", url:"https://changed.invalid/done"});
  check(loaded.src === marks.g && loaded === row.firstElementChild && label.textContent === "Final title" &&
        !row.querySelector(".spin") && document.activeElement === close, "Lost focus or reloaded favicon");
  apply(active, {icon:""});
  check(row.firstElementChild.querySelector("path")?.getAttribute("d") === ico.globe &&
        close === row.querySelector("[data-close]"), "Stale page icon");
  close.blur();
  apply(middle, {title:"Offscreen update"});
  check(work.tabs <= 128 || !node(middle), "Mounted a distant row");
  select(middle);
  select(active);
  // A drag freezes the painted strip until release, including scroll-driven renders.
  const oldTitle = node(3).title;
  tablist.ondragstart({target:node(3), dataTransfer:{setData() {}}});
  apply(3, {title:"Pending drag title"});
  tablist.dispatchEvent(new Event("scroll"));
  check(node(3).title === oldTitle, "Repainted a dragged tab");
  tablist.ondragend();
  check(node(3).title === tabs[3].title, "Drag lost updated title");
  tablist.scrollLeft = tablist.scrollWidth;
  await idle();
  const scroll = tablist.scrollLeft, end = node(last), image = marks.g.split(",")[1];
  markTab(tabs[last].id, false);
  apply(last, {title:"Marked page", icon:image, mute:true});
  await idle();
  check(scroll > 0 && scroll === tablist.scrollLeft && end === node(last) && document.activeElement === end &&
        end.classList.contains("marked") && end.getAttribute("aria-label").includes("Marked page") &&
        end.querySelector("img")?.src === marks.g &&
        [...end.querySelectorAll("svg path")].some(p => p.getAttribute("d") === ico.mute), "Lost mark or scroll");
  action("closeMarked", tabs[last].id);
  apply(last, {title:"Updated again"});
  check($("#confirmMarked"), "Title disrupted close confirmation");
  apply(last, {url:"https://changed.invalid/"});
  check(pop.hidden && !commands().length, "Stale close confirmation");

  const type = (input, text) => {
    input.focus();
    input.value = text;
    input.dispatchEvent(new Event("input", {bubbles:true}));
    input.setSelectionRange(1, 3);
  };
  type(addr, "@tabs needle");
  apply(3, {title:"Needle result"});
  apply(active, {url:"https://active.invalid/"});
  check(document.activeElement === addr && addr.value === "@tabs needle" && addr.selectionStart === 1 &&
        addr.selectionEnd === 3 && +$("#scopeResults [data-select]")?.dataset.select === tabs[3].id,
        "Lost edited address or scoped search");
  emit({kind:"dismiss"});
  action("tabs");
  const filter = $("#filter");
  type(filter, "needle");
  apply(3, {title:"Different"});
  apply(last, {title:"New needle"});
  check(document.activeElement === filter && filter.value === "needle" && $$("#rows [data-select]").length === 1 &&
        +$("#rows [data-select]").dataset.select === tabs[last].id, "Stale tab search");
  action("find");
  apply(3, {busy:true});
  check($("#findTerm") && !commands().length, "Background load closed Find");
  apply(active, {busy:true});
  check(pop.hidden && JSON.stringify(commands()) === JSON.stringify([{cmd:"endFind", id:tabs[active].id}]),
        "New active load did not end Find");
  return result;
}"""


def compare(browser, host, pages, work, pairs, fixture):
    warmup, samples, summary = [], [], {}
    for pair in range(pairs + 1):
        for variant in (pages if pair % 2 else reversed(pages)):
            candidate = variant == "candidate"
            with offline(browser, pages[variant], host) as page:
                values = page.evaluate(fixture, dict(work=work, candidate=candidate, diagnostic=candidate and not pair))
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


def run(fixture, scenarios, method, excludes, baseline, updates, path, description):
    cli = argparse.ArgumentParser(description=description, epilog=method)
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
    source = {"baseline": shell(baseline), "candidate": shell(None)}
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True,
                                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).strip()
    report = dict(revision=revision, baseline=baseline or "workspace (full state)", candidate="workspace",
                  scenarios=scenarios,
                  updates_per_batch=updates, pairs=args.pairs, warmup_pairs=1, viewport=VIEWPORT, metric=method,
                  excludes=excludes, playwright=version("playwright"), engines={},
                  fixture_sha256=hashlib.sha256(path.read_bytes()).hexdigest())
    flags = ["--disable-background-networking", "--disable-component-update", "--disable-sync",
             "--no-proxy-server", "--host-resolver-rules=MAP * ~NOTFOUND"]
    with sync_playwright() as p:
        for engine, host in ((p.chromium, "windows"), (p.webkit, "linux")):
            pages = {key: document(html, host) for key, html in source.items()}
            browser = engine.launch(headless=True, args=flags if engine == p.chromium else [])
            try:
                cases = {k: compare(browser, host, pages, work, 0 if args.check else args.pairs, fixture)
                         for k, work in scenarios.items()}
                report["engines"][engine.name] = dict(
                    host=host, version=browser.version, scenarios=cases,
                    html_sha256={k: hashlib.sha256(v.encode()).hexdigest() for k, v in pages.items()})
                print(engine.name, browser.version, host, "passed", flush=True)
            finally:
                browser.close()
    if args.output:
        args.output.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    run(FIXTURE, SCENARIOS, METHOD, EXCLUDES, BASELINE, 18, Path(__file__), __doc__)
