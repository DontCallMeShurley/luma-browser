"""Offline bookmark folder checks and a paired comparison of opening a 5,000-link popup."""
import argparse
from contextlib import contextmanager
import hashlib
import importlib.metadata
import json
import math
import os
from pathlib import Path
from statistics import median

import psutil
from playwright.sync_api import expect, sync_playwright

from bookmarks import shell
from downloads import commands, deliver
from tabs import BRIDGE, show_initial_tab


BASELINE = "801552ddf40a9ec105960728b4124047c9d0c086"
VIEWPORT = {"width": 1280, "height": 900}
SIZE = 5000
BATCH = 80
METHOD = (
    "One programmatic bar folder click through synchronous popup layout per fresh offline context. "
    "The baseline constructs all rows. The candidate initially constructs 80. Library setup, paint, "
    "native processing, expanding subsequent batches and checking every row are outside the timer. "
    "Both variants use the same generated links, viewport and mocked bridge within each engine."
)


def document(source, host):
    html = source.replace('const platform = "windows";', f'const platform = "{host}";')
    return html.replace("<script>", "<script>" + BRIDGE, 1)


@contextmanager
def offline(browser, html, host):
    errors = []
    context = browser.new_context(viewport=VIEWPORT, device_scale_factor=1, locale="en-US",
                                  offline=True, accept_downloads=False, service_workers="block")
    try:
        context.route("**/*", lambda route: route.abort())
        context.on("request", lambda _: errors.append("Unexpected network request"))
        page = context.new_page()
        page.set_default_timeout(5000)
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        page.on("popup", lambda _: errors.append("Unexpected popup window"))
        page.on("download", lambda _: errors.append("Unexpected download"))
        page.evaluate("h => window.engine = h", host)
        page.set_content(html, wait_until="load")
        assert page.evaluate("document.documentElement.dataset.platform") == host
        yield page
        assert not errors, errors
        assert page.url == "about:blank" and len(context.pages) == 1, "Unexpected navigation"
        assert commands(page) == [], "Unexpected host command"
    finally:
        context.close()


def confirm(page, revision, group, folders, count, cancel=None):
    panel = page.locator("#panel")
    root = {"bookmark_bar": "Bookmarks bar", "other": "Other bookmarks", "synced": "Mobile bookmarks"}
    expect(panel.locator("#folderPath")).to_have_text(" / ".join([root[group], *folders]))
    expect(panel.locator("#folderCount")).to_have_text(str(count))
    hint = "Other tabs load when selected." if count > 1 else "The page loads in a new tab."
    expect(panel.locator("#folderSummary")).to_contain_text(hint)
    expect(panel.locator('.actions [data-action="hide"]')).to_be_focused()
    assert commands(page) == [], "Folder opened before confirmation"
    assert panel.evaluate("""el => {
        const r = el.getBoundingClientRect();
        const button = el.querySelector('#confirmFolder'), b = button.getBoundingClientRect();
        const hit = document.elementFromPoint(b.left + b.width / 2, b.top + b.height / 2);
        return r.left >= 0 && r.right <= innerWidth && r.top >= 0 && r.bottom <= innerHeight &&
            el.scrollWidth <= el.clientWidth + 1 && button.contains(hit);
    }"""), "Clipped confirmation"
    if cancel == "escape":
        page.keyboard.press("Escape")
    elif cancel == "button":
        panel.locator('.actions [data-action="hide"]').click()
    else:
        panel.locator("#confirmFolder").click()
    expect(panel).to_be_hidden()
    actual = commands(page)
    expected = dict(cmd="openFolder", revision=revision, folder=dict(group=group, folders=folders), count=count)
    assert actual == ([] if cancel else [expected]), f"Wrong folder snapshot for revision {revision}"
    if actual:
        assert len(json.dumps(actual[0], ensure_ascii=False).encode()) < 32768


def exercise(page):
    show_initial_tab(page)
    page.set_viewport_size({"width": 560, "height": 520})
    panel = page.locator("#panel")
    rows = panel.locator("#folderRows [data-go]")
    name = 'Travel & "maps"'
    nested = "France / Italy"
    same = "https://repeat.invalid/path?a=1&b=2"
    second = "https://next.invalid/"
    stars = [
        dict(title='<i data-fake="1">Résumé</i>', url=same, folders=[name]),
        dict(title="Other group", url=same, folders=[name, nested], group="other"),
        dict(title="Second", url=second, folders=[name, nested], group="bookmark_bar"),
        dict(title="Deeper copy", url=same, folders=[name, nested, "Notes"]),
        dict(title="Similar name", url=second, folders=[name + " archive"]),
        dict(title="Mobile group", url=second, folders=[name, nested], group="synced"),
    ]

    def library(revision, links):
        data = dict(stars=links, pins=[], history=[], show_bar=True, theme="system", engine="Google")
        deliver(page, dict(kind="library", data=data, revision=revision))

    def manager(label):
        page.locator("#allstars").click()
        panel.locator("#chooseFolder").click()
        panel.locator("#folderChoice").select_option(label=label)
        assert commands(page) == []

    library(11, stars)
    page.locator("#barlinks [data-folder]").first.click()
    panel.locator("#renameFolder").click()
    expect(panel.locator("#newFolder")).to_have_value(name)
    expect(panel.locator("#folderCount")).to_have_text("3")
    page.keyboard.press("Escape")
    assert not commands(page)
    for cancel in ("button", "escape", None):
        page.locator("#barlinks [data-folder]").first.click()
        assert rows.evaluate_all("els => els.map(el => el.dataset.go)") == [same, second, same]
        expect(rows.first).to_contain_text(stars[0]["title"])
        expect(rows.last).to_contain_text(nested + " / Notes / Deeper copy")
        expect(page.locator("[data-fake]")).to_have_count(0)
        panel.locator("#openFolder").click()
        if not cancel:
            # A host update must never silently change what the user confirmed.
            library(12, stars + [dict(title="Added", url=second, folders=[name])])
        confirm(page, 11, "bookmark_bar", [name], 3, cancel)

    manager(f"Bookmarks bar / {name} / {nested}")
    library(13, stars[:3] + stars[4:])
    panel.locator("#openFolder").click()
    confirm(page, 12, "bookmark_bar", [name, nested], 2)
    for label, group in (("Other bookmarks", "other"), ("Mobile bookmarks", "synced")):
        manager(f"{label} / {name} / {nested}")
        panel.locator("#openFolder").click()
        confirm(page, 13, group, [name, nested], 1)

    # The final folder falls beyond two batches of ordinary overflow links.
    links = [dict(title=f"Item {i}", url=f"https://item-{i}.invalid/") for i in range(185)]
    library(14, links + stars[:4])
    page.locator("#overflow").click()
    expect(rows).to_have_count(BATCH)
    expect(panel.locator("#openFolder")).not_to_be_visible()
    for _ in range(2):
        panel.locator("#moreFolder").click()
    expect(panel.locator("#moreFolder")).not_to_be_visible()
    library(15, links + stars[:1])
    panel.locator("#folderRows [data-folder]").click()
    assert rows.evaluate_all("els => els.map(el => el.dataset.go)") == [same, second, same]
    panel.locator("#openFolder").click()
    confirm(page, 14, "bookmark_bar", [name], 3)

    # The UTF-8 message exceeds the native limit although its JS length is smaller.
    library(16, [dict(title="Long path", url=same, folders=["\u65c5" * 11000])])
    page.locator("#barlinks [data-folder]").click()
    panel.locator("#openFolder").click()
    panel.locator("#confirmFolder").click()
    expect(page.locator("#toast")).to_have_text("This folder path is too long to open")
    assert commands(page) == []

    # Two complete pages and a single trailing entry expose misaligned last-page jumps.
    entries = [
        dict(title=f"Guide {i}" + (" even" if i % 2 == 0 else ""),
             url=f"https://guides.invalid/{i}?route-id={i}&lang=en",
             folders=[name, nested, "Archive"] if i in (3, 88, 160) else [name])
        for i in range(161)
    ]
    entries[82]["title"] += ' Needle <i data-fake="1">Résumé</i>'
    entries[160]["title"] += " Needle"
    search = panel.locator("#filterFolder")
    more = panel.locator("#moreFolder")
    bulk = (panel.locator("#openFolder"), panel.locator("#renameFolder"))

    def visible(expected):
        expect(rows).to_have_count(len(expected))
        assert rows.evaluate_all("rs => rs.map(r => r.dataset.go)") == [e["url"] for e in expected]
        assert panel.evaluate("el => el.scrollWidth <= el.clientWidth + 1"), "Clipped folder controls"
        assert not commands(page), "Paging or filtering issued a native command"

    def jump(direction, expected):
        button = panel.locator(f"#{direction}Folder")
        if direction == "last":
            button.click()
        else:
            button.press("Enter")
        visible(expected)
        expect(rows.first).to_be_focused()

    def filter_rows(text, expected):
        search.fill(text)
        visible(expected)
        expect(search).to_be_focused()
        for button in bulk:
            if text:
                expect(button).to_be_hidden()
            else:
                expect(button).to_be_visible()

    library(17, entries)
    page.locator("#barlinks [data-folder]").click()
    expect(search).to_be_focused()
    visible(entries[:80])
    search.press("ArrowDown")
    rows.first.press("End")
    visible(entries[160:])
    expect(rows.last).to_be_focused()
    rows.last.press("ArrowUp")
    visible(entries[80:160])
    expect(rows.last).to_be_focused()
    rows.last.press("ArrowDown")
    visible(entries[160:])
    rows.last.press("Home")
    visible(entries[:80])
    rows.first.press("ArrowUp")
    expect(search).to_be_focused()
    jump("last", entries[160:])
    expect(panel.locator("#folderRange")).to_have_text("161–161 of 161")
    expect(more).to_be_hidden()
    jump("prev", entries[80:160])
    jump("next", entries[160:])
    jump("first", entries[:80])
    jump("next", entries[80:160])
    more.press("Enter")
    visible(entries[80:])
    expect(panel.locator("#folderRange")).to_have_text("81–161 of 161")
    expect(rows.nth(80)).to_be_focused()
    expect(more).to_be_hidden()

    # Search the whole snapshot, including links outside the current page.
    filter_rows("EVEN", entries[::2][:80])
    jump("next", entries[160:])
    filter_rows("route-id=143", [entries[143]])
    filter_rows(nested, [entries[i] for i in (3, 88, 160)])
    search.press("ArrowDown")
    expect(rows.first).to_be_focused()
    filter_rows("no-such-entry", [])
    expect(panel).to_contain_text("No matches")
    search.press("Enter")
    expect(search).to_be_focused()
    assert not commands(page)
    filter_rows("", entries[:80])
    filter_rows("neEdLe", [entries[82], entries[160]])
    expect(rows.first).to_contain_text(entries[82]["title"])
    expect(page.locator("[data-fake]")).to_have_count(0)
    search.press("Enter")
    expect(panel).to_be_hidden()
    assert commands(page) == [dict(cmd="go", url=entries[82]["url"])]

    # A replacement library must not rebind a live search or its Open all confirmation.
    page.locator("#barlinks [data-folder]").click()
    filter_rows("Needle", [entries[82], entries[160]])
    library(18, entries[:80])
    expect(search).to_have_value("Needle")
    expect(search).to_be_focused()
    filter_rows("", entries[:80])
    jump("last", entries[160:])
    panel.locator("#openFolder").click()
    confirm(page, 17, "bookmark_bar", [name], 161)

    # Only the native host loads pages. Check the shell for a returned lazy tab.
    tabs = [dict(id=5, title="Ready", url=same), dict(id=7, title="Deferred", url=second, sleeping=True)]
    deliver(page, dict(kind="state", tabs=tabs, active=5, home=False, zoom=100))
    expect(page.locator('#tabs [data-tab="5"]')).to_have_attribute("aria-selected", "true")
    sleeping = page.locator('#tabs .sleeping[data-tab="7"]')
    expect(sleeping).to_have_attribute("title", "Deferred · Loads when selected")
    assert commands(page) == []
    sleeping.click()
    assert commands(page) == [dict(cmd="select", id=7)]


FIXTURE = """async ({size, batch, paged}) => {
  const check = (ok, reason) => { if (!ok) throw Error(reason); };
  const idle = () => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
  const reach = el => {
    check(el && el.offsetHeight && !el.disabled, "Missing folder control");
    el.scrollIntoView({block: "center"});
    el.focus();
    const box = el.getBoundingClientRect();
    const hit = document.elementFromPoint(box.left + box.width / 2, box.top + box.height / 2);
    check(el === document.activeElement && hit && el.contains(hit), "Unreachable folder item");
  };
  const stars = Array.from({length: size}, (_, i) => ({
    title: "Page " + i, url: "https://folder.invalid/page/" + i, time: 1000 + i, folders: ["Reading"]
  }));
  deliver({kind: "library", revision: 21, data: {stars, history: [], pins: [], theme: "system",
    engine: "Google", show_bar: true, show_pins: false, locale: "en", site_zoom: {}}});
  await document.fonts.ready;
  await idle();
  const panel = document.querySelector("#panel");
  const button = document.querySelector("#barlinks [data-folder]");
  const rows = () => panel.querySelectorAll("[data-go]");
  const more = () => panel.querySelector("#moreFolder");
  check(!document.hidden && panel.hidden && button?.offsetWidth, "Folder unavailable");
  const start = performance.now();
  button.click();
  const height = panel.offsetHeight;
  const open_ms = performance.now() - start;

  const initial_rows = rows().length;
  check(height > 0 && !panel.hidden && initial_rows === (paged ? batch : size), "Wrong initial batch");
  await idle();
  check(rows().length === initial_rows, "Unexpected deferred rows");
  reach(rows()[0]);
  let expansions = 0;
  for (let n = initial_rows; n < size; n += batch) {
    reach(more());
    more().click();
    expansions++;
    check(rows().length === Math.min(n + batch, size), "Incomplete page of results");
  }
  await idle();
  const all = [...rows()];
  check(!more()?.offsetHeight && all.length === size &&
        all.every((el, i) => el.dataset.go === stars[i].url), "Missing or reordered links");
  reach(all[0]);
  reach(all[size - 1]);
  return {open_ms, initial_rows, total_rows: all.length, expansions};
}"""


def measure(page, paged):
    show_initial_tab(page)
    values = page.evaluate(FIXTURE, dict(size=SIZE, batch=BATCH, paged=paged))
    if not math.isfinite(values["open_ms"]) or values["open_ms"] <= 0:
        raise RuntimeError("Invalid folder timing")
    return values


def check_large(page):
    measure(page, True)
    page.keyboard.press("Escape")
    page.locator("#barlinks [data-folder]").click()
    expect(page.locator("#folderRows [data-go]")).to_have_count(BATCH)
    page.locator("#openFolder").click()
    confirm(page, 21, "bookmark_bar", ["Reading"], SIZE)


def check_windows_library_message(page):
    # Feed the actual WebView2 listener, with no idle turn between snapshot, state and visit.
    folder = 'Guides & "旅行"'
    stars = [dict(title=f"Page {i}", url=f"https://guide.invalid/{i}?a=1&b=2", folders=[folder])
             for i in range(SIZE)]
    stars[0]["title"] = '<i data-fake="1">Café & "東京" 🌍</i></script>'
    old = dict(title="Previous", url="https://old.invalid/", time=1)
    visit = dict(title="Next", url="https://next.invalid/", time=2)
    data = dict(stars=stars, history=[old], pins=[], theme="system", engine="Google", show_bar=True)
    snapshot = dict(kind="library", revision=4, historyRevision=7, data=data)
    tab = dict(id=5, title=visit["title"], url=visit["url"])
    deliver(page, json.dumps(snapshot, ensure_ascii=False),
            dict(kind="state", revision=1, active=5, tabs=[tab], home=False, zoom=100),
            dict(kind="historyPush", historyRevision=8, visit=visit))
    readback = "[libraryRevision, historyRevision, db.stars.length, db.stars.at(-1), db.history]"
    expected = [4, 8, SIZE, stars[-1], [visit, old]]
    assert page.evaluate(readback) == expected
    expect(page.locator("#address")).to_have_value(visit["url"])
    button = page.locator("#barlinks [data-folder]")
    expect(button).to_have_attribute("title", folder)
    button.click()
    first = page.locator("#folderRows [data-go]").first
    expect(first).to_have_attribute("data-go", stars[0]["url"])
    assert first.locator(".ellipsis").text_content() == stars[0]["title"]
    expect(page.locator("[data-fake]")).to_have_count(0)
    page.keyboard.press("Escape")
    assert not commands(page)

    # A delayed string cannot roll back either revision or dispatch an ordinary action.
    replacement = dict(kind="library", revision=5, historyRevision=8,
                       data=dict(data, stars=[stars[0]], history=[visit, old]))
    deliver(page, '{"kind":"library",', "null", json.dumps(dict(kind="action", cmd="new")),
            json.dumps(dict(kind="historyUpdated", historyRevision=9, history=[])),
            json.dumps(dict(replacement, data=dict(replacement["data"], stars=None))),
            json.dumps(dict(replacement, revision=4)), json.dumps(dict(replacement, historyRevision=7)))
    assert page.evaluate(readback) == expected and not commands(page)
    deliver(page, json.dumps(replacement), dict(kind="historyUpdated", historyRevision=9, history=[visit]))
    assert page.evaluate(readback) == [5, 9, 1, stars[0], [visit]] and not commands(page)


def compare(browser, pages, host, pairs):
    warmup, samples = [], []
    for pair in range(pairs + 1):
        for variant in (pages if pair % 2 else reversed(pages)):
            with offline(browser, pages[variant], host) as page:
                values = measure(page, variant == "candidate")
            print(pair or "warm-up", variant, values, flush=True)
            (samples if pair else warmup).append(dict(pair=pair, variant=variant, **values))
    summary = {}
    for variant in pages:
        values = [s["open_ms"] for s in samples if s["variant"] == variant]
        summary[variant] = dict(open_ms=dict(median=median(values), min=min(values), max=max(values)))
    print(browser.browser_type.name, summary, flush=True)
    return dict(warmup=warmup, samples=samples, summary=summary)


def main():
    cli = argparse.ArgumentParser(description=__doc__, epilog=METHOD)
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--pairs", type=int, default=6, help="Even number of measured pairs per engine")
    mode.add_argument("--check", action="store_true", help="Run only the workspace regression checks")
    cli.add_argument("--output", type=Path, help="Save metadata, warm-ups, raw samples and summaries")
    args = cli.parse_args()
    if args.check and args.output:
        cli.error("--check does not write benchmark files")
    if args.pairs < 2 or args.pairs % 2:
        cli.error("Use an even number of pairs of at least 2")
    if os.name == "nt":
        psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    candidate = shell(None)
    source = {} if args.check else {"baseline": shell(BASELINE), "candidate": candidate}
    report = dict(baseline=BASELINE, candidate="workspace", method=METHOD, viewport=VIEWPORT,
                  size=SIZE, batch=BATCH, pairs=args.pairs, warmup_pairs=1, engines={},
                  playwright=importlib.metadata.version("playwright"),
                  fixture_sha256=hashlib.sha256(FIXTURE.encode()).hexdigest())
    flags = ["--disable-background-networking", "--disable-component-update", "--disable-sync",
             "--no-proxy-server", "--host-resolver-rules=MAP * ~NOTFOUND"]
    with sync_playwright() as p:
        for engine, hosts in ((p.chromium, ("windows",)), (p.webkit, ("linux", "macos"))):
            browser = engine.launch(headless=True, args=flags if engine == p.chromium else [])
            try:
                for host in hosts:
                    html = document(candidate, host)
                    if host == "windows":
                        with offline(browser, html, host) as page:
                            check_windows_library_message(page)
                    with offline(browser, html, host) as page:
                        exercise(page)
                    with offline(browser, html, host) as page:
                        check_large(page)
                    print(engine.name, browser.version, host, "checks passed", flush=True)
                if not args.check:
                    host = hosts[0]
                    pages = {k: document(v, host) for k, v in source.items()}
                    hashes = {k: hashlib.sha256(v.encode()).hexdigest() for k, v in pages.items()}
                    report["engines"][engine.name] = dict(
                        version=browser.version, host=host, checked_hosts=hosts, html_sha256=hashes,
                        **compare(browser, pages, host, args.pairs))
            finally:
                browser.close()
    if args.output:
        args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
