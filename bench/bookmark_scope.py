"""Compare @bookmarks address-bar searches over 5,000 saved links in two offline shells."""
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


BASELINE = "50588477341ad660883f5490f54761a859b3c417"
PREFIX, QUERY = "@bookmarks ", "finances"
METHOD = (
    "Fresh offline context per sample. Type the prefix first, then sum eight page-clock intervals "
    "from trusted input capture through synchronous suggestion handling and forced results layout. "
    "Individual inputs can round to zero. Alternate variant order and exclude pair zero."
)
EXCLUDES = (
    "Startup, library delivery, prefix typing, keydown and text insertion before input, gaps between "
    "events, Playwright round trips, paint, validation, Enter, native IPC and navigation."
)

FIXTURE = """async ({size, prefix, query}) => {
  const check = (ok, why) => { if (!ok) throw Error(why); };
  const get = id => document.getElementById(id), field = get("address");
  let stars = Array.from({length:size}, (_, i) => ({
    title:'Notes ' + i + ' & "plans"', url:'https://saved.invalid/item/' + i + '?a=1&b=2',
    group:["bookmark_bar", "other", "synced"][i % 3], folders:["Reading", "Folder " + i % 200]
  }));
  stars[3].title = "Field notes";
  stars[62].url = "https://files.invalid/notes";
  stars[89].title = "Fine art";
  stars[202].folders.push("Finding ideas");
  stars[311].url = "https://notes.invalid/finish";
  stars[403].title = "Final plan";
  stars[751].folders.push("Finalists");
  stars[1800].title = "Financial statements";
  stars[2764].url = "https://loans.invalid/financing";
  stars[4292].title = 'Finance <b data-fake>notes</b>';
  stars.at(-1).folders.push("Finances");
  const library = revision => deliver({kind:"library", revision, historyRevision:revision,
    data:{stars:structuredClone(stars), history:[], pins:[], engine:"Google", theme:"system",
      show_bar:false, show_pins:false, locale:"en", site_zoom:{}}});
  library(1);
  deliver({kind:"state", revision:1, active:1, home:true, zoom:100,
    tabs:[{id:1, title:"New tab", url:"", busy:false, sleeping:false, pinned:false, mute:false, icon:""}]});
  await document.fonts.ready;
  await new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done)));
  check(!document.hidden && field.offsetWidth && !field.value && get("panel").hidden, "Shell not idle");
  field.focus();

  const capture = () => {
    const box = get("scopeResults");
    check(box.dataset.scope === "bookmarks" && !box.querySelector("[data-fake]") &&
          document.activeElement === field && !get("panel").hidden, "Scope, escaping or focus");
    const rows = [...box.querySelectorAll("[data-go]")];
    return {raw:field.value, more:!!get("scopeMore"), empty:!!get("scopeEmpty"),
      marked:rows.findIndex(r => r.getAttribute("aria-selected") === "true"),
      links:rows.map(r => [r.dataset.go, r.querySelector(".ellipsis").firstChild.textContent,
                            r.querySelector("small").textContent])};
  };
  const english = {bookmark_bar:"Bookmarks bar", other:"Other bookmarks", synced:"Mobile bookmarks"};
  let roots = english;
  const path = l => [roots[l.group], ...l.folders].join(" / ");
  function verify(frame, term, marked = -1) {
    const hits = stars.filter(l => [l.title,l.url,path(l)].join(" ").toLowerCase().includes(term.toLowerCase()));
    const links = hits.slice(0,6).map(l => [l.url, l.title, path(l) + " · " + l.url]);
    check(frame.raw === prefix + term && frame.marked === marked && frame.more === (hits.length > 6) &&
          frame.empty === !hits.length && JSON.stringify(frame.links) === JSON.stringify(links),
          "Wrong suggestions for " + frame.raw);
    return hits.length;
  }
  const frames = [], input_ms = [], listeners = new AbortController();
  window.startScope = () => {
    check(field.value === prefix && get("scopeResults").offsetHeight, "Missing initial scope");
    let began;
    const signal = listeners.signal;
    field.addEventListener("input", () => { began = performance.now(); }, {capture:true, signal});
    field.addEventListener("input", e => {
      const height = get("scopeResults").offsetHeight;
      const elapsed = performance.now() - began;
      check(e.isTrusted && height > 0, "Missing trusted input or layout");
      input_ms.push(elapsed);
      frames.push(capture());
    }, {signal});
  };
  window.finishScope = () => {
    listeners.abort();
    check(frames.length === query.length, "Wrong number of typed inputs");
    const counts = frames.map((f,i) => verify(f, query.slice(0,i+1)));
    check(counts.join() === "5000,11,9,6,4,4,2,1", "Unexpected workload " + counts);
    return {input_ms, result_counts:counts, target:stars.at(-1).url};
  };
  window.checkScope = (term, selected) => verify(capture(), term, selected);
  window.replaceLibrary = () => {
    const old = get("scopeItem0");
    stars.pop();
    stars.unshift({title:"New entry", url:"https://new.invalid/", group:"other", folders:["Finances"]});
    library(2);
    verify(capture(), query);
    old.click();
  };
  window.changeLocale = (locale, term) => {
    roots = locale === "en" ? english :
      {bookmark_bar:"Barra de marcadores", other:"Otros marcadores", synced:"Marcadores móviles"};
    deliver({kind:"locale", locale, labels:{"Bookmarks bar":roots.bookmark_bar,
      "Other bookmarks":roots.other, "Mobile bookmarks":roots.synced}});
    verify(capture(), term);
  };
}"""


def sample(page, diagnostic):
    page.evaluate(FIXTURE, dict(size=SIZE, prefix=PREFIX, query=QUERY))
    keys = page.keyboard
    keys.type(PREFIX)
    page.evaluate("startScope()")
    keys.type(QUERY)
    row = page.evaluate("finishScope()")
    row["search_ms"] = sum(row["input_ms"])
    if not 0 < row["search_ms"] < math.inf or min(row["input_ms"]) < 0 or commands(page):
        raise RuntimeError("Invalid input timing or unexpected host command")
    keys.press("Enter")
    if commands(page) != [dict(cmd="go", url=row.pop("target"))] or page.locator("#panel").is_visible():
        raise RuntimeError("Enter did not open the unique final bookmark")
    if diagnostic:
        field = page.locator("#address")
        field.fill(PREFIX + QUERY)
        keys.press("ArrowDown")
        page.evaluate("checkScope('finances', 0)")
        for n in range(len(QUERY) - 1, 2, -1):
            keys.press("Backspace")
            page.evaluate("q => checkScope(q)", QUERY[:n])
        keys.type(QUERY[3:])
        keys.press("ArrowDown")
        page.evaluate("checkScope('finances', 0); replaceLibrary()")
        keys.press("Enter")
        if commands(page):
            raise RuntimeError("Removed or replacement bookmark activated after refresh")
        field.fill(PREFIX + "Mobile bookmarks")
        page.evaluate("checkScope('Mobile bookmarks')")
        keys.press("ArrowDown")
        page.evaluate("changeLocale('es', 'Mobile bookmarks')")
        keys.press("Enter")
        if commands(page):
            raise RuntimeError("Old locale still actionable")
        field.fill(PREFIX + "marcadores móviles")
        page.evaluate("""() => {
            checkScope("marcadores móviles");
            changeLocale("en", "marcadores móviles");
            changeLocale("es", "marcadores móviles");
        }""")
    return row


def compare(browser, host, pages, pairs):
    warmup, samples, summary = [], [], {}
    for pair in range(pairs + 1):
        for variant in (pages if pair % 2 else reversed(pages)):
            with offline(browser, pages[variant], host) as page:
                row = sample(page, pair == 0)
            (samples if pair else warmup).append(dict(pair=pair, variant=variant, **row))
    if pairs:
        for variant in pages:
            times = [s["search_ms"] for s in samples if s["variant"] == variant]
            summary[variant] = dict(search_ms=dict(min=min(times), median=median(times), max=max(times)))
        print(host, summary, flush=True)
    return dict(warmup=warmup, samples=samples, summary=summary)


def main():
    cli = argparse.ArgumentParser(description=__doc__, epilog=METHOD)
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--pairs", type=int, default=6)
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
    report = dict(revision=revision, baseline=BASELINE, candidate="workspace", size=SIZE, prefix=PREFIX,
                  query=QUERY, pairs=args.pairs, warmup_pairs=1, viewport=VIEWPORT, metric=METHOD,
                  excludes=EXCLUDES, playwright=version("playwright"), engines={},
                  fixture_sha256=sha256(Path(__file__).read_bytes()).hexdigest())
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
                    html_sha256={k: sha256(v.encode()).hexdigest() for k, v in pages.items()})
                print(engine.name, browser.version, host, "passed", flush=True)
            finally:
                browser.close()
    if args.output:
        args.output.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
