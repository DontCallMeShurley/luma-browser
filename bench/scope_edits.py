"""Compare trusted typing and Backspace in Luma's offline @bookmarks and @history searches."""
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

from bookmark_folder import SIZE, VIEWPORT, document, offline
from bookmarks import ROOT, shell
from downloads import commands


BASELINE = "f74faafa6edc10d22973b1890cd968fb52d4952b"
SIZES = dict(bookmarks=SIZE, history=400)
QUERY = "finishes"
KEYS = [*QUERY] + ["Backspace"] * len(QUERY)
METRICS = ("type_ms", "erase_ms", "combined_ms")
METHOD = (
    "Type the address scope first. Sum trusted input intervals from capture through synchronous "
    "results layout for typing and erasing the query. Individual keys may round to zero. "
    "Each sample uses a fresh offline context with both lists. Alternate order after one warm-up "
    "pair per scope and engine. result_counts are full fixture matches. Check the first six "
    "in order and Show all matches on every edit."
)
EXCLUDES = (
    "Startup, library delivery, prefix, keydown and text insertion before input, gaps between "
    "keys, Playwright round trips, validation, Enter, native work, navigation and paint."
)

FIXTURE = """async ({scope, sizes, query, measure}) => {
  const check = (ok, why) => { if (!ok) throw Error(why); };
  const field = $("#address"), prefix = "@" + scope + " ";
  function links(n, saved) {
    const host = saved ? "saved-" : "visited-";
    const rows = Array.from({length:n}, (_, i) => ({
      title:'Reference ' + i + ' & "notes"', url:'https://' + host + i%20 + '.invalid/item/' + i + '?a=1&b=2',
      time:1700000000 - i, ...(saved ? {group:"bookmark_bar", folders:["Reading", "Topic " + i%48]} : {})
    }));
    ["File storage", "Field notes", "Fine art", "Finding ideas", "Final plan", "Finance blog",
     "Finite sets", "Finishing touches", "Finish line", "Finishers", "Finishes"]
      .forEach((word,i) => {
        const row = rows[Math.floor((n-1)*i/10)];
        if (i === 8) row.url = "https://" + host + "sport.invalid/finish-line";
        else if (saved && i === 10) row.folders.push(word);
        else row.title = word + " <b data-fake>guide</b>";
      });
    return rows;
  }
  const stars = links(sizes.bookmarks, true), visits = links(sizes.history, false);
  const rows = structuredClone(scope === "bookmarks" ? stars : visits);
  deliver({kind:"library", revision:1, historyRevision:1, data:{stars, history:visits, pins:[],
    engine:"Google", theme:"system", locale:"en", show_bar:false, show_pins:false, site_zoom:{}}});
  deliver({kind:"state", revision:1, active:1, home:true, zoom:100,
    tabs:[{id:1, title:"New tab", url:"", busy:false, sleeping:false, pinned:false, mute:false, icon:""}]});
  await document.fonts.ready;
  await new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done)));
  check(!document.hidden && field.offsetWidth && !field.value && $("#panel").hidden, "Shell not idle");
  field.focus();

  const frames = [], input_ms = [], listeners = new AbortController();
  window.startEdits = () => {
    check(field.value === prefix && $("#scopeResults").offsetHeight, "Missing initial results");
    let start;
    const signal = listeners.signal;
    if (measure) field.addEventListener("input", () => { start = performance.now(); }, {capture:true, signal});
    field.addEventListener("input", e => {
      const box = $("#scopeResults"), height = box.offsetHeight;
      if (measure) input_ms.push(performance.now() - start);
      check(e.isTrusted && height && box.dataset.scope === scope && !$("#panel").hidden &&
            field === document.activeElement && !$("#scopeEmpty, [data-fake], #scopeResults .chosen"),
            "Invalid event, scope, layout, focus or selection");
      frames.push({raw:field.value, more:!!$("#scopeMore"),
        links:[...box.querySelectorAll("[data-go]")].map(r => [r.dataset.go,
          r.querySelector(".ellipsis").firstChild.textContent, r.querySelector("small").textContent])});
    }, {signal});
  };
  window.finishEdits = () => {
    listeners.abort();
    const path = r => r.folders ? ["Bookmarks bar", ...r.folders].join(" / ") : "";
    const result_counts = frames.map((f,i) => {
      const n = i + 1, term = query.slice(0, n <= query.length ? n : 2*query.length - n);
      const hits = rows.filter(r => [r.title, r.url, path(r)].join(" ").toLowerCase().includes(term));
      const expected = hits.slice(0,6).map(r => [r.url, r.title, (r.folders ? path(r) + " · " : "") + r.url]);
      check(f.raw === prefix + term && f.more === (hits.length > 6) &&
            JSON.stringify(f.links) === JSON.stringify(expected), "Wrong matches for " + f.raw);
      return hits.length;
    });
    const counts = [rows.length, rows.length, 11, 9, 5, 4, 4, 2, 1];
    check(result_counts.join() === [...counts.slice(1), ...counts.slice(0,-1).reverse()].join(),
          "Unexpected workload " + result_counts);
    return {input_ms, result_counts, target:rows.at(-1).url};
  };
}"""


def sample(page, scope, measure):
    page.evaluate(FIXTURE, dict(scope=scope, sizes=SIZES, query=QUERY, measure=measure))
    page.keyboard.type(f"@{scope} ")
    page.evaluate("startEdits()")
    for key in KEYS:
        page.keyboard.press(key)
    row = page.evaluate("finishEdits()")
    if measure:
        times = row["input_ms"]
        if len(times) != len(KEYS) or min(times) < 0 or not 0 < sum(times) < math.inf:
            raise RuntimeError("Invalid input timings")
        row.update(type_ms=sum(times[:len(QUERY)]), erase_ms=sum(times[len(QUERY):]), combined_ms=sum(times))
    page.locator("#address").fill(f"@{scope} {QUERY}")
    if commands(page):
        raise RuntimeError("Unexpected host command while editing")
    page.keyboard.press("Enter")
    if commands(page) != [dict(cmd="go", url=row.pop("target"))] or page.locator("#panel").is_visible():
        raise RuntimeError("Enter did not open the unique final result")
    return row


def compare(browser, host, pages, scope, pairs):
    warmup, samples, summary = [], [], {}
    for pair in range(pairs + 1):
        for variant in (pages if pair % 2 else reversed(pages)):
            with offline(browser, pages[variant], host) as page:
                row = sample(page, scope, bool(pairs))
            (samples if pair else warmup).append(dict(pair=pair, variant=variant, **row))
    if pairs:
        for variant in pages:
            summary[variant] = {}
            for metric in METRICS:
                times = [s[metric] for s in samples if s["variant"] == variant]
                summary[variant][metric] = dict(median=median(times), min=min(times), max=max(times))
        print(host, scope, summary, flush=True)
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
    sources = {"baseline": shell(BASELINE), "candidate": shell(None)}
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True,
                                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).strip()
    report = dict(revision=revision, baseline=BASELINE, candidate="workspace", sizes=SIZES, query=QUERY,
                  keys=KEYS, pairs=args.pairs, warmup_pairs=1, viewport=VIEWPORT, metric=METHOD,
                  excludes=EXCLUDES, playwright=version("playwright"), engines={},
                  fixture_sha256=sha256(Path(__file__).read_bytes()).hexdigest())
    flags = ["--disable-background-networking", "--disable-component-update", "--disable-sync",
             "--no-proxy-server", "--host-resolver-rules=MAP * ~NOTFOUND"]
    with sync_playwright() as p:
        for engine, host in ((p.chromium, "windows"), (p.webkit, "linux")):
            pages = {key: document(html, host) for key, html in sources.items()}
            browser = engine.launch(headless=True, args=flags if engine == p.chromium else [])
            try:
                cases = {s: compare(browser, host, pages, s, 0 if args.check else args.pairs) for s in SIZES}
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
