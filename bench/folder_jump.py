"""Paired offline timings for reaching the last of 5,000 bookmarks from the bar."""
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

from bookmark_folder import BATCH, SIZE, VIEWPORT, document, offline
from tabs import show_initial_tab
from bookmarks import ROOT, shell

BASELINE = "05a3103977ac6302ac89ba672c11c4678f703883"
METHOD = (
    "Fresh offline context per sample. Page clock from the folder button click to synchronous "
    "popup layout (open_ms) and, including that opening, to focusing and hit-testing the final "
    "link (reach_ms). Each real Show more or Last page button is scrolled into view, focused, "
    "hit-tested and clicked programmatically, with forced layout and batch boundary checks. "
    "Actions exclude opening the folder. Rows count final mounted bookmark links."
)
EXCLUDES = (
    "Engine startup, library setup, native IPC, paint, human input delays, Playwright round trips, "
    "full final order validation and navigating to the link."
)

FIXTURE = """async ({size, batch, jump}) => {
  const check = (ok, message) => { if (!ok) throw Error(message); };
  const stars = Array.from({length:size}, (_, i) => ({
    title:"Page " + i, url:"https://folder.invalid/page/" + i, time:1000 + i, folders:["Reading"]
  }));
  deliver({kind:"library", revision:21, data:{stars, history:[], pins:[], engine:"Google",
    theme:"system", show_bar:true, show_pins:false, locale:"en", site_zoom:{}}});
  await document.fonts.ready;
  await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
  const get = id => document.getElementById(id), panel = get("panel");
  function reach(el) {
    check(el && !el.disabled, "Missing or disabled control");
    el.scrollIntoView({block:"center"});
    el.focus({preventScroll:true});
    const r = el.getBoundingClientRect();
    const hit = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
    check(document.activeElement === el && r.width && r.height && hit && el.contains(hit),
          "Control not focused or visible");
  }
  const button = document.querySelector("#barlinks [data-folder]");
  check(!document.hidden && panel.hidden, "Shell unavailable");
  reach(button);
  const start = performance.now();
  button.click();
  const height = panel.offsetHeight;
  const open_ms = performance.now() - start;
  const rows = get("folderRows"), more = get("moreFolder");
  const lastPage = Math.floor((size - 1) / batch);
  function verify(first, end) {
    check(rows.childElementCount === end - first && rows.lastElementChild.offsetHeight &&
          rows.firstElementChild.dataset.go === stars[first].url &&
          rows.lastElementChild.dataset.go === stars[end - 1].url, "Incorrect displayed batch");
  }
  check(height > 0 && !panel.hidden, "Missing folder popup");
  verify(0, batch);
  let actions = 0;
  const control = jump ? get("lastFolder") : more;
  do {
    reach(control);
    const previous = rows.lastElementChild;
    control.click();
    actions++;
    const page = jump ? lastPage : actions;
    verify(jump ? page * batch : 0, Math.min(size, (page + 1) * batch));
    if (!jump) check(previous.nextElementSibling?.dataset.go === stars[page * batch].url,
                     "Skipped first bookmark of batch");
  } while (!jump && actions < lastPage);
  const last = rows.lastElementChild;
  reach(last);
  const reach_ms = performance.now() - start;
  const offset = jump ? lastPage * batch : 0;
  const links = [...rows.querySelectorAll("[data-go]")];
  check(more.hidden && links.length === size - offset && last === links.at(-1) &&
        links.every((link, i) => link.dataset.go === stars[offset + i].url), "Wrong final order");
  return {open_ms, reach_ms, rows:links.length, actions};
}"""


def compare(browser, host, pages, pairs):
    warmup, samples = [], []
    for pair in range(pairs + 1):
        for variant in (pages if pair % 2 else reversed(pages)):
            jump = variant == "candidate"
            with offline(browser, pages[variant], host) as page:
                show_initial_tab(page)
                values = page.evaluate(FIXTURE, dict(size=SIZE, batch=BATCH, jump=jump))
            if not 0 < values["open_ms"] <= values["reach_ms"] < float("inf"):
                raise RuntimeError(values)
            (samples if pair else warmup).append(dict(pair=pair, variant=variant, **values))
            print(pair or "warm-up", variant, values, flush=True)
    summary = {}
    for variant in pages:
        summary[variant] = {}
        for metric in ("open_ms", "reach_ms", "rows", "actions"):
            series = [row[metric] for row in samples if row["variant"] == variant]
            summary[variant][metric] = dict(min=min(series), median=median(series), max=max(series))
    return dict(warmup=warmup, samples=samples, summary=summary)


def main():
    cli = argparse.ArgumentParser(description=__doc__, epilog=METHOD)
    cli.add_argument("--pairs", type=int, default=6)
    cli.add_argument("--output", type=Path)
    args = cli.parse_args()
    if args.pairs < 2 or args.pairs % 2:
        cli.error("Use an even number of pairs of at least 2")
    if os.name == "nt":
        psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    os.environ["GIT_NO_LAZY_FETCH"] = "1"
    source = {"baseline": shell(BASELINE), "candidate": shell(None)}
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True,
                                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).strip()
    report = dict(revision=revision, baseline=BASELINE, candidate="workspace", size=SIZE, batch=BATCH,
                  pairs=args.pairs, warmup_pairs=1, viewport=VIEWPORT, metric=METHOD, excludes=EXCLUDES,
                  playwright=version("playwright"), fixture_sha256=hashlib.sha256(FIXTURE.encode()).hexdigest(),
                  engines={})
    flags = ["--disable-background-networking", "--disable-component-update", "--disable-sync",
             "--no-proxy-server", "--host-resolver-rules=MAP * ~NOTFOUND"]
    with sync_playwright() as p:
        for engine, host in ((p.chromium, "windows"), (p.webkit, "linux")):
            pages = {key: document(html, host) for key, html in source.items()}
            browser = engine.launch(headless=True, args=flags if engine == p.chromium else [])
            try:
                print(engine.name, browser.version, host, flush=True)
                results = compare(browser, host, pages, args.pairs)
                report["engines"][engine.name] = dict(
                    host=host, version=browser.version, **results,
                    html_sha256={k: hashlib.sha256(v.encode()).hexdigest() for k, v in pages.items()})
            finally:
                browser.close()
    if args.output:
        args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
