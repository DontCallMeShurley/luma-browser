"""Compare the active tab's context menu in two offline Luma shells."""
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
from marked_tabs import fixture
from memory_settings import library


CYCLES = 12
METHOD = (
    "Open the middle tab's context menu and dismiss it with Escape 12 times. The first tab "
    "is pinned. The page clock includes synthetic event dispatch, menu layout, checking "
    "enabled actions and restoring focus. Each batch uses a fresh offline context with one "
    "untimed practice cycle. Alternate order and exclude the warm-up pair."
)
EXCLUDES = (
    "Shell startup, initial state, native input, IPC, page loading, asynchronous callbacks, "
    "paint and automation round trips. Tabs are synthetic shell rows."
)

TRIAL = """async ({packets, cycles}) => {
  const check = (ok, reason) => { if (!ok) throw Error(reason); };
  const frame = () => new Promise(resolve => requestAnimationFrame(resolve));
  check(sent.filter(m => m.cmd === "ready").length === 1, "Missing shell handshake");
  for (const packet of packets) window.deliver(JSON.parse(packet));
  await document.fonts.ready;
  await frame();
  const {tabs, active} = JSON.parse(packets[1]);
  const target = tablist.querySelector('[aria-selected=true]');
  check(!document.hidden && target && +target.dataset.tab === active, "Wrong selected tab");
  const rect = target.getBoundingClientRect();
  const clientX = rect.left + rect.width / 2, clientY = rect.top + rect.height / 2;
  check(target.contains(document.elementFromPoint(clientX, clientY)), "Selected tab outside strip");

  function cycle() {
    target.dispatchEvent(new MouseEvent("contextmenu", {
      bubbles:true, cancelable:true, button:2, clientX, clientY
    }));
    const menu = document.querySelector('#tabContext[role=menu]');
    check(menu && menu.contains(document.activeElement), "Missing menu focus");
    const box = menu.getBoundingClientRect();
    check(box.width > 0 && box.height > 0 && box.left >= 0 && box.right <= innerWidth &&
          box.top >= 0 && box.bottom <= innerHeight, "Clipped menu");
    for (const action of ["togglePinned", "closeOthers", "closeRight"]) {
      const item = menu.querySelector('[data-action="' + action + '"]:enabled');
      check(item && +item.dataset.onid === active && item.offsetHeight > 0, "Wrong action " + action);
    }
    document.activeElement.dispatchEvent(new KeyboardEvent("keydown", {
      key:"Escape", bubbles:true, cancelable:true
    }));
    check(document.activeElement === target && !document.getElementById("tabContext"), "Failed dismissal");
  }
  cycle();
  await frame();
  const start = performance.now();
  for (let i = 0; i < cycles; i++) cycle();
  const batch_ms = performance.now() - start;
  await frame();
  check(!document.hidden && state.active === active &&
        JSON.stringify(state.tabs) === JSON.stringify(tabs), "Tab state changed");
  return {batch_ms, cycles, tabs:state.tabs.length, active_id:state.active,
          focused:document.activeElement === target};
}"""


def compare(browser, host, pages, packets, work, pairs):
    warmup, samples, summary = [], [], {}
    wins = dict(baseline=[], candidate=[], ties=[])
    for pair in range(pairs + 1):
        times = {}
        for variant in (pages if pair % 2 else reversed(pages)):
            with offline(browser, pages[variant], host) as page:
                row = page.evaluate(TRIAL, dict(packets=packets, cycles=CYCLES))
            elapsed = row["batch_ms"]
            if not (0 < elapsed < math.inf and row["focused"] and row["cycles"] == CYCLES
                    and row["tabs"] == work["tabs"] and row["active_id"] == work["active_id"]):
                raise RuntimeError(f"Invalid menu batch {row}")
            times[variant] = elapsed
            (samples if pair else warmup).append(dict(pair=pair, variant=variant, **row))
        if pair:
            winner = "ties" if times["baseline"] == times["candidate"] else min(times, key=times.get)
            wins[winner].append(pair)
    if pairs:
        for variant in pages:
            values = [r["batch_ms"] for r in samples if r["variant"] == variant]
            summary[variant] = dict(batch_ms=dict(median=median(values), min=min(values), max=max(values)))
        print(host, work["tabs"], summary, wins, flush=True)
    return dict(warmup=warmup, samples=samples, summary=summary, wins=dict(batch_ms=wins))


def main():
    cli = argparse.ArgumentParser(description=__doc__, epilog=METHOD)
    cli.add_argument("--baseline", required=True, help="Full Git commit of the baseline shell")
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--pairs", type=int, default=6)
    mode.add_argument("--check", action="store_true", help="Only validate the warm-up pair")
    cli.add_argument("--output", type=Path)
    args = cli.parse_args()
    if not re.fullmatch("[0-9a-f]{40}", args.baseline):
        cli.error("Use a full lowercase baseline commit")
    if args.pairs < 2 or args.pairs % 2 or (args.check and args.output):
        cli.error("Use --check alone or an even --pairs count of at least 2")
    if os.name == "nt":
        psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    os.environ["GIT_NO_LAZY_FETCH"] = "1"
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True,
                                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).strip()
    sources = {"baseline": shell(args.baseline), "candidate": shell(None)}
    scenarios, payloads = {}, {}
    for n in (8, 5000):
        tabs = fixture(n)
        tabs[0]["pinned"] = True
        active = tabs[n // 2]["id"]
        scenarios[str(n)] = dict(tabs=n, pinned=1, active_index=n // 2, active_id=active)
        state = dict(kind="state", revision=1, tabs=tabs, active=active, home=False, zoom=100)
        payloads[str(n)] = [json.dumps(m, separators=(",", ":")) for m in (library(1), state)]
    report = dict(revision=revision, baseline=args.baseline, candidate="workspace", scenarios=scenarios,
                  cycles_per_batch=CYCLES, pairs=args.pairs, warmup_pairs=1, viewport=VIEWPORT,
                  metric=METHOD, excludes=EXCLUDES, playwright=version("playwright"), engines={},
                  fixture_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                  payload_sha256={k: sha256("\n".join(v).encode()).hexdigest() for k, v in payloads.items()})
    flags = ["--disable-background-networking", "--disable-component-update", "--disable-sync",
             "--no-proxy-server", "--host-resolver-rules=MAP * ~NOTFOUND"]
    with sync_playwright() as p:
        for engine, host in ((p.chromium, "windows"), (p.webkit, "linux")):
            pages = {key: document(html, host) for key, html in sources.items()}
            browser = engine.launch(headless=True, args=flags if engine == p.chromium else [])
            try:
                cases = {k: compare(browser, host, pages, payloads[k], work, 0 if args.check else args.pairs)
                         for k, work in scenarios.items()}
                report["engines"][engine.name] = dict(host=host, version=browser.version, scenarios=cases,
                    html_sha256={k: sha256(v.encode()).hexdigest() for k, v in pages.items()})
                print(engine.name, browser.version, host, "passed", flush=True)
            finally:
                browser.close()
    if args.output:
        args.output.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
