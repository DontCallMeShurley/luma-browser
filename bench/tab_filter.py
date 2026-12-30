"""Offline Search tabs filtering checks and paired all-tabs typing comparison."""
import argparse
from collections import Counter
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

from bookmark_folder import VIEWPORT, document, offline
from bookmarks import ROOT, shell
from downloads import commands, deliver
from memory_settings import library


BASELINE = "6ffb70b267883388d170cbe5874aa018a5f1d6ee"
SIZE, BATCH, TARGET = 5000, 80, 4987
QUERY = "rome trip"
METRICS = ("open_ms", "first_ms", "narrow_ms", "search_ms", "combined_ms")
METHOD = (
    "One fresh offline shell per sample, default all-tabs mode. open_ms measures a programmatic "
    "Search tabs click to layout. Each trusted input event is timed from capture through the "
    "handler and a forced results layout. first_ms is the first key, narrow_ms sums the rest, "
    "search_ms sums both, combined_ms adds opening. Individual events can round to zero. "
    "Every prefix has matches. The last query selects one late row. Pair zero is excluded."
)
EXCLUDES = (
    "Shell startup, initial state, keydown and insertion before input, gaps between inputs, "
    "Playwright round trips, validation, paint, Enter, native work, IPC and page switching. "
    "Tab counts represent shell rows. The additional filter modes are checked outside timing."
)

FIXTURE = """async ({size, batch, target, query}) => {
  const check = (ok, why) => { if (!ok) throw Error(why); };
  const topics = ["Project notes", "Library hours", "Team calendar", "Local news", "Travel tips"];
  const tabs = Array.from({length:size}, (_, i) => {
    const title = i === target ? "Rome trip planner" : i % 1103 === 0 ? "Rome trivia" :
      i % 811 === 0 ? "Rome trains" : i % 229 === 0 ? "Rome theatre" : i % 49 === 0 ? "Rome museums" :
      i % 7 === 0 ? "Roman ruins" : topics[i % topics.length];
    return {id:61003-7*i, title:title + " " + i, url:"https://site-" + i%31 + ".invalid/articles/" + i,
      busy:false, sleeping:i > 12, pinned:i < 2, mute:false, icon:""};
  });
  deliver({kind:"library", revision:1, historyRevision:1, data:{stars:[], history:[], pins:[],
    theme:"system", engine:"Google", show_bar:false, show_pins:true, locale:"en", site_zoom:{}}});
  deliver({kind:"state", revision:1, tabs, active:tabs[2].id, home:false, back:true, forward:false,
    full:false, max:false, recovery:0, zoom:100, reopen:false});
  await document.fonts.ready;
  await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
  const button = $("#tabmenu");
  check(!document.hidden && button.offsetWidth && $("#panel").hidden, "Missing search action");
  const start = performance.now();
  button.click();
  const height = $("#rows").offsetHeight;
  const open_ms = performance.now() - start;
  const field = $("#filter"), rows = $("#rows"), more = $("#moreTabs");
  check(height > 0 && (!$("#tabFilterMode") || $("#tabFilterMode").value === "all"), "Wrong initial mode");
  const capture = () => ({
    text:field.value, focused:document.activeElement === field, more:!more.hidden,
    ids:[...rows.querySelectorAll("[data-select]")].map(el => +el.dataset.select)
  });
  const frames = [capture()], input_ms = [];
  let began;
  field.addEventListener("input", () => { began = performance.now(); }, true);
  field.addEventListener("input", e => {
    const height = rows.offsetHeight;
    const ms = performance.now() - began;
    check(e.isTrusted && height > 0, "Missing keyboard input or layout");
    input_ms.push(ms);
    frames.push(capture());
  });
  window.finishTyping = () => {
    check(input_ms.length === query.length, "Missing keystroke");
    const result_counts = frames.map((frame, i) => {
      const text = query.slice(0,i);
      const hits = tabs.filter(t => (t.title + " " + t.url).toLowerCase().includes(text));
      check(frame.focused && frame.text === text && hits.length && frame.more === (hits.length > batch) &&
            frame.ids.length === Math.min(hits.length,batch) && frame.ids.every((id,j) => id === hits[j].id),
            "Wrong order, limit or focus for " + text);
      return hits.length;
    }).slice(1);
    check(result_counts.at(-1) === 1 && frames.at(-1).ids[0] === tabs[target].id, "Wrong final hit");
    return {open_ms, input_ms, result_counts, target:tabs[target].id};
  };
}"""


def filters(page):
    """Untimed candidate checks. Duplicates span the entire strip before text filtering."""
    common = "https://notes.invalid/Plan?lang=en#day"
    http = "http://archive.invalid/home"
    urls = [common, common, common.replace("day", "night"), common.replace("en", "fr"),
            common.replace("Plan", "plan"), common.replace("https:", "http:"),
            "", "", "about:blank", "about:blank", http, http]
    urls += [f"https://library.invalid/{i // 2}" for i in range(184)]
    tabs = [dict(id=9000-i*3, title=f"Article {i}", url=url, busy=False, sleeping=i >= 12,
                 pinned=i < 2, mute=False, icon="") for i, url in enumerate(urls)]
    tabs[0]["title"] = "Route <b>notes</b>"
    active = tabs[2]["id"]
    revision = 1
    mode, field = page.locator("#tabFilterMode"), page.locator("#filter")
    rows = page.locator("#rows [data-select]")
    close = page.locator("#rows [data-close]")
    more = page.locator("#moreTabs")

    def update(kind="state", **fields):
        nonlocal revision
        revision += 1
        deliver(page, dict(kind=kind, revision=revision, active=active, home=False, back=False, forward=False,
                           max=False, full=False, recovery=0, zoom=100, reopen=True, **fields))

    def check(value, query="", limit=BATCH):
        assert mode.input_value() == value and field.input_value() == query
        counts = Counter(t["url"] for t in tabs if t["url"].startswith(("http://", "https://")))
        hits = [t["id"] for t in tabs
                if (value == "all" or (counts[t["url"]] > 1 if value == "duplicates" else t[value]))
                and query.lower() in (t["title"] + " " + t["url"]).lower()]
        assert rows.evaluate_all("els => els.map(el => +el.dataset.select)") == hits[:limit], value
        assert close.evaluate_all("els => els.map(el => +el.dataset.close)") == hits[:limit]
        assert more.is_visible() == (len(hits) > limit)
        assert not commands(page), "Filter triggered a host action"
        return hits

    def choose(value, text=""):
        mode.focus()
        mode.select_option(value)
        expect(mode).to_be_focused()
        assert page.evaluate('$("#panel").scrollTop') == 0
        return check(value, text)

    update(tabs=tabs)
    page.locator("#tabmenu").click()
    expect(field).to_be_focused()
    expect(mode).to_have_accessible_name("Filter tabs")
    check("all")
    # The matching rows stay in strip order even after hitting a page boundary,
    # reversing the query, reaching no matches and adding results again.
    kept = rows.nth(13).element_handle()
    field.fill("Article 1")
    check("all", "Article 1")
    assert kept.evaluate("el => el.isConnected")
    for term in ("Article 13", "Article 130", "Article 1300", "Article 1", ""):
        field.fill(term)
        check("all", term)
    choose("duplicates")
    field.fill("rOutE")
    assert check("duplicates", "rOutE") == [tabs[0]["id"]]
    assert not page.locator("#rows b").count(), "Tab title interpreted as markup"
    # Changing a nonmatching partner must remove and then restore the sole matching result.
    field.evaluate("el => el.setSelectionRange(1,4)")
    for url in ("https://unrelated.invalid/", common):
        tabs[1]["url"] = url
        update("tabUpdated", index=1, tab=tabs[1])
        expect(field).to_be_focused()
        assert field.evaluate("el => [el.selectionStart,el.selectionEnd]") == [1, 4]
        check("duplicates", "rOutE")
        if url != common:
            field.press("Enter")
            assert not commands(page)
    choose("sleeping", "rOutE")
    choose("pinned", "rOutE")
    field.fill("")
    check("pinned")
    choose("sleeping")
    hits = choose("duplicates")
    rows.last.press("ArrowDown")
    expect(rows.nth(BATCH)).to_be_focused()
    check("duplicates", limit=2*BATCH)
    scroll = page.evaluate('$("#panel").scrollTop')
    index = next(i for i, t in enumerate(tabs) if t["id"] == hits[BATCH])
    tabs[index], tabs[index+1] = tabs[index+1], tabs[index]
    update(tabs=tabs)
    expect(rows.nth(BATCH+1)).to_be_focused()
    assert scroll > 0 and page.evaluate('$("#panel").scrollTop') == scroll
    check("duplicates", limit=2*BATCH)
    close.nth(BATCH+1).press("Enter")
    removed = tabs.pop(index+1)
    assert commands(page) == [dict(cmd="close", id=removed["id"])]
    update("tabRemoved", index=index+1, id=removed["id"], count=len(tabs))
    check("duplicates", limit=2*BATCH)
    expect(close.nth(BATCH+1)).to_be_focused()
    # Reintroduce the closed URL under a fresh ID. Its former partner becomes a duplicate again.
    mode.focus()
    active = 10001
    added = dict(removed, id=active, title=removed["url"], sleeping=False, busy=True)
    tabs.insert(2, added)
    update("tabInserted", count=len(tabs), index=2, tab=added)
    expect(mode).to_be_focused()
    check("duplicates", limit=2*BATCH)
    choose("sleeping")
    field.fill("library.invalid/90")
    matches = check("sleeping", "library.invalid/90")
    field.press("ArrowDown")
    expect(rows.first).to_be_focused()
    page.keyboard.press("ArrowUp")
    expect(field).to_be_focused()
    field.press("Enter")
    assert commands(page) == [dict(cmd="select", id=matches[0])]
    page.locator("#tabmenu").click()
    check("all")
    choose("duplicates")
    page.keyboard.press("Escape")
    expect(mode).to_have_count(0)
    assert not commands(page)


def mark_duplicates(page):
    """Check the untimed marking action in a fresh shell, including unrendered matches."""
    tabs, expected = [], []

    def add(url, title="Notes", *, extra=False, pinned=False, sleeping=False, busy=False):
        # Descending IDs make sorting by ID observably different from strip order.
        row = dict(id=9000 - len(tabs) * 3, title=title, url=url, busy=busy, sleeping=sleeping,
                   pinned=pinned, mute=False, icon="")
        tabs.append(row)
        if extra:
            expected.append(row["id"])
        return row

    base = "https://notes.invalid/Plan?lang=en#day"
    add(base, pinned=True)
    add(base, pinned=True)
    grouped = add(base + "group")
    add(grouped["url"])
    busy = add(base + "loading", busy=True)
    add(busy["url"])
    add(base + "current", extra=True)
    active = add(base + "current")
    add(active["url"], extra=True)
    add(base, extra=True)
    previous = add(base.replace("day", "night"))
    add(base.replace("en", "fr"))
    add(base.replace("Plan", "plan"))
    add(base.replace("https:", "http:"))
    matching = add("http://archive.invalid/", "Filtered copy", extra=True, sleeping=True)
    keeper = add(matching["url"], "First loaded")
    add(matching["url"], "Second loaded", extra=True)
    for address in ("", "about:blank", "https://user@site.invalid/", "https://bad host.invalid/"):
        add(address)
        add(address)
    for i in range(BATCH + 1):
        address = f"https://library.invalid/{i}"
        add(address, sleeping=True)
        add(address, extra=True, sleeping=True)

    header = dict(active=active["id"], home=False, back=False, forward=False, zoom=100,
                  max=False, full=False, recovery=0, reopen=False)
    deliver(page, library(1), dict(kind="state", revision=1, tabs=tabs, **header))
    panel, mode = page.locator("#panel"), page.locator("#tabFilterMode")
    button, field = page.locator("#markDuplicates"), page.locator("#filter")

    def tab(tab_id):
        return page.locator(f'#tabs [data-tab="{tab_id}"]')

    def check(marks):
        assert page.evaluate("[state.active, state.tabs, [...markedTabs]]") == [active["id"], tabs, marks]
        assert not commands(page), "Marking duplicates triggered a native command"

    tab(grouped["id"]).press("Shift+F10")
    panel.locator('[data-action="tabGroup"]').click()
    page.locator("#tabGroupName").fill("Keep together")
    page.keyboard.press("Enter")
    group = tab(grouped["id"]).get_attribute("data-group")
    assert group
    tab(previous["id"]).press("Shift+Space")
    check([previous["id"]])
    page.locator("#tabmenu").click()
    for value in ("all", "sleeping", "pinned", "group:" + group):
        mode.select_option(value)
        expect(button).to_be_hidden()
    mode.select_option("duplicates")
    expect(button).to_be_visible()
    expect(button).to_have_accessible_name("Mark extra copies")

    # The query narrows only the extra copies. A nonmatching keeper can start loading.
    field.fill("First loaded")
    button.click()
    expect(panel).to_be_visible()
    check([previous["id"]])
    field.fill("Second loaded")
    for revision, loading in ((2, True), (3, False)):
        keeper["busy"] = loading
        deliver(page, dict(kind="tabUpdated", revision=revision, index=tabs.index(keeper), tab=keeper, **header))
        if loading:
            # The second awake tab now becomes the keeper even though the filter is unchanged.
            expect(page.locator("#rows [data-select]")).to_have_count(1)
            button.click()
            expect(panel).to_be_visible()
            check([previous["id"]])
    field.fill("fIlTeReD")
    stale = button.element_handle()
    button.click()
    expect(panel).to_be_hidden()
    expect(tab(matching["id"])).to_be_focused()
    check([matching["id"]])

    page.locator("#tabmenu").click()
    mode.select_option("duplicates")
    expect(page.locator("#rows [data-select]")).to_have_count(BATCH)
    expect(page.locator("#moreTabs")).to_be_visible()
    button.press("Enter")
    expect(panel).to_be_hidden()
    expect(tab(expected[0])).to_be_focused()
    check(expected)
    stale.evaluate("button => button.click()")
    check(expected)


def sample(page, diagnostic):
    page.evaluate(FIXTURE, dict(size=SIZE, batch=BATCH, target=TARGET, query=QUERY))
    page.keyboard.type(QUERY)
    row = page.evaluate("finishTyping()")
    target = row.pop("target")
    assert not commands(page), "Typing triggered a host action"
    page.keyboard.press("Enter")
    assert commands(page) == [dict(cmd="select", id=target)] and page.locator("#panel").is_hidden()
    if diagnostic:
        filters(page)
    row["first_ms"] = row["input_ms"][0]
    row["narrow_ms"] = sum(row["input_ms"][1:])
    row["search_ms"] = row["first_ms"] + row["narrow_ms"]
    row["combined_ms"] = row["open_ms"] + row["search_ms"]
    if not all(0 <= t < math.inf for t in [row["open_ms"], *row["input_ms"]]) or row["narrow_ms"] <= 0:
        raise RuntimeError("Invalid timing")
    return row


def compare(browser, host, pages, pairs):
    warmup, samples, summary = [], [], {}
    for pair in range(pairs + 1):
        for variant in (pages if pair % 2 else reversed(pages)):
            with offline(browser, pages[variant], host) as page:
                row = sample(page, not pair and variant == "candidate")
            (samples if pair else warmup).append(dict(pair=pair, variant=variant, **row))
    if any(row["result_counts"] != warmup[0]["result_counts"] for row in warmup + samples):
        raise RuntimeError("Mismatched prefix counts")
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
    report = dict(revision=revision, baseline=BASELINE, candidate="workspace", size=SIZE, batch=BATCH,
                  query=QUERY, mode="all", target_index=TARGET, pairs=args.pairs, warmup_pairs=1,
                  viewport=VIEWPORT, metric=METHOD, excludes=EXCLUDES, playwright=version("playwright"),
                  engines={}, fixture_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    flags = ["--disable-background-networking", "--disable-component-update", "--disable-sync",
             "--no-proxy-server", "--host-resolver-rules=MAP * ~NOTFOUND"]
    with sync_playwright() as p:
        for engine, host in ((p.chromium, "windows"), (p.webkit, "linux")):
            pages = {key: document(html, host) for key, html in source.items()}
            browser = engine.launch(headless=True, args=flags if engine == p.chromium else [])
            try:
                results = compare(browser, host, pages, 0 if args.check else args.pairs)
                for target in (("windows",) if host == "windows" else ("linux", "macos")):
                    with offline(browser, document(source["candidate"], target), target) as page:
                        mark_duplicates(page)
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
