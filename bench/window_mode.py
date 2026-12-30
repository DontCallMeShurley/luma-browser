"""Compare full state and windowMode messages in the same offline Windows shell."""
import argparse
from hashlib import sha256
from importlib.metadata import version
import json
import os
from pathlib import Path
import subprocess

import psutil
from playwright.sync_api import sync_playwright

from bookmark_folder import VIEWPORT, document
from bookmarks import ROOT, shell
from tab_updates import compare


SCENARIOS = {str(n): dict(tabs=n, changes=12) for n in (8, 64, 1000, 5000)}
METHOD = (
    "Alternate maximize and restore six times each in a fixed Windows shell viewport. "
    "Each batch includes JSON decoding, synchronous handling, button readback and forced "
    "layout for all 12 messages. Bytes count those messages in UTF-8. Use a fresh offline "
    "context per sample, exclude the warm-up pair and alternate order."
)
EXCLUDES = (
    "Actual window resizing, native processing and IPC, startup, initial state, packet creation, "
    "validation, paint and asynchronous work. Tab counts represent synthetic shell rows."
)

FIXTURE = """async ({work, candidate}) => {
  const check = (ok, reason) => { if (!ok) throw Error(reason); };
  const idle = () => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));
  const tabs = Array.from({length:work.tabs}, (_, i) => ({
    id:i + 1, title:"Page " + i, url:"https://library.invalid/page/" + i,
    busy:false, sleeping:false, pinned:i < 2, mute:false, icon:""
  }));
  const target = tabs[Math.floor(tabs.length / 2)];
  const snapshot = (revision, max) => JSON.stringify({kind:"state", revision, tabs, active:target.id,
    home:false, back:true, forward:false, max, full:false, recovery:0, zoom:100, reopen:false});
  const initial = snapshot(1, false);
  const packets = Array.from({length:work.changes}, (_, i) => {
    const max = i % 2 === 0;
    return candidate ? JSON.stringify({kind:"windowMode", max, full:false}) : snapshot(i + 2, max);
  });
  const encoder = new TextEncoder(), size = text => encoder.encode(text).length;
  const bytes = packets.reduce((sum, text) => sum + size(text), 0);
  deliver({kind:"locale", locale:"en", labels:{}});
  deliver({kind:"library", revision:1, historyRevision:1, data:{history:[], stars:[], pins:[],
    theme:"system", engine:"Google", show_bar:false, show_pins:true, locale:"en", site_zoom:{}}});
  deliver(JSON.parse(initial));
  await document.fonts.ready;
  await idle();
  const button = $("#max"), read = () => ({
    max:state.max, full:state.full, title:button.title, label:button.getAttribute("aria-label"),
    path:button.querySelector("svg path")?.getAttribute("d"), width:button.getBoundingClientRect().width
  });
  function verify(frame, max) {
    const title = max ? "Restore" : "Maximize";
    check(frame.max === max && frame.full === false && frame.width > 0 && frame.title === title &&
          frame.label === title && frame.path === (max ? ico.restore : ico.max), "Wrong " + title + " button");
  }
  function stable(revision) {
    const selected = $$('#tabs [aria-selected="true"]');
    check(!document.hidden && state.revision === revision && JSON.stringify({...state, revision:1}) === initial &&
          addr.value === target.url && selected.length === 1 && +selected[0].dataset.tab === target.id &&
          selected[0].offsetWidth > 0, "Changed tabs, address, selection or revision");
    verify(read(), false);
  }
  stable(1);
  const frames = new Array(packets.length);
  const start = work.check ? 0 : performance.now();
  for (let i = 0; i < packets.length; i++) {
    deliver(JSON.parse(packets[i]));
    frames[i] = read();
  }
  const batch_ms = work.check ? null : performance.now() - start;
  frames.forEach((frame, i) => verify(frame, i % 2 === 0));
  await idle();
  stable(candidate ? 1 : packets.length + 1);
  check(work.check || batch_ms > 0, "Invalid batch duration");
  return {batch_ms, bytes, initial_bytes:size(initial)};
}"""


def main():
    cli = argparse.ArgumentParser(description=__doc__, epilog=METHOD)
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--pairs", type=int, default=6)
    mode.add_argument("--check", action="store_true", help="Validate both variants without timing")
    cli.add_argument("--output", type=Path)
    args = cli.parse_args()
    if args.pairs < 2 or args.pairs % 2 or (args.check and args.output):
        cli.error("Use --check alone or an even --pairs count of at least 2")
    if os.name == "nt":
        psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    html = document(shell(None), "windows")
    pages = dict.fromkeys(("baseline", "candidate"), html)
    flags = ["--disable-background-networking", "--disable-component-update", "--disable-sync",
             "--no-proxy-server", "--host-resolver-rules=MAP * ~NOTFOUND"]
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True,
                                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).strip()
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=flags)
        try:
            cases = {key: compare(browser, "windows", pages, dict(work, check=args.check),
                                  0 if args.check else args.pairs, FIXTURE) for key, work in SCENARIOS.items()}
            engine = dict(host="windows", version=browser.version, scenarios=cases,
                          html_sha256=dict.fromkeys(pages, sha256(html.encode()).hexdigest()))
            print("chromium", browser.version, "windows passed", flush=True)
        finally:
            browser.close()
    if args.output:
        report = dict(revision=revision, baseline="workspace (full state)", candidate="workspace",
                      scenarios=SCENARIOS, updates_per_batch=12, pairs=args.pairs, warmup_pairs=1,
                      viewport=VIEWPORT, metric=METHOD, excludes=EXCLUDES, playwright=version("playwright"),
                      fixture_sha256=sha256(Path(__file__).read_bytes()).hexdigest(), engines=dict(chromium=engine))
        args.output.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
