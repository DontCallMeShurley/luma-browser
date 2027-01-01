"""Compare opening and typing into a 5,000-bookmark bar folder in offline Luma shells."""
import argparse
import hashlib
from importlib.metadata import version
import json
import math
import os
from pathlib import Path
from statistics import median
import subprocess

import psutil
from playwright.sync_api import sync_playwright

from bookmark_folder import BATCH, SIZE, VIEWPORT, document, offline
from bookmarks import ROOT, shell
from downloads import commands
from tabs import show_initial_tab


BASELINE = "7d9939dbe7b3d5575066ed105cf239240f52eed6"
QUERY = "report 4827"
METRICS = ("open_ms", "search_ms", "combined_ms")
METHOD = (
    "Fresh offline context per sample. Page clock from a programmatic folder click to "
    "synchronous popup layout (open_ms). Playwright types the query into the focused field. "
    "search_ms sums each input event from capture through the shell handler and a layout read. "
    "combined_ms adds opening and search within the same sample. Individual readings can be "
    "zero at coarse timer resolution. Pair zero is excluded from summaries."
)
EXCLUDES = (
    "Startup, library setup, keydown and text insertion before input, delays between events, "
    "Playwright round trips, paint, validation, Enter, native IPC and page navigation."
)

FIXTURE = """async ({size, batch, query}) => {
  const check = (ok, reason) => { if (!ok) throw Error(reason); };
  const types = ["Review", "Guide", "Report", "Notes", "Brief"];
  const stars = Array.from({length:size}, (_, i) => ({
    title:types[i % types.length] + " " + i, time:1700000000 + i,
    url:"https://library-" + i % 20 + ".invalid/articles/" + i + "?entry=" + i + "&lang=en",
    folders:["Reading", i < 96 || i % 2 === 0 ? "North" : "South", ...(i % 23 ? [] : ["Archive"])]
  }));
  stars[4410].title = 'Résumé <i data-fake="1">Plans & "notes"</i>';
  stars[4411].url = stars[4410].url;
  deliver({kind:"library", revision:1, historyRevision:1, data:{stars, history:[], pins:[],
    theme:"system", engine:"Google", show_bar:true, show_pins:false, locale:"en", site_zoom:{}}});
  await document.fonts.ready;
  await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
  const get = id => document.getElementById(id), panel = get("panel");
  const button = document.querySelector("#barlinks [data-folder]");
  check(!document.hidden && panel.hidden && button?.offsetWidth, "Missing bar folder");
  const start = performance.now();
  button.click();
  const height = panel.offsetHeight;
  const open_ms = performance.now() - start;
  check(height > 0 && !panel.hidden, "Missing popup");

  const capture = () => ({
    text:get("filterFolder").value, range:get("folderRange").textContent,
    links:[...get("folderRows").children].map(b => [b.dataset.go, b.title, b.querySelector("span").textContent]),
    first:get("firstFolder").disabled, prev:get("prevFolder").disabled,
    last:get("lastFolder").disabled, next:get("nextFolder").disabled, more:get("moreFolder").hidden,
    actions:get("folderActions").hidden, focused:document.activeElement === get("filterFolder")
  });
  const field = get("filterFolder"), rows = get("folderRows");
  const frames = [capture()], input_ms = [];
  let began;
  field.addEventListener("input", () => { began = performance.now(); }, true);
  field.addEventListener("input", e => {
    const height = rows.offsetHeight;
    const elapsed = performance.now() - began;
    check(e.isTrusted && height > 0, "Missing keyboard event or visible rows");
    input_ms.push(elapsed);
    frames.push(capture());
  });

  // Check each saved frame after typing, without priming the shell's search index.
  const label = l => [...l.folders.slice(1), l.title].join(" / ");
  function verify(frame, text, at = 0, limit = batch) {
    const q = text.trim().toLowerCase();
    const matches = stars.filter(l => (label(l) + " " + l.url).toLowerCase().includes(q));
    const n = matches.length, end = Math.min(at + limit, n);
    const links = matches.slice(at, end).map(l => [l.url, label(l), label(l)]);
    const range = n ? (at + 1) + "–" + end + " of " + n : "No matches";
    check(frame.text === text && frame.range === range && frame.actions === !!q &&
          frame.first === frame.prev && frame.prev === (at === 0) && frame.last === frame.next &&
          frame.next === (end === n) && frame.more === (end === n) &&
          JSON.stringify(frame.links) === JSON.stringify(links), "Wrong page for " + text + " at " + at);
    return n;
  }
  window.finishSearch = () => {
    check(frames.length === query.length + 1 && frames.every(f => f.focused), "Lost input or focus");
    const counts = frames.map((f, i) => verify(f, query.slice(0, i)));
    check(counts[0] === size && counts.at(-1) === 1, "Expected a unique final result");
    return {open_ms, input_ms, result_counts:counts.slice(1), target:stars[4827].url};
  };
  window.checkChanges = () => {
    button.click();
    const input = get("filterFolder");
    const change = text => {
      input.focus();
      input.value = text;
      input.dispatchEvent(new Event("input", {bubbles:true}));
      check(document.activeElement === input && !panel.querySelector("[data-fake]"), "Focus or escaping");
      return verify(capture(), text);
    };
    // The first page stays unchanged while the total and later pages change.
    check(change("North") < size, "Expected a smaller subset");
    get("nextFolder").click();
    verify(capture(), "North", batch);
    change("Nor");
    get("moreFolder").click();
    verify(capture(), "Nor", 0, batch * 2);
    change("North / ARCHIVE");
    change("report 482");
    change("report 4");
    change("");
    change("entry=3187&");
    change("résumé");
    change("Guide 4411");
    check(!change("no-such-bookmark"), "Expected no matches");
  };
}"""


def sample(page, diagnostic):
    show_initial_tab(page)
    page.evaluate(FIXTURE, dict(size=SIZE, batch=BATCH, query=QUERY))
    page.keyboard.type(QUERY)
    row = page.evaluate("finishSearch()")
    target = row.pop("target")
    if commands(page):
        raise RuntimeError("Unexpected command before Enter")
    page.keyboard.press("Enter")
    if commands(page) != [dict(cmd="go", url=target)] or page.locator("#panel").is_visible():
        raise RuntimeError("Enter did not open the exact match")
    if diagnostic:
        page.evaluate("checkChanges()")
        page.keyboard.press("Enter")
        if commands(page) or not page.evaluate("document.activeElement.id === 'filterFolder'"):
            raise RuntimeError("Enter on an empty list changed focus or opened a page")
    row["search_ms"] = sum(row["input_ms"])
    row["combined_ms"] = row["open_ms"] + row["search_ms"]
    if not 0 < row["combined_ms"] < math.inf or min(row["open_ms"], *row["input_ms"]) < 0:
        raise RuntimeError("Invalid timing")
    return row


def compare(browser, host, pages, pairs):
    warmup, samples, summary = [], [], {}
    for pair in range(pairs + 1):
        for variant in (pages if pair % 2 else reversed(pages)):
            with offline(browser, pages[variant], host) as page:
                values = sample(page, pair == 0)
            (samples if pair else warmup).append(dict(pair=pair, variant=variant, **values))
    if pairs:
        for variant in pages:
            summary[variant] = {}
            for metric in METRICS:
                times = [s[metric] for s in samples if s["variant"] == variant]
                summary[variant][metric] = dict(median=median(times), min=min(times), max=max(times))
        print(host, summary, flush=True)
    return dict(warmup=warmup, samples=samples, summary=summary)


def main():
    cli = argparse.ArgumentParser(description=__doc__, epilog=METHOD)
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--pairs", type=int, default=6, help="Even number of measured pairs per engine")
    mode.add_argument("--check", action="store_true", help="Only validate both warm-up variants")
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
    report = dict(revision=revision, baseline=BASELINE, candidate="workspace", size=SIZE, batch=BATCH,
                  query=QUERY, pairs=args.pairs, warmup_pairs=1, viewport=VIEWPORT, metric=METHOD,
                  excludes=EXCLUDES, playwright=version("playwright"), engines={},
                  fixture_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    flags = ["--disable-background-networking", "--disable-component-update", "--disable-sync",
             "--no-proxy-server", "--host-resolver-rules=MAP * ~NOTFOUND"]
    with sync_playwright() as p:
        for engine, host in ((p.chromium, "windows"), (p.webkit, "linux")):
            pages = {key: document(html, host) for key, html in source.items()}
            browser = engine.launch(headless=True, args=flags if engine == p.chromium else [])
            try:
                results = compare(browser, host, pages, 0 if args.check else args.pairs)
                report["engines"][engine.name] = dict(
                    host=host, version=browser.version, **results,
                    html_sha256={k: hashlib.sha256(v.encode()).hexdigest() for k, v in pages.items()})
                print(engine.name, browser.version, host, "passed", flush=True)
            finally:
                browser.close()
    if args.output:
        args.output.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
