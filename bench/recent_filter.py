"""Compare keyboard filtering of 30 recently closed links in offline Luma shells."""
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
from downloads import commands, deliver
from recent_tabs import LIBRARY, STATE


BASELINE = "89d355debbb5b1e31622f54b3f9f548d300eb855"
QUERY = "release-2026"
METHOD = (
    "Fresh offline context, 30 URLs. Type the query then erase it with individual Backspaces. "
    "Time each trusted input event from capture through synchronous results layout. combined_ms "
    "sums type_ms and erase_ms. Individual events can round to zero. Excludes panel opening, "
    "initial reply, keydown and text insertion, gaps between keys, validation, paint and native work. "
    "One warm-up pair per case is excluded, then variant order alternates within the same browser."
)


def addresses(long):
    topics = ("Reviews", "Release-2025", "Maps", "Related", "Releases", "Agenda", "Report")
    path = "".join(f"Section-{i}/Volume-{i // 8}/" for i in range(64)) if long else ""
    urls = [f"https://docs-{i % 5}.invalid/{path}{topics[i % len(topics)]}/notes-{i}?lang=en&v=2"
            for i in range(29)]
    urls[12] = urls[1]
    return urls + [f"https://news.invalid/{path}Release-2026/notes"]


WATCH = """({urls,query}) => {
  const field = $("#recentFilter"), rows = $("#recentRows"), times = [];
  const prefixes = Array.from({length:query.length+1}, (_,i) => query.slice(0,i));
  const hits = prefixes.map(text => urls.flatMap((url,i) => url.toLowerCase().includes(text) ? [i] : []));
  function check(n) {
    const text = prefixes[n], expected = hits[n];
    const visible = [...rows.children].filter(row => row.offsetHeight > 0);
    if (field.value !== text || field !== document.activeElement || !expected.length ||
        visible.length !== expected.length || visible.some((row,j) =>
          +row.dataset.recentIndex !== expected[j] || row.title !== urls[expected[j]]))
      throw Error("Incorrect filtered rows, order or focus for " + text);
  }
  check(0);
  let start;
  field.addEventListener("input", () => { start = performance.now(); }, true);
  field.addEventListener("input", e => {
    const height = rows.offsetHeight;
    const ms = performance.now() - start;
    if (!e.isTrusted || !height) throw Error("Missing keyboard event or layout");
    times.push(ms);
    check(times.length <= query.length ? times.length : 2 * query.length - times.length);
  });
  window.recentTimes = times;
}"""


def sample(page, urls):
    deliver(page, LIBRARY, STATE)
    page.evaluate("() => new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done)))")
    deliver(page, dict(kind="action", cmd="recentTabs"))
    request, = commands(page)
    assert request["cmd"] == "recentTabs"
    deliver(page, dict(kind="recentTabs", revision=31, requestId=request["requestId"], urls=urls))
    page.evaluate(WATCH, dict(urls=urls, query=QUERY))
    page.keyboard.type(QUERY)
    for _ in QUERY:
        page.keyboard.press("Backspace")
    times = page.evaluate("recentTimes")
    if len(times) != 2 * len(QUERY) or not all(0 <= t < float("inf") for t in times):
        raise RuntimeError("Invalid input timings")
    return dict(input_ms=times, type_ms=sum(times[:len(QUERY)]), erase_ms=sum(times[len(QUERY):]),
                combined_ms=sum(times))


def compare(browser, host, pages, urls, pairs):
    counts = [sum(QUERY[:i] in url.lower() for url in urls) for i in range(1, len(QUERY) + 1)]
    assert counts[-1] == 1 and QUERY in urls[-1].lower()
    warmup, samples, summary = [], [], {}
    for pair in range(pairs + 1):
        for variant in (pages if pair % 2 else reversed(pages)):
            with offline(browser, pages[variant], host) as page:
                result = sample(page, urls)
            (samples if pair else warmup).append(dict(pair=pair, variant=variant, **result))
    if pairs:
        for variant in pages:
            summary[variant] = {}
            for metric in ("type_ms", "erase_ms", "combined_ms"):
                values = [s[metric] for s in samples if s["variant"] == variant]
                summary[variant][metric] = dict(median=median(values), min=min(values), max=max(values))
    return dict(warmup=warmup, samples=samples, summary=summary, prefix_counts=counts,
                url_bytes=[len(url.encode()) for url in urls])


def main():
    cli = argparse.ArgumentParser(description=__doc__, epilog=METHOD)
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--pairs", type=int, default=6)
    mode.add_argument("--check", action="store_true", help="Run only the warm-up pair")
    cli.add_argument("--output", type=Path)
    args = cli.parse_args()
    if args.pairs < 2 or args.pairs % 2 or (args.check and args.output):
        cli.error("Use --check alone or an even --pairs count of at least 2")
    if os.name == "nt":
        psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    os.environ["GIT_NO_LAZY_FETCH"] = "1"
    sources = {"baseline": shell(BASELINE), "candidate": shell(None)}
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True,
                                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).strip()
    report = dict(revision=revision, baseline=BASELINE, candidate="workspace", size=30, query=QUERY,
                  pairs=args.pairs, warmup_pairs=1, viewport=VIEWPORT, metric=METHOD, engines={},
                  playwright=version("playwright"),
                  fixture_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    flags = ["--disable-background-networking", "--disable-component-update", "--disable-sync",
             "--no-proxy-server", "--host-resolver-rules=MAP * ~NOTFOUND"]
    with sync_playwright() as p:
        for engine, host in ((p.chromium, "windows"), (p.webkit, "linux")):
            pages = {key: document(html, host) for key, html in sources.items()}
            browser = engine.launch(headless=True, args=flags if engine == p.chromium else [])
            try:
                scenarios = {}
                for case in ("ordinary", "long"):
                    scenarios[case] = compare(browser, host, pages, addresses(case == "long"),
                                              0 if args.check else args.pairs)
                    print(engine.name, case, scenarios[case]["summary"], flush=True)
                report["engines"][engine.name] = dict(
                    host=host, version=browser.version, scenarios=scenarios,
                    html_sha256={k: hashlib.sha256(v.encode()).hexdigest() for k, v in pages.items()})
            finally:
                browser.close()
    if args.output:
        args.output.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
