"""Compare initial and warm bookmark-star layout in two offline Luma shells."""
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


BASELINE = "ac993ab2da055646686b882bfc02ac2d0d5287a3"
SELECTIONS = [1, 2, 3, 4, 5, 6, 7, 0, 3, 6, 1, 4, 7, 2, 5, 0, 5, 4, 7, 0, 3, 6, 1, 2]
SIZES = (20, 5000)
METRICS = ("first_ms", "selection_ms", "total_ms")
METHOD = (
    "One fresh offline context per sample, eight loaded tab records and a hidden bookmarks bar. "
    "first_ms covers decoding and applying the library and full state through the first unbookmarked "
    "tab layout. selection_ms covers 24 warm selection packets in the same task, including the first "
    "different address and any index construction. Half match among the final five bookmarks. "
    "Each step includes JSON.parse, synchronous shell dispatch, star and tab readback and forced "
    "layout. total_ms covers both intervals. The baseline has a styled star button but lacks its "
    "SVG. Both shells must update button color and accessible name; the candidate must also fill its icon."
)
EXCLUDES = (
    "Shell startup, packet preparation, native work, IPC, live page activation, paint, asynchronous "
    "events and validation, including same-size library replacements."
)

FIXTURE = """async ({size, selections, measure, candidate}) => {
  const check = (ok, reason) => { if (!ok) throw Error(reason); };
  const idle = () => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
  const urls = [
    "https://news.invalid/now", "https://news.invalid/story?lang=en#intro",
    "https://news.invalid/story?lang=es#intro", "https://news.invalid/duplicate",
    "https://news.invalid/story?lang=en#end", "https://news.invalid/weekly",
    "https://news.invalid/other", "http://news.invalid/other"
  ];
  const tabs = urls.map((url, i) => ({id:1201 - 7*i, title:"Page " + i, url, busy:false,
    sleeping:false, pinned:false, mute:false, icon:""}));
  const stars = Array.from({length:size}, (_, i) => ({title:"Reading " + i,
    url:"https://news.invalid/archive/" + i, time:1700000000 - i}));
  [5, 7, 3, 3, 1].forEach((index, i) => {
    Object.assign(stars[size - 5 + i], {url:urls[index], folders:["Folder " + i]});
  });
  const library = revision => JSON.stringify({kind:"library", revision, historyRevision:revision,
    data:{stars, pins:[], history:[], engine:"Google", theme:"system", show_bar:false,
      show_pins:true, startup:"new", save_passwords:false, accent:"", languages:[], locale:"en", site_zoom:{}}});
  const controls = i => ({revision:1, active:tabs[i].id, home:false, back:true, forward:false,
    max:false, full:false, recovery:0, zoom:100, reopen:false});
  const select = i => JSON.stringify({kind:"selection", ...controls(i)});
  const initial = JSON.stringify({kind:"state", tabs, ...controls(0)});
  const books = library(1), packets = selections.map(select);
  const sendPacket = text => deliver(JSON.parse(text));
  const star = document.getElementById("star");
  const field = document.getElementById("address"), strip = document.getElementById("tabs");
  function frame() {
    const selected = strip.querySelectorAll('[aria-selected="true"]');
    const svg = star.querySelector("svg"), style = getComputedStyle(svg || star);
    return {id:+selected[0]?.dataset.tab, count:selected.length, url:field.value,
      saved:star.classList.contains("saved"), title:star.title, aria:star.getAttribute("aria-label"),
      color:style.color, fill:svg && style.fill, visible:style.visibility === "visible",
      box:(svg || star).getBoundingClientRect()};
  }
  function verify(f, i, saved = i % 2 === 1) {
    const title = (saved ? "Remove bookmark" : "Bookmark this tab") + " (Ctrl+D)";
    check(f.count === 1 && f.id === tabs[i].id && f.url === urls[i], "Wrong active tab " + i);
    check(f.saved === saved && (f.color !== first.color) === saved &&
          f.title === title && f.aria === title, "Stale star " + i);
    if (candidate || f.fill) check(f.fill === (saved ? f.color : "none"), "Wrong star fill " + i);
    const r = f.box;
    check(f.visible && r.width && r.height && r.left >= 0 && r.right <= innerWidth && r.top >= 0 &&
          r.bottom <= innerHeight, "Hidden star " + i);
  }
  check(sent.filter(m => m.cmd !== "panel").map(m => m.cmd).join() === "ready", "Expected one ready");
  deliver({kind:"locale", locale:"en", labels:{}});
  await document.fonts.ready;
  await idle();
  const frames = new Array(packets.length);
  const start = measure ? performance.now() : 0;
  sendPacket(books);
  sendPacket(initial);
  const first = frame();
  const split = measure ? performance.now() : 0;
  for (let i = 0; i < packets.length; i++) {
    sendPacket(packets[i]);
    frames[i] = frame();
  }
  const end = measure ? performance.now() : 0;
  verify(first, 0);
  frames.forEach((f, i) => verify(f, selections[i]));
  await idle();
  verify(frame(), 2);
  check(!document.hidden && document.getElementById("bookmarkbar").hidden &&
        document.getElementById("panel").hidden && strip.childElementCount === 8, "Unexpected shell state");

  // Change a query, bookmark the initial miss and remove the two copies separately.
  stars[size-1].url = urls[2];
  stars[size-2].url = urls[0];
  sendPacket(library(2));
  verify(frame(), 2, true);
  for (const [i, saved] of [[1,false], [0,true], [3,true]]) {
    sendPacket(select(i));
    verify(frame(), i, saved);
  }
  stars[size-3].url = urls[4];
  sendPacket(library(3));
  verify(frame(), 3, false);
  sendPacket(select(4));
  verify(frame(), 4, true);
  return {first_ms:split-start, selection_ms:end-split, total_ms:end-start};
}"""


def compare(browser, host, pages, size, pairs):
    warmup, samples, summary = [], [], {}
    for pair in range(pairs + 1):
        for variant in (pages if pair % 2 else reversed(pages)):
            with offline(browser, pages[variant], host) as page:
                row = page.evaluate(FIXTURE, dict(size=size, selections=SELECTIONS, measure=bool(pairs),
                                                  candidate=variant == "candidate"))
            if pairs and not (0 <= row["first_ms"] < row["total_ms"] and row["selection_ms"] > 0):
                raise RuntimeError(f"Invalid timing {row}")
            (samples if pair else warmup).append(dict(pair=pair, variant=variant, **row))
    if pairs:
        for variant in pages:
            summary[variant] = {}
            for metric in METRICS:
                values = [r[metric] for r in samples if r["variant"] == variant]
                summary[variant][metric] = dict(median=median(values), min=min(values), max=max(values))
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
    report = dict(revision=revision, baseline=BASELINE, candidate="workspace", viewport=VIEWPORT,
                  pairs=args.pairs, warmup_pairs=1, bookmarks=SIZES, tabs=8, initial_index=0,
                  selection_indices=SELECTIONS, switches_per_batch=len(SELECTIONS), metric=METHOD,
                  excludes=EXCLUDES, playwright=version("playwright"), engines={},
                  fixture_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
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
                    html_sha256={k: hashlib.sha256(v.encode()).hexdigest() for k, v in pages.items()})
                print(engine.name, browser.version, host, "passed", flush=True)
            finally:
                browser.close()
    if args.output:
        args.output.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
