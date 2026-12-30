"""Compare live, grouped history refresh in two offline Luma shells."""
import argparse
from hashlib import sha256
from importlib.metadata import version
import json
import math
import os
from pathlib import Path
import re
from statistics import median
import subprocess

from playwright.sync_api import sync_playwright
import psutil

from bookmark_folder import VIEWPORT, document, offline
from bookmarks import ROOT, shell
from history_list import SITES, VISITS, workload


BASELINE = "841fd1a277012504085837ba5049400ae47b9d88"
METHOD = (
    "One historyPush with Group by site in its default order. All 20 sites and 400 visits are "
    "expanded. A visit to site 13 moves it to the top and evicts the oldest address on site 19. "
    "The page clock covers JSON decoding, synchronous shell dispatch, forced layout and focused "
    "link readback. Variants alternate in fresh offline contexts after one warm-up pair."
)
EXCLUDES = (
    "Shell startup, opening History, expanding groups, native work, storage, IPC, asynchronous "
    "events, paint, automation round trips and correctness checks."
)

FIXTURE = """async ({packets, visits, sites}) => {
  const check = (ok, message) => { if (!ok) throw Error(message); };
  const frame = () => new Promise(resolve => requestAnimationFrame(resolve));
  const get = id => document.getElementById(id);
  const initial = JSON.parse(packets[1]).data.history;
  const push = packets.at(-1);
  const expected = [JSON.parse(push).visit, ...initial.slice(0, -1)];
  const selected = initial[16].url;
  check(sent.filter(m => m.cmd === "ready").length === 1, "Missing handshake");
  for (const packet of packets.slice(0, -1)) window.deliver(JSON.parse(packet));
  await document.fonts.ready;
  await frame();
  window.deliver({kind:"action", cmd:"history"});
  const root = get("rows"), toggle = get("groupHistory");
  check(toggle.getAttribute("aria-pressed") === "false", "Unexpected initial grouping");
  toggle.click();
  const links = () => root.querySelectorAll("[data-go]");
  for (const el of root.children) el.open = true;
  // WebKit may schedule toggle handlers across several animation frames.
  for (let n = 0; n < 120 && links().length !== visits; n++) await frame();
  check(links().length === visits, "Missing initial visits");
  const focus = [...links()].find(el => el.dataset.go === selected);
  focus.focus({preventScroll:true});
  focus.scrollIntoView({block:"center"});
  await frame();
  function verify(history) {
    const groups = new Map();
    for (const visit of history) {
      const host = new URL(visit.url).hostname;
      if (!groups.has(host)) groups.set(host, []);
      groups.get(host).push(visit);
    }
    check(!document.hidden && toggle.getAttribute("aria-pressed") === "true" &&
      (!get("historyOrder") || get("historyOrder").value === "recent") &&
      groups.size === sites && root.childElementCount === sites && links().length === visits &&
      get("moreHistory").hidden && get("allHistory").hidden, "Wrong history coverage");
    const active = document.activeElement, r = active.getBoundingClientRect();
    check(root.contains(active) && active.dataset.go === selected && r.height > 0 &&
      active.contains(document.elementFromPoint(r.left + r.width/2, r.top + r.height/2)),
      "Focused visit moved out of view");
    let i = 0;
    for (const [name, items] of groups) {
      const section = root.children[i++], rows = section.querySelectorAll("[data-go]");
      check(section.open && section.firstElementChild.dataset.historyHost === name &&
        +section.querySelector(".siteCount").textContent === items.length &&
        rows.length === items.length, "Wrong group " + name);
      rows.forEach((row, j) => {
        const visit = items[j];
        check(row.dataset.go === visit.url && row.querySelector(".ellipsis").firstChild.nodeValue === visit.title &&
          row.querySelector("[data-remove=forget]").dataset.target === visit.url &&
          row.offsetHeight > 0, "Stale link " + visit.url);
      });
    }
  }
  verify(initial);
  await frame();
  const start = performance.now();
  window.deliver(JSON.parse(push));
  const height = root.offsetHeight, active = document.activeElement.dataset.go;
  const refresh_ms = performance.now() - start;
  check(height > 0 && active === selected, "Incomplete synchronous refresh");
  verify(expected);
  await frame();
  verify(expected);
  return {refresh_ms, sites:root.childElementCount, visits:links().length,
    focused:document.activeElement.dataset.go === selected};
}"""


def payload():
    visit = dict(title="A fresh visit", url="https://site-13.invalid/visit/new", time=1700000010)
    push = dict(kind="historyPush", historyRevision=2, visit=visit)
    return [*workload(), json.dumps(push, separators=(",", ":"))]


def compare(browser, host, pages, packets, pairs):
    warmup, samples, summary = [], [], {}
    wins = dict(baseline=[], candidate=[], ties=[])
    for pair in range(pairs + 1):
        times = {}
        for variant in (pages if pair % 2 else reversed(pages)):
            with offline(browser, pages[variant], host) as page:
                row = page.evaluate(FIXTURE, dict(packets=packets, visits=VISITS, sites=SITES))
            elapsed = row["refresh_ms"]
            if not 0 < elapsed < math.inf or not row["focused"] or (row["visits"], row["sites"]) != (VISITS, SITES):
                raise RuntimeError(f"Invalid refresh result {row}")
            times[variant] = elapsed
            (samples if pair else warmup).append(dict(pair=pair, variant=variant, **row))
        if pair:
            winner = "ties" if times["baseline"] == times["candidate"] else min(times, key=times.get)
            wins[winner].append(pair)
    if pairs:
        for variant in pages:
            values = [r["refresh_ms"] for r in samples if r["variant"] == variant]
            summary[variant] = dict(refresh_ms=dict(median=median(values), min=min(values), max=max(values)))
        print(host, summary, wins, flush=True)
    return dict(warmup=warmup, samples=samples, summary=summary, wins=dict(refresh_ms=wins))


def main():
    cli = argparse.ArgumentParser(description=__doc__, epilog=METHOD)
    cli.add_argument("--baseline", default=BASELINE, help="Full Git commit of the baseline shell")
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--pairs", type=int, default=6)
    mode.add_argument("--check", action="store_true", help="Only run the warm-up pair")
    cli.add_argument("--output", type=Path)
    args = cli.parse_args()
    if not re.fullmatch("[a-f0-9]{40}", args.baseline):
        cli.error("Use a full lowercase baseline commit")
    if args.pairs < 2 or args.pairs % 2 or (args.check and args.output):
        cli.error("Use --check alone or an even --pairs count of at least 2")
    if os.name == "nt":
        psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    os.environ["GIT_NO_LAZY_FETCH"] = "1"
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True,
                                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).strip()
    sources = {"baseline": shell(args.baseline), "candidate": shell(None)}
    packets = payload()
    report = dict(revision=revision, baseline=args.baseline, candidate="workspace", visits=VISITS,
                  sites=SITES, updates=1, pairs=args.pairs, warmup_pairs=1, viewport=VIEWPORT,
                  metric=METHOD, excludes=EXCLUDES, playwright=version("playwright"), engines={},
                  fixture_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                  payload_sha256=sha256("\n".join(packets).encode()).hexdigest())
    flags = ["--disable-background-networking", "--disable-component-update", "--disable-sync",
             "--no-proxy-server", "--host-resolver-rules=MAP * ~NOTFOUND"]
    with sync_playwright() as p:
        for engine, host in ((p.chromium, "windows"), (p.webkit, "linux")):
            pages = {key: document(html, host) for key, html in sources.items()}
            browser = engine.launch(headless=True, args=flags if engine == p.chromium else [])
            try:
                result = compare(browser, host, pages, packets, 0 if args.check else args.pairs)
                report["engines"][engine.name] = dict(host=host, version=browser.version, **result,
                    html_sha256={k: sha256(v.encode()).hexdigest() for k, v in pages.items()})
                print(engine.name, browser.version, host, "passed", flush=True)
            finally:
                browser.close()
    if args.output:
        args.output.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
