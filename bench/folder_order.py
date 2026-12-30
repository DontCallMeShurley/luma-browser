"""Offline bookmark folder picker comparison and move checks for Luma shells."""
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
from playwright.sync_api import expect, sync_playwright

from bookmark_folder import SIZE, VIEWPORT, document, offline
from bookmarks import ROOT, shell
from downloads import commands, deliver


BASELINE = "6ffb70b267883388d170cbe5874aa018a5f1d6ee"
ROOTS = {"bookmark_bar": "Bookmarks bar", "other": "Other bookmarks", "synced": "Mobile bookmarks"}
PATHS = [(group, (f"Project {n}", *path)) for n in range(5) for group in ROOTS for path in (
    ("A / B",), ("A", "B"), ("A", "Drafts"), ("Résumé",), ("Résumé", "Archive"),
    ("東京", "Notes"), ("Tools & tips",), ('<i data-fake="1">Sample</i>',))]
METRICS = ("open_ms", "repeat_ms", "confirm_ms", "combined_ms")
METHOD = (
    "One fresh offline shell per sample. Open the folder picker from the bookmarks manager "
    "nine times against one library. Time each programmatic Folders click through synchronous "
    "layout. open_ms is the first open and repeat_ms sums the next eight. confirm_ms sums "
    "nine Open all clicks through confirmation layout including the descendant count lookup. "
    "combined_ms adds the three intervals. Individual clicks can round down to zero."
)
EXCLUDES = (
    "Shell and library setup, manager rendering, selecting a folder, canceling, validation, "
    "paint, native work, IPC, moving folders and opening tabs. Pair zero is excluded."
)


def catalog(paths):
    # Keep path components separate even when two labels look identical.
    counts = {}
    for group, path in paths:
        for depth in range(1, len(path) + 1):
            key = (group or "bookmark_bar", *path[:depth])
            if not key[-1].strip():
                break
            counts[key] = counts.get(key, 0) + 1
    return counts


COUNTS = catalog(PATHS[i % len(PATHS)] for i in range(SIZE))
LABELS = [" / ".join([ROOTS[root], *path]) for root, *path in COUNTS]
TARGETS = [0, 1, 3, 6, 12, 25, len(COUNTS) // 2, len(COUNTS) - 3, len(COUNTS) - 1]

FIXTURE = """async ({size, paths, labels, targets, counts}) => {
  const check = (ok, reason) => { if (!ok) throw Error(reason); };
  const stars = Array.from({length:size}, (_, i) => {
    const [group, folders] = paths[i % paths.length];
    return {title:"Article " + i, url:"https://reading.invalid/" + i, time:1700000000+i,
      group:group === "bookmark_bar" && i % 7 === 0 ? "" : group, folders:[...folders]};
  });
  deliver({kind:"library", revision:1, historyRevision:1, data:{stars, history:[], pins:[],
    theme:"system", engine:"Google", show_bar:false, show_pins:true, locale:"en", site_zoom:{}}});
  deliver({kind:"state", revision:1, active:1, home:true, zoom:100, tabs:[{id:1,title:"New tab",url:""}]});
  await document.fonts.ready;
  await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
  const pop = $("#panel"), opens_ms = [], confirmations_ms = [];
  function click(button) {
    check(!document.hidden && button?.offsetWidth && !button.disabled, "Missing folder action");
    const start = performance.now();
    button.click();
    const height = pop.offsetHeight;
    const ms = performance.now() - start;
    check(height > 0 && !pop.hidden, "Missing layout");
    return ms;
  }
  for (const i of targets) {
    action("stars");
    opens_ms.push(click($("#chooseFolder")));
    const picker = $("#folderChoice");
    check(document.activeElement === picker && picker.options.length === labels.length &&
          labels.every((label,j) => picker.options[j].textContent === label) && !pop.querySelector("[data-fake]"),
          "Wrong folder order, escaping or focus");
    picker.selectedIndex = i;
    picker.dispatchEvent(new Event("change", {bubbles:true}));
    confirmations_ms.push(click($("#openFolder")));
    check($("#folderPath").textContent === labels[i] && +$("#folderCount").textContent === counts[i],
          "Wrong path or count for " + i);
    $("#panel .actions [data-action=hide]").click();
    check(pop.hidden, "Confirmation not cancelled");
  }
  return {opens_ms, confirmations_ms};
}"""


def moves(page):
    """Untimed candidate checks with duplicate URLs, ambiguous labels and interleaved roots."""
    parent, leaf, neighbor = "Reading", "A / B", "東京"
    path = [parent, leaf]
    a = ("", [parent, "A", "B"])
    b = ("", path)
    child = ("bookmark_bar", [*path, "Child"])
    c = ("", [parent, neighbor])
    tail = ("", [parent, "Résumé"])
    other, mobile = ("other", path), ("synced", path)
    blank = ("", [parent, "  "])
    before = [a, other, b, child, blank, c, mobile, tail]
    after = [a, other, c, b, blank, child, mobile, tail]
    panel = page.locator("#panel")
    picker, error = panel.locator("#folderChoice"), panel.locator("#bookmarkError")
    up, down = panel.locator("#moveFolderUp"), panel.locator("#moveFolderDown")

    def library(revision, paths):
        stars = [dict(title=f"Link {i}", time=i, url="https://repeat.invalid/", group=g, folders=p)
                 for i, (g, p) in enumerate(paths)]
        deliver(page, dict(kind="library", revision=revision, historyRevision=1,
                           data=dict(stars=stars, history=[], pins=[], theme="system", engine="Google")))
        return list(catalog(paths))

    def open_picker():
        deliver(page, dict(kind="action", cmd="stars"))
        panel.locator("#chooseFolder").press("Enter")
        expect(picker).to_be_focused()
        assert not commands(page)

    def select(row, can_up, can_down):
        root, parts = row
        picker.select_option(index=order.index((root or "bookmark_bar", *parts)))
        assert (up.is_enabled(), down.is_enabled()) == (can_up, can_down), row
        assert not commands(page)

    def submit(revision, count, button, adjacent, key, folder=path):
        button.press(key)
        expected = dict(cmd="moveFolder", revision=revision, folder=dict(group="bookmark_bar", folders=folder),
                        count=count, direction="up" if button is up else "down", neighbor=adjacent)
        assert commands(page) == [expected]
        expect(panel.locator("#bookmarkForm")).to_have_attribute("aria-busy", "true")
        assert all(el.is_disabled() for el in (picker, up, down))
        button.evaluate("b => b.click()")
        assert not commands(page)

    order = library(2, before)
    open_picker()
    expect(up).to_have_accessible_name("Move up")
    expect(down).to_have_accessible_name("Move down")
    select(other, False, False)
    select(mobile, False, False)
    select(a, False, False)
    select(("", [parent, "A"]), False, True)
    select(tail, True, False)
    select(b, True, True)
    submit(2, 2, down, neighbor, "Enter")
    order = library(3, after)
    deliver(page, dict(kind="bookmarkResult", ok=True, count=2, backup=True))
    expect(down).to_be_focused()
    expect(panel.locator("#bookmarkMessage")).to_have_text("Folder moved")
    assert picker.evaluate("el => el.selectedIndex") == order.index(("bookmark_bar", *path))
    submit(3, 2, up, neighbor, "Space")
    failure = "Could not save bookmarks."
    deliver(page, dict(kind="bookmarkResult", ok=False, error=failure))
    expect(error).to_have_text(failure)
    expect(picker).to_be_enabled()
    expect(up).to_be_enabled()
    # A newer library invalidates the open picker even when the selected path still exists.
    order = library(4, [*before, child])
    up.press("Enter")
    expect(error).to_have_text("Bookmarks changed. Choose the folder again.")
    page.keyboard.press("Escape")
    expect(panel).to_be_hidden()
    assert not commands(page)
    open_picker()
    select(b, True, True)
    submit(4, 3, up, "A", "Enter")
    page.keyboard.press("Escape")
    open_picker()
    select(mobile, False, False)
    deliver(page, dict(kind="bookmarkResult", ok=False, error=failure))
    expect(error).to_be_hidden()
    expect(picker).to_be_enabled()
    assert not commands(page)
    select(c, True, True)
    submit(4, 1, up, leaf, "Space", c[1])
    library(5, [*after, child])
    deliver(page, dict(kind="bookmarkResult", ok=True, count=1, backup=False))
    expect(panel.locator("#bookmarkMessage")).to_have_attribute("role", "alert")
    expect(panel.locator("#bookmarkMessage")).to_have_text("Bookmarks saved. Could not update the backup.")


def compare(browser, host, pages, pairs):
    warmup, samples, summary = [], [], {}
    fixture = dict(size=SIZE, paths=PATHS, labels=LABELS, targets=TARGETS, counts=list(COUNTS.values()))
    for pair in range(pairs + 1):
        for variant in (pages if pair % 2 else reversed(pages)):
            with offline(browser, pages[variant], host) as page:
                row = page.evaluate(FIXTURE, fixture)
                assert not commands(page), "Unexpected command from folder picker"
                if not pair and variant == "candidate":
                    moves(page)
            opens, confirmations = row["opens_ms"], row["confirmations_ms"]
            repeat_ms, confirm_ms = sum(opens[1:]), sum(confirmations)
            if not all(0 <= t < math.inf for t in opens + confirmations) or repeat_ms <= 0:
                raise RuntimeError("Invalid timing")
            (samples if pair else warmup).append(dict(pair=pair, variant=variant, **row,
                open_ms=opens[0], repeat_ms=repeat_ms, confirm_ms=confirm_ms,
                combined_ms=opens[0] + repeat_ms + confirm_ms))
    if pairs:
        for variant in pages:
            summary[variant] = {}
            for metric in METRICS:
                values = [s[metric] for s in samples if s["variant"] == variant]
                summary[variant][metric] = dict(median=median(values), min=min(values), max=max(values))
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
    report = dict(revision=revision, baseline=BASELINE, candidate="workspace", size=SIZE, folders=len(COUNTS),
                  repeats=len(TARGETS)-1, targets=TARGETS, pairs=args.pairs, warmup_pairs=1, viewport=VIEWPORT,
                  metric=METHOD, excludes=EXCLUDES, playwright=version("playwright"), engines={},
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
