"""Compare first and repeated address suggestion cycles in offline Luma shells."""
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

from bookmark_folder import VIEWPORT, document, offline
from bookmarks import ROOT, shell
from downloads import commands, deliver
from omnibox import expected_rows


# Last source commit of the 0.32.0 release, before benchmark reports.
BASELINE = "efcbafb060a2fc2c8a487ee0d8a55dc42f246fce"
SIZES = (0, 100, 5000)
QUERIES = ("Notes 12", "Visit 399", "NoMatch42")
CYCLES = (QUERIES[0],) + QUERIES * 2
ADDRESS = dict(kind="action", cmd="address")
METRICS = ("first_open_ms", "first_cycle_ms", "repeat_open_ms", "repeat_same_ms", "repeat_ms")
METHOD = (
    "One fresh offline shell per sample. Select the address, type each query with Playwright and "
    "dismiss with Escape. Time trusted input and Escape events from capture through synchronous "
    "popup layout, excluding setup, address selection, text insertion, validation, paint, native "
    "work and intervals between events. Individual intervals can round to zero. First open is "
    "the first character, first cycle includes all characters and Escape. Repeat open sums the "
    "six later first characters, repeat same averages the two repeats of the first query and "
    "repeat sums all six later cycles. One warm-up pair per size precedes alternating pairs."
)


def workload(size):
    stars = [dict(title=f'Notes {i} <b> & "saved"', url=f"https://saved.invalid/doc/{i}?a=1&b=2",
                  time=1700000000-i) for i in range(size)]
    history = [dict(title=f"Visit {i} · Notes {i}", url=f"https://view.invalid/item/{i}",
                    time=1700000000-i) for i in range(400)]
    if stars:
        stars[1]["url"] = stars[2]["url"] = history[1]["url"]
    data = dict(history=history, stars=stars, pins=[], theme="system", engine="Google",
                show_bar=False, show_pins=True, startup="new", locale="en", site_zoom={})
    tab = dict(id=1, title="New tab", url="", busy=False, sleeping=False, pinned=False, mute=False, icon="")
    packets = [dict(kind="locale", locale="en", labels={}), dict(kind="library", revision=1, data=data),
               dict(kind="state", tabs=[tab], active=1, home=True, back=False, forward=False,
                    max=False, full=False, recovery=0, zoom=100, reopen=False, revision=1)]
    expected = {q[:i]: expected_rows(data, q[:i]) for q in QUERIES for i in range(1, len(q)+1)}
    assert [len(expected[q]) for q in QUERIES] == [6, 1, 0]
    return dict(packets=json.dumps(packets, separators=(",", ":")), expected=expected, cycles=CYCLES)


WATCH = """async ({packets, expected, cycles}) => {
  const check = (ok, message) => { if (!ok) throw Error(message); };
  check(sent.filter(m => m.cmd === "ready").length === 1, "Missing ready");
  for (const packet of JSON.parse(packets)) deliver(packet);
  await document.fonts.ready;
  await new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done)));
  const field = document.querySelector("#address"), pop = document.querySelector("#panel");
  const anchor = document.querySelector("#omni").getBoundingClientRect();
  check(!document.hidden && field.offsetWidth && pop.hidden && field.oninput, "Shell not ready");
  let start, current = [], results = [];
  function begin() { start = performance.now(); }
  field.addEventListener("input", begin, true);
  field.addEventListener("input", e => {
    const box = pop.getBoundingClientRect();
    const ms = performance.now() - start;
    if (results.length === cycles.length) return;
    const query = cycles[results.length].slice(0, current.length + 1);
    current.push(ms);
    check(e.isTrusted && field.value === query && document.activeElement === field, "Input " + query);
    check(!pop.hidden && box.width && box.height && box.left >= 0 && box.right <= innerWidth &&
          box.top >= anchor.bottom && box.bottom <= innerHeight && Math.abs(box.left - anchor.left) < 1 &&
          Math.abs(box.width - anchor.width) < 1, "Popup bounds " + query);
    const rows = [...pop.querySelectorAll("[data-go]")], links = expected[query];
    check(rows.length === links.length + 1 && !pop.querySelector(".chosen") &&
          rows[0].hasAttribute("data-query") && rows[0].dataset.go === query &&
          rows[0].querySelector(".ellipsis").textContent === query + " — Google",
          "Wrong query or count " + query);
    for (const [i, row] of rows.entries()) {
      const rect = row.getBoundingClientRect();
      const hit = document.elementFromPoint(rect.left + rect.width/2, rect.top + rect.height/2);
      check(rect.width && rect.height && rect.left >= box.left && rect.right <= box.right &&
            rect.top >= box.top && rect.bottom <= box.bottom && row.contains(hit), "Hidden " + query);
      if (!i) continue;
      const [url, title] = links[i-1];
      check(row.dataset.go === url && row.querySelector("small").textContent === url &&
            row.querySelector(".ellipsis").textContent === title + url, "Stale link " + query);
    }
  });
  document.addEventListener("keydown", e => { if (e.key === "Escape") begin(); }, true);
  document.addEventListener("keydown", e => {
    if (e.key !== "Escape") return;
    const height = pop.offsetHeight, ms = performance.now() - start;
    const query = cycles[results.length];
    check(e.isTrusted && !height && pop.hidden && !pop.firstChild &&
          document.activeElement === field && field.value === query &&
          current.length === query.length, "Failed dismissal " + query);
    results.push({inputs:current, escape:ms});
    current = [];
  });
  window.cycleTimes = results;
}"""


def keyboard_check(page, fixture):
    # Post-timing only. Replace a selected link with a different URL under the same query.
    assert page.evaluate("""() => typeof suggestionPool === "undefined" ||
        suggestionPool.every(button => !button.isConnected && !button.hasAttribute("data-go") &&
            !button.suggestionState && !button.querySelector(".ellipsis").textContent)""")
    deliver(page, ADDRESS)
    page.keyboard.type(QUERIES[1])
    chosen = page.locator("#panel .chosen")
    page.keyboard.press("ArrowDown")
    assert chosen.get_attribute("data-go") == QUERIES[1]
    page.keyboard.press("ArrowDown")
    old = fixture["expected"][QUERIES[1]][0][0]
    assert chosen.get_attribute("data-go") == old
    packet = json.loads(fixture["packets"])[1]
    target = "https://replacement.invalid/new?lang=en&x=2"
    packet["revision"] = 2
    packet["data"].update(stars=[], history=[dict(title="Visit 399 changed", url=target, time=1)])
    deliver(page, packet)
    assert chosen.count() == 0 and old not in page.locator("#panel").inner_html()
    page.keyboard.press("ArrowDown")
    page.keyboard.press("ArrowDown")
    assert chosen.get_attribute("data-go") == target and "changed" in chosen.text_content()
    page.keyboard.press("Enter")
    assert commands(page) == [dict(cmd="go", url=target)]


def sample(page, fixture, check):
    page.evaluate(WATCH, fixture)
    for query in CYCLES:
        deliver(page, ADDRESS)
        page.keyboard.type(query)
        page.keyboard.press("Escape")
    rows = page.evaluate("cycleTimes")
    assert len(rows) == len(CYCLES) and commands(page) == []
    if check:
        keyboard_check(page, fixture)
    cycles = [[*row["inputs"], row["escape"]] for row in rows]
    if not all(math.isfinite(t) and t >= 0 for cycle in cycles for t in cycle):
        raise RuntimeError("Invalid event timing")
    totals = list(map(sum, cycles))
    same = [t for q, t in zip(CYCLES[1:], totals[1:]) if q == CYCLES[0]]
    return dict(events_ms=cycles, first_open_ms=cycles[0][0], first_cycle_ms=totals[0],
                repeat_open_ms=sum(c[0] for c in cycles[1:]), repeat_same_ms=sum(same)/len(same),
                repeat_ms=sum(totals[1:]))


def compare(browser, host, pages, fixture, pairs):
    warmup, samples, summary = [], [], {}
    for pair in range(pairs + 1):
        for variant in (pages if pair % 2 else reversed(pages)):
            with offline(browser, pages[variant], host) as page:
                result = sample(page, fixture, check=not pair)
            (samples if pair else warmup).append(dict(pair=pair, variant=variant, **result))
    if pairs:
        for variant in pages:
            summary[variant] = {}
            for metric in METRICS:
                values = [s[metric] for s in samples if s["variant"] == variant]
                summary[variant][metric] = dict(median=median(values), min=min(values), max=max(values))
    return dict(warmup=warmup, samples=samples, summary=summary)


def main():
    cli = argparse.ArgumentParser(description=__doc__, epilog=METHOD)
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--pairs", type=int, default=6)
    mode.add_argument("--check", action="store_true", help="Only run the validation pair")
    cli.add_argument("--output", type=Path)
    args = cli.parse_args()
    if args.pairs < 2 or args.pairs % 2 or (args.check and args.output):
        cli.error("Use --check alone or an even --pairs count of at least 2")
    if os.name == "nt":
        psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    os.environ["GIT_NO_LAZY_FETCH"] = "1"
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True,
                                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).strip()
    sources = {"baseline": shell(BASELINE), "candidate": shell(None)}
    fixtures = {size: workload(size) for size in SIZES}
    report = dict(baseline=BASELINE, candidate="workspace", revision=revision, pairs=args.pairs, warmup_pairs=1,
                  viewport=VIEWPORT, history=400, cycles=CYCLES, method=METHOD, engines={},
                  playwright=version("playwright"), fixture_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    flags = ["--disable-background-networking", "--disable-component-update", "--disable-sync",
             "--no-proxy-server", "--host-resolver-rules=MAP * ~NOTFOUND"]
    with sync_playwright() as p:
        for engine, host in ((p.chromium, "windows"), (p.webkit, "linux")):
            pages = {k: document(v, host) for k, v in sources.items()}
            browser = engine.launch(headless=True, args=flags if engine == p.chromium else [])
            try:
                scenarios = {}
                for size, fixture in fixtures.items():
                    scenario = compare(browser, host, pages, fixture, 0 if args.check else args.pairs)
                    scenarios[size] = scenario
                    print(engine.name, size, scenario["summary"] or "passed", flush=True)
                report["engines"][engine.name] = dict(
                    version=browser.version, host=host, scenarios=scenarios,
                    html_sha256={k: hashlib.sha256(v.encode()).hexdigest() for k, v in pages.items()})
            finally:
                browser.close()
    if args.output:
        args.output.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
