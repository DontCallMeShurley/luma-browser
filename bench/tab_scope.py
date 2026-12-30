"""Compare @tabs address-bar searches over synthetic tabs in two offline Luma shells."""
import argparse
from hashlib import sha256
from importlib.metadata import version
import json
import math
import os
from pathlib import Path
from statistics import median
import subprocess

import psutil
from playwright.sync_api import sync_playwright

from bookmark_folder import VIEWPORT, document, offline
from bookmarks import ROOT, shell
from downloads import commands


BASELINE = "5490aa5f3d59d774971001833617fcbfc9bbecbf"
SIZES = (64, 5000)
PREFIX = "@tabs "
KEYS = [*"finances", "Backspace", "Backspace", *"ial"]
METHOD = (
    "One fresh offline context per sample. Type @tabs first, then sum 13 page-clock intervals "
    "from trusted input capture through synchronous suggestions and forced results layout. "
    "Type finances, backspace twice, then type ial. Individual inputs can round to zero. "
    "Alternate variant order and exclude warm-up pair zero."
)
EXCLUDES = (
    "Startup, tab delivery, prefix typing, keydown and text insertion before input, gaps between "
    "events, Playwright round trips, paint, validation, Enter, live update checks and native work."
)

FIXTURE = """async ({size, prefix, keys, measure}) => {
  const check = (ok, reason) => { if (!ok) throw Error(reason); };
  const get = id => document.getElementById(id), field = get("address");
  const tabs = Array.from({length:size}, (_, i) => ({id:17 + (size-i)*3, title:'Notes ' + i,
    url:'https://news.invalid/item/' + i, busy:false, sleeping:false, pinned:false, mute:false, icon:""}));
  Object.assign(tabs[0], {title:"New tab", url:""});
  ["Folio", "File", "Field notes", "Fine art", "Final plan", "Finalists", "Finding ideas"]
    .forEach((title, i) => tabs[i+1].title = title);
  tabs.at(-5).title = "Financing offers";
  const target = tabs.at(-4);
  Object.assign(target, {title:'Financial <b data-fake>report</b>', sleeping:true});
  Object.assign(tabs.at(-3), {title:"Finance", url:target.url});
  tabs.at(-2).url = "https://ledger.invalid/financ";
  tabs.at(-1).url = "https://ledger.invalid/finances";
  let revision = 0, active = tabs[0];
  const push = packet => deliver(structuredClone({...packet, revision:++revision, active:active.id,
    home:!active.url, back:!!active.url, forward:false, max:false, full:false, zoom:100, recovery:0, reopen:false}));
  deliver({kind:"library", revision:1, historyRevision:1, data:{stars:[], history:[], pins:[],
    engine:"Google", theme:"system", show_bar:false, show_pins:false, locale:"en", site_zoom:{}}});
  push({kind:"state", tabs});
  await document.fonts.ready;
  await new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done)));
  check(!document.hidden && field.offsetWidth && !field.value && get("panel").hidden, "Shell not idle");
  field.focus();

  function capture() {
    const box = get("scopeResults");
    check(box?.dataset.scope === "tabs" && !box.querySelector("[data-fake]") && box.offsetHeight &&
          document.activeElement === field && !get("panel").hidden, "Scope, layout, escaping or focus");
    const rows = [...box.querySelectorAll("[data-select]")];
    const selected = [...box.querySelectorAll('[aria-selected="true"]')];
    check(selected.length <= 1 && field.getAttribute("aria-activedescendant") === (selected[0]?.id ?? null),
          "Stale accessible selection");
    return {raw:field.value, more:!!get("scopeMore"), marked:Number(selected[0]?.dataset.select || 0),
      entries:rows.map(r => [+r.dataset.select, r.querySelector(".ellipsis").firstChild.textContent,
                              r.querySelector("small").textContent])};
  }
  function verify(frame, term, marked = 0) {
    const hits = tabs.filter(t => (t.title + " " + t.url).toLowerCase().includes(term));
    const entries = hits.slice(0,6).map(t => [t.id, t.title + (t.sleeping ? " · Loads when selected" : ""), t.url]);
    check(frame.raw === prefix + term && frame.marked === marked && frame.more === (hits.length > 6) &&
          JSON.stringify(frame.entries) === JSON.stringify(entries), "Wrong suggestions for " + frame.raw);
    return hits.length;
  }
  const frames = [], input_ms = [], listeners = new AbortController();
  window.startScope = () => {
    verify(capture(), "");
    let start;
    const signal = listeners.signal;
    if (measure) field.addEventListener("input", () => { start = performance.now(); }, {capture:true, signal});
    field.addEventListener("input", event => {
      const height = get("scopeResults").offsetHeight;
      if (measure) input_ms.push(performance.now() - start);
      check(event.isTrusted && height > 0, "Missing trusted input or layout");
      frames.push(capture());
    }, {signal});
  };
  window.finishScope = () => {
    listeners.abort();
    check(frames.length === keys.length, "Wrong input count");
    let term = "";
    const counts = frames.map((f, i) => {
      term = keys[i] === "Backspace" ? term.slice(0,-1) : term + keys[i];
      return verify(f, term);
    });
    check(counts.join() === "12,11,9,7,5,5,2,1,2,5,2,1,1", "Unexpected workload " + counts);
    return {input_ms, result_counts:counts, target:target.id};
  };

  // The oracle owns a separate tab array. Compact edits mutate the shell's array in place.
  const current = marked => verify(capture(), "financial", marked);
  const update = (index, changes) => push({kind:"tabUpdated", index, tab:Object.assign(tabs[index], changes)});
  window.refreshScope = () => {
    current(target.id);
    update(2, {title:"New FINANCIAL report"});
    current(target.id);
    update(size-1, {url:"https://late.invalid/financial"});
    current(target.id);
    const move = {kind:"tabMoved", from:size-1, to:1, id:tabs.at(-1).id, target:tabs[1].id};
    tabs.splice(1, 0, tabs.pop());
    push(move);
    current(target.id);
    const old = get("scopeResults").querySelector(".chosen"), index = tabs.indexOf(target);
    tabs.splice(index, 1);
    push({kind:"tabRemoved", index, id:target.id, count:tabs.length});
    current();
    old.click();
  };
  window.retargetScope = () => {
    current(tabs[1].id);
    update(1, {url:"https://late.invalid/financial?changed"});
    current();
  };
  window.insertScope = () => {
    const old = get("scopeItem0");
    active = {...tabs[1], id:99999, url:"https://new.invalid/financial", title:"Inserted"};
    tabs.splice(1, 0, active);
    push({kind:"tabInserted", index:1, count:tabs.length, tab:active});
    check(get("panel").hidden && !get("scopeResults") && field.value === active.url, "Stale scope after switch");
    old.click();
  };
  window.verifyScope = () => current();
}"""


def sample(page, size, diagnostic, measure):
    page.evaluate(FIXTURE, dict(size=size, prefix=PREFIX, keys=KEYS, measure=measure))
    keys = page.keyboard
    keys.type(PREFIX)
    page.evaluate("startScope()")
    for key in KEYS:
        keys.press(key)
    row = page.evaluate("finishScope()")
    times = row["input_ms"]
    row["search_ms"] = sum(times)
    if measure and (len(times) != len(KEYS) or min(times) < 0 or not 0 < row["search_ms"] < math.inf):
        raise RuntimeError("Invalid input timing")
    if commands(page):
        raise RuntimeError("Unexpected host command while typing")
    keys.press("Enter")
    if commands(page) != [dict(cmd="select", id=row.pop("target"))] or page.locator("#panel").is_visible():
        raise RuntimeError("Enter did not select the sleeping tab by ID")
    if diagnostic:
        field = page.locator("#address")
        field.fill(PREFIX + "financial")
        for action in ("refreshScope()", "retargetScope()"):
            keys.press("ArrowDown")
            page.evaluate(action)
            keys.press("Enter")
            if commands(page):
                raise RuntimeError("Stale tab selection activated after refresh")
        page.evaluate("insertScope()")
        field.fill(PREFIX + "financial")
        page.evaluate("verifyScope()")
    return row


def compare(browser, host, pages, size, pairs):
    warmup, samples, summary = [], [], {}
    for pair in range(pairs + 1):
        for variant in (pages if pair % 2 else reversed(pages)):
            with offline(browser, pages[variant], host) as page:
                row = sample(page, size, pair == 0, bool(pairs))
            (samples if pair else warmup).append(dict(pair=pair, variant=variant, **row))
    if pairs:
        for variant in pages:
            times = [r["search_ms"] for r in samples if r["variant"] == variant]
            summary[variant] = dict(search_ms=dict(min=min(times), median=median(times), max=max(times)))
        print(host, size, summary, flush=True)
    return dict(warmup=warmup, samples=samples, summary=summary)


def main():
    cli = argparse.ArgumentParser(description=__doc__, epilog=METHOD)
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--pairs", type=int, default=6)
    mode.add_argument("--check", action="store_true", help="Validate both shells without timings")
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
    report = dict(revision=revision, baseline=BASELINE, candidate="workspace", sizes=SIZES, prefix=PREFIX,
                  keys=KEYS, pairs=args.pairs, warmup_pairs=1, viewport=VIEWPORT, metric=METHOD,
                  excludes=EXCLUDES, playwright=version("playwright"), engines={},
                  fixture_sha256=sha256(Path(__file__).read_bytes()).hexdigest())
    flags = ["--disable-background-networking", "--disable-component-update", "--disable-sync",
             "--no-proxy-server", "--host-resolver-rules=MAP * ~NOTFOUND"]
    with sync_playwright() as p:
        for engine, host in ((p.chromium, "windows"), (p.webkit, "linux")):
            pages = {key: document(html, host) for key, html in source.items()}
            browser = engine.launch(headless=True, args=flags if engine == p.chromium else [])
            try:
                cases = {str(n): compare(browser, host, pages, n, 0 if args.check else args.pairs) for n in SIZES}
                report["engines"][engine.name] = dict(
                    host=host, version=browser.version, scenarios=cases,
                    html_sha256={k: sha256(v.encode()).hexdigest() for k, v in pages.items()})
                print(engine.name, browser.version, host, "passed", flush=True)
            finally:
                browser.close()
    if args.output:
        args.output.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
