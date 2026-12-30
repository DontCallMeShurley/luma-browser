"""Compare the offline bookmarks list in 1dc32f4 and the workspace in Playwright."""
import argparse
import hashlib
import importlib.metadata
import json
import math
import os
from pathlib import Path
from statistics import median

import psutil
from playwright.sync_api import sync_playwright

from bookmarks import shell

BASELINE = "1dc32f41f0f98e1dd78b5c912712e06d2ee9ec94"
VIEWPORT = {"width": 1280, "height": 900}
METRICS = ("open_ms", "search_ms", "clear_ms")
FIXTURE = """async ({size, paged, host}) => {
  const get = id => document.getElementById(id);
  const check = (ok, reason) => { if (!ok) throw Error(reason); };
  const idle = async () => {
    await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
    await new Promise(resolve => window.requestIdleCallback
      ? requestIdleCallback(resolve, {timeout: 1000}) : setTimeout(resolve, 0));
  };
  const closed = () => check(get("panel").hidden && !get("rows") && !get("filter") &&
    !get("moreBookmarks") && get("bookmarkbar").hidden, "Unexpected list or toolbar");
  const measure = fn => {
    const start = performance.now();
    fn();
    const height = get("rows").offsetHeight;
    const elapsed = performance.now() - start;
    check(height > 0 && !get("panel").hidden, "List not laid out synchronously");
    return elapsed;
  };
  const input = value => {
    const field = get("filter");
    field.value = value;
    field.dispatchEvent(new Event("input", {bubbles: true}));
  };
  const validate = async (expected, more) => {
    const count = more ? 80 : expected.length;
    check(get("rows").childElementCount === count, "Incorrect initial batch");
    await idle();
    const rows = [...document.querySelectorAll("#rows .row")];
    check(rows.length === count && rows.every((row, i) => row.dataset.go === expected[i].url),
          "Missing, reordered or deferred results");
    const button = get("moreBookmarks");
    check(!!(button && button.offsetHeight && !button.disabled) === more, "Show more state");
  };
  const reach = element => {
    element.scrollIntoView({block: "center"});
    element.focus();
    const r = element.getBoundingClientRect();
    const hit = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
    check(document.activeElement === element && hit && element.contains(hit), "Unreachable result");
  };
  // Exactly 81 matches span the library, including the first and last records.
  const hits = new Set(Array.from({length: 81}, (_, i) => Math.floor(i * (size - 1) / 80)));
  const stars = Array.from({length: size}, (_, i) => ({
    title: (hits.has(i) ? "Tagged " : "") + "Bookmark " + i,
    url: "https://site-" + i + ".invalid/page", time: i, folders: ["Folder " + (i % 25)]
  }));
  const matches = [...hits].map(i => stars[i]);
  check(document.documentElement.dataset.platform === host && !document.hidden, "Shell not visible");
  receive({kind: "library", data: {stars, pins: [], history: [], show_bar: false, show_pins: false,
           theme: "system", engine: "Google", locale: "en", site_zoom: {}, startup: "new"}});
  closed();
  await document.fonts.ready;
  await idle();
  closed();
  const open_ms = measure(() => action("stars"));
  await validate(stars, paged);
  check(document.activeElement === get("filter"), "Search field did not receive focus");
  const search_ms = measure(() => input("tAgGeD"));
  await validate(matches, paged);
  if (paged) {
    reach(get("moreBookmarks"));
    get("moreBookmarks").click();
    await validate(matches, false);
  }
  reach(get("rows").firstElementChild);
  reach(get("rows").lastElementChild);
  get("filter").focus();
  get("panel").scrollTop = 0;
  await idle();
  const clear_ms = measure(() => input(""));
  await validate(stars, paged);
  hide();
  closed();
  await idle();
  closed();
  return {open_ms, search_ms, clear_ms};
}"""


def sample(browser, html, host, size, variant):
    errors = []
    context = browser.new_context(viewport=VIEWPORT, device_scale_factor=1, locale="en-US",
                                  offline=True, service_workers="block", accept_downloads=False)
    try:
        context.route("**/*", lambda route: route.abort())
        page = context.new_page()
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        page.on("request", lambda _: errors.append("Unexpected network request"))
        page.set_content(html, wait_until="load")
        result = page.evaluate(FIXTURE, dict(size=size, paged=variant == "candidate", host=host))
        if errors or not all(math.isfinite(result[k]) and result[k] >= 0 for k in METRICS):
            raise RuntimeError(errors or result)
        return result
    finally:
        context.close()


def compare(browser, pages, host, size, pairs):
    samples = []
    for pair in range(pairs + 1):
        for variant in (pages if pair % 2 else reversed(pages)):
            values = sample(browser, pages[variant], host, size, variant)
            print(size, pair or "warm-up", variant, values, flush=True)
            if pair:
                samples.append(dict(pair=pair, variant=variant, **values))
    summary = {}
    for variant in pages:
        summary[variant] = {}
        for metric in METRICS:
            values = [s[metric] for s in samples if s["variant"] == variant]
            summary[variant][metric] = dict(median=median(values), min=min(values), max=max(values))
        print(size, variant, summary[variant], flush=True)
    return dict(size=size, summary=summary, samples=samples)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--pairs", type=int, default=6, help="Even number of measured pairs per size")
    cli.add_argument("--output", type=Path, help="Save summaries and raw samples as JSON")
    args = cli.parse_args()
    if args.pairs < 2 or args.pairs % 2:
        cli.error("Use an even number of pairs of at least 2")
    if os.name == "nt":
        psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    source = {"baseline": shell(BASELINE), "candidate": shell(None)}
    report = dict(baseline=BASELINE, candidate="workspace", viewport=VIEWPORT, pairs=args.pairs,
                  playwright=importlib.metadata.version("playwright"), warmup_pairs=1, engines={},
                  metric="Synchronous shell action through #rows layout, excluding paint and pagination",
                  search_hits=81, initial_rows={"baseline": "all", "candidate": 80})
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
                report["engines"][engine.name] = dict(
                    version=browser.version, host=host, html_sha256=hashes,
                    runs=[compare(browser, pages, host, n, args.pairs) for n in (2000, 5000)])
            finally:
                browser.close()
    if args.output:
        args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
