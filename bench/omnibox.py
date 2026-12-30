"""Compare address-bar suggestion layout in Luma 0.30.0 and the workspace, offline."""
import argparse
import hashlib
import importlib.metadata
import json
import math
import os
from pathlib import Path
from statistics import median
import subprocess

import psutil
from playwright.sync_api import sync_playwright

from bookmarks import ROOT, shell
from tabs import BRIDGE


BASELINE = "89d355debbb5b1e31622f54b3f9f548d300eb855"
VIEWPORT = {"width": 1280, "height": 900}
QUERIES = {"early": "Reading 1", "late": "Visit 399", "absent": "NoMatch42"}
METRICS = [f"{name}_ms" for name in QUERIES] + ["total_ms"]
METHOD = (
    "Each query starts on a fresh page in its own offline context, with no previous input. "
    "Playwright types one character at a time. The page clock measures input event capture "
    "through the synchronous suggestion handler and a forced panel layout. Each case sums "
    "nine intervals. Each total sums all three cases for that variant in that pair. "
    "Individual intervals can round to zero at the engine's timer resolution."
)
EXCLUDES = (
    "Startup and library delivery, keyboard handling before input, time between inputs, "
    "result checks, Playwright round trips, native IPC and paint."
)


def expected_rows(library, text):
    # Independent reference order, first matching entry for each distinct URL.
    matches = {}
    for link in library["stars"] + library["history"]:
        if text.strip().lower() in (link["title"] + " " + link["url"]).lower():
            matches.setdefault(link["url"], link["title"])
            if len(matches) == 6:
                break
    return list(matches.items())


def workload():
    stars = [dict(title=f"Reading {i} & notes", url=f"https://saved-{i % 30}.example/page/{i}",
                  time=1700000000 - i) for i in range(5000)]
    history = [dict(title=f"Visit {i}", url=f"https://visit-{i % 20}.example/{i}",
                    time=1700000000 - i) for i in range(400)]
    # Exercise duplicate suppression inside bookmarks and across both sources.
    stars[2]["url"] = stars[10]["url"] = stars[1]["url"]
    stars[-1].update(title="Visit 39 guide", url=history[39]["url"])
    library = dict(history=history, stars=stars, pins=[], theme="system", engine="Google",
                   show_bar=False, show_pins=True, save_passwords=False, startup="new",
                   accent="", languages=[], locale="en", site_zoom={})
    tab = dict(id=1, title="New tab", url="", busy=False, sleeping=False,
               pinned=False, mute=False, icon="")
    packets = [
        dict(kind="locale", locale="en", labels={}),
        dict(kind="library", revision=1, data=library),
        dict(kind="state", tabs=[tab], active=1, home=True, back=False, forward=False, max=False,
             full=False, recovery=0, zoom=100, reopen=False),
        dict(kind="action", cmd="address"),
    ]
    expected = {k: [expected_rows(library, query[:n]) for n in range(1, len(query) + 1)]
                for k, query in QUERIES.items()}
    if (any(len(rows) != 6 for rows in expected["early"]) or expected["absent"][-1] or
            expected["late"][-1] != [(history[-1]["url"], history[-1]["title"])]):
        raise RuntimeError("Unexpected suggestion workload")
    return json.dumps(packets, separators=(",", ":")), expected


# Event capture precedes the shell's oninput. Register the second listener
# after oninput so layout is forced before any asynchronous work or assertions.
PREPARE = """async ({host, packets, query, expected}) => {
  const check = (ok, why) => { if (!ok) throw Error(why); };
  const field = document.getElementById("address"), panel = document.getElementById("panel");
  check(window.sent.filter(m => m.cmd === "ready").length === 1, "Missing shell handshake");
  for (const packet of JSON.parse(packets)) window.deliver(packet);
  await document.fonts.ready;
  await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
  check(document.documentElement.dataset.platform === host && !document.hidden && field.offsetWidth &&
        document.activeElement === field && !field.value && panel.hidden && field.oninput,
        "Address field not ready");
  const times = [];
  let start;
  field.addEventListener("input", () => { start = performance.now(); }, true);
  field.addEventListener("input", () => {
    const bounds = panel.getBoundingClientRect();
    const elapsed = performance.now() - start;
    const n = times.length, prefix = query.slice(0, n + 1), matches = expected[n];
    times.push(elapsed);
    check(field.value === prefix && document.activeElement === field && matches, "Wrong input " + prefix);
    check(!panel.hidden && bounds.width && bounds.height && bounds.top >= 0 && bounds.left >= 0 &&
          bounds.bottom <= innerHeight && bounds.right <= innerWidth, "Clipped popup " + prefix);
    const rows = [...panel.querySelectorAll("[data-go]")];
    check(rows.length === matches.length + 1 && rows[0].dataset.go === prefix, "Wrong row count or search");
    const seen = new Set();
    for (const [i, row] of rows.entries()) {
      const r = row.getBoundingClientRect();
      const hit = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
      check(r.width && r.height && r.left >= bounds.left && r.right <= bounds.right &&
            r.top >= bounds.top && r.bottom <= bounds.bottom && row.contains(hit), "Hidden result " + prefix);
      if (!i) continue;
      const [url, title] = matches[i - 1];
      check(!seen.has(url) && row.dataset.go === url && row.querySelector("small")?.textContent === url &&
            row.textContent.includes(title), "Wrong suggestion " + i + " for " + prefix);
      seen.add(url);
    }
  });
  window.omniboxResults = () => {
    check(times.length === query.length, "Unexpected input count");
    check(window.sent.every(m => m.cmd === "panel" || m.cmd === "ready"), "Unexpected host command");
    return times;
  };
}"""


def sample(browser, host, html, packets, query, expected):
    errors = []
    context = browser.new_context(viewport=VIEWPORT, locale="en-US", color_scheme="light",
                                  device_scale_factor=1, offline=True, service_workers="block",
                                  accept_downloads=False)
    try:
        context.route("**/*", lambda route: route.abort())
        page = context.new_page()
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        page.on("request", lambda _: errors.append("Unexpected network request"))
        page.evaluate("host => window.engine = host", host)
        page.set_content(html.replace("<script>", "<script>" + BRIDGE, 1), wait_until="load")
        page.evaluate(PREPARE, dict(host=host, packets=packets, query=query, expected=expected))
        page.keyboard.type(query)
        times = page.evaluate("() => window.omniboxResults()")
        if errors:
            raise RuntimeError(errors)
        if not all(math.isfinite(v) and v >= 0 for v in times) or sum(times) <= 0:
            raise RuntimeError(f"Invalid input timings for {query}")
        return [round(v, 3) for v in times]
    finally:
        context.close()


def compare(browser, host, pages, packets, expected, pairs):
    warmup, samples = [], []
    for pair in range(pairs + 1):
        for variant in (pages if pair % 2 else reversed(pages)):
            times = {name: sample(browser, host, pages[variant], packets, query, expected[name])
                     for name, query in QUERIES.items()}
            totals = {f"{name}_ms": round(sum(values), 3) for name, values in times.items()}
            totals["total_ms"] = round(sum(totals.values()), 3)
            row = dict(pair=pair, variant=variant, inputs_ms=times, **totals)
            (samples if pair else warmup).append(row)
            if pairs:
                print(pair or "warm-up", variant, totals, flush=True)
    summary = {}
    if pairs:
        for variant in pages:
            summary[variant] = {}
            for metric in METRICS:
                values = [r[metric] for r in samples if r["variant"] == variant]
                summary[variant][metric] = dict(median=median(values), min=min(values), max=max(values))
        print(summary, flush=True)
    return dict(warmup=warmup, samples=samples, summary=summary)


def main():
    cli = argparse.ArgumentParser(description=__doc__, epilog=METHOD)
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--pairs", type=int, default=6, help="Even number of measured pairs per engine")
    mode.add_argument("--check", action="store_true", help="One validation pair without output timings")
    cli.add_argument("--output", type=Path, help="Write raw samples and summaries")
    args = cli.parse_args()
    if args.check and args.output:
        cli.error("--check does not write results")
    if args.pairs < 2 or args.pairs % 2:
        cli.error("Use an even number of measured pairs of at least 2")
    if os.name == "nt":
        psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    os.environ["GIT_NO_LAZY_FETCH"] = "1"
    source = {"baseline": shell(BASELINE), "candidate": shell(None)}
    packets, expected = workload()
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True,
                                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).strip()
    report = dict(baseline=BASELINE, candidate="workspace", revision=revision, viewport=VIEWPORT, pairs=args.pairs,
                  warmup_pairs=1, bookmarks=5000, history=400, queries=QUERIES, inputs_per_case=9,
                  expected_counts={k: list(map(len, rows)) for k, rows in expected.items()},
                  playwright=importlib.metadata.version("playwright"), engines={},
                  method=METHOD, excludes=EXCLUDES, payload_sha256=hashlib.sha256(packets.encode()).hexdigest(),
                  fixture_sha256=hashlib.sha256(Path(__file__).read_text(encoding="utf-8").encode()).hexdigest())
    flags = ["--disable-background-networking", "--disable-component-update", "--disable-sync",
             "--no-proxy-server", "--host-resolver-rules=MAP * ~NOTFOUND"]
    with sync_playwright() as p:
        for engine, host in ((p.chromium, "windows"), (p.webkit, "linux")):
            pages = {k: v.replace('const platform = "windows";', f'const platform = "{host}";')
                     for k, v in source.items()}
            hashes = {k: hashlib.sha256(v.encode()).hexdigest() for k, v in pages.items()}
            browser = engine.launch(headless=True, args=flags if engine == p.chromium else [])
            try:
                print(engine.name, browser.version, host, flush=True)
                results = compare(browser, host, pages, packets, expected, 0 if args.check else args.pairs)
                report["engines"][engine.name] = dict(
                    version=browser.version, host=host, html_sha256=hashes, **results)
            finally:
                browser.close()
    if args.output:
        args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
