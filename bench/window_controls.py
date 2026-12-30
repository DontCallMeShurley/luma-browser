"""Offline window mode, address editing and tab strip resize checks."""
import argparse
import json
import os

import psutil
from playwright.sync_api import sync_playwright

from bookmark_folder import document, offline
from bookmarks import ROOT, shell
from downloads import commands, deliver
from memory_settings import library
from page_history import CONTROLS, TAB
from settings_search import settle


MODE = dict(kind="windowMode", max=True, full=True)


def exercise(page, host):
    initial = page.evaluate("state")
    deliver(page, MODE)
    assert page.evaluate("state") == initial
    book = dict(title="Needle in a haystack", url="https://bookmark.invalid/target")
    data = library(1)
    data["data"]["stars"] = [book]
    deliver(page, data, MODE)
    assert page.evaluate("state") == initial
    tabs = [dict(TAB, id=100 + i, pinned=i < 2, url=f"https://tab.invalid/{i}") for i in range(149)] + [TAB]
    snapshot = dict(CONTROLS, kind="state", tabs=tabs)
    labels = json.loads((ROOT / "locales/es.json").read_text("utf-8"))
    deliver(page, snapshot, dict(kind="locale", locale="es", labels=labels))
    settle(page)
    address = page.locator("#address")
    address.fill("Needle")
    page.keyboard.press("ArrowDown")
    page.keyboard.press("ArrowDown")
    assert page.locator("#panel .chosen").get_attribute("data-go") == book["url"]
    page.evaluate("""() => {
        addr.setSelectionRange(1, 4);
        window.beforeMode = {tabs:state.tabs, positions:tabPositions, rows:[...tablist.children],
                             chosen:pop.querySelector('.chosen')};
    }""")

    def check(maximized=False, full=False):
        assert page.evaluate("state") == dict(snapshot, max=maximized, full=full)
        assert page.evaluate("""() => state.tabs === beforeMode.tabs && tabPositions === beforeMode.positions &&
            strip.pinned === 2 && strip.active === state.active && strip.selected === 149 &&
            beforeMode.rows.every((node, i) => node === tablist.children[i]) &&
            document.activeElement === addr && addr.value === 'Needle' && addr.selectionStart === 1 &&
            addr.selectionEnd === 4 && !pop.hidden && pop.querySelector('.chosen') === beforeMode.chosen""")
        if host == "windows":
            button = page.locator("#max")
            title = labels["Restore" if maximized else "Maximize"]
            assert button.get_attribute("title") == button.get_attribute("aria-label") == title
            assert button.evaluate("(el, key) => el.querySelector('path').getAttribute('d') === ico[key]",
                                   "restore" if maximized else "max")
        assert commands(page) == []

    check()
    for field in ("max", "full"):
        for bad in (None, 0, 1, "true", [], {}):
            deliver(page, dict(MODE, **{field: bad}))
            check()
        deliver(page, {k: v for k, v in MODE.items() if k != field})
        check()
    for maximized, full in ((True, False), (True, True), (False, True), (False, False)):
        deliver(page, dict(MODE, max=maximized, full=full))
        check(host == "windows" and maximized, host == "windows" and full)
    page.keyboard.press("Enter")
    assert commands(page) == [dict(cmd="go", url=book["url"])]

    changed = dict(TAB, title="After resize")
    deliver(page, dict(CONTROLS, kind="tabUpdated", revision=2, index=149, tab=changed))
    assert page.evaluate("state") == dict(snapshot, revision=2, tabs=tabs[:-1] + [changed])
    counts = []
    for width in (1280, 560, 1280):
        page.set_viewport_size(dict(width=width, height=480))
        settle(page)
        assert page.evaluate("""() => {
            const rail = tablist.getBoundingClientRect(), tab = tablist.querySelector('[aria-selected=true]');
            const r = tab.getBoundingClientRect();
            return +tab.dataset.tab === state.active && tab.textContent.includes('After resize') &&
                r.width > 0 && r.left >= rail.left - 1 && r.right <= rail.right + 1 &&
                addr.offsetWidth > 0 && $('#home').hidden && !$('#back').disabled;
        }""")
        counts.append(page.locator("#tabs [data-tab]").count())
    # Overscan at a scroll boundary can differ by one row after resizing.
    assert min(counts[0], counts[2]) > counts[1] > 0, counts


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--browser", choices=("chromium", "webkit"))
    args = cli.parse_args()
    if os.name == "nt":
        psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    html = shell(None)
    flags = ["--disable-background-networking", "--disable-component-update", "--disable-sync",
             "--no-proxy-server", "--host-resolver-rules=MAP * ~NOTFOUND"]
    with sync_playwright() as p:
        for engine, hosts in ((p.chromium, ("windows",)), (p.webkit, ("linux", "macos"))):
            if args.browser and args.browser != engine.name:
                continue
            browser = engine.launch(headless=True, args=flags if engine == p.chromium else [])
            try:
                for host in hosts:
                    with offline(browser, document(html, host), host) as page:
                        exercise(page, host)
                    print(engine.name, host, "window controls PASS", flush=True)
            finally:
                browser.close()


if __name__ == "__main__":
    main()
