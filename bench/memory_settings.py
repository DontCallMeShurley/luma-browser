"""Offline checks for the opt-in Windows background memory setting."""
import json
import os

import psutil
from playwright.sync_api import expect, sync_playwright

from bookmark_folder import document, offline
from bookmarks import ROOT, shell
from downloads import commands, deliver


CAPABILITY = dict(kind="memoryControl", available=True)
TITLE = "Reduce background memory"
NOTE = "Inactive tabs stay open but may take longer to show."


def library(revision, **settings):
    return dict(kind="library", revision=revision, historyRevision=1,
                data=dict(engine="Google", theme="system", stars=[], history=[], pins=[],
                          show_pins=True, show_bar=False, save_passwords=False, **settings))


def startup_controls(page, host, language):
    labels = {} if language == "en" else json.loads((ROOT / "locales" / f"{language}.json").read_text("utf-8"))
    # Capture only label writes. Resizing the window can also trigger layout work.
    page.evaluate("""() => {
      window.writes = 0;
      new MutationObserver(records => writes += records.length).observe(document.documentElement,
        {subtree:true, attributes:true, attributeFilter:["title","aria-label"]});
    }""")
    packet = dict(kind="locale", locale=language, labels=labels, controls=dict(memory=True, idle=True))
    deliver(page, packet)
    if host == "windows" and language == "en":
        assert page.evaluate("writes") == 0
    expect(page.locator("html")).to_have_attribute("lang", language)
    deliver(page, library(1), dict(kind="state", revision=1, active=1, home=True, zoom=100,
                                  tabs=[dict(id=1, title="New tab", url="")]), dict(kind="action", cmd="settings"))
    memory = page.locator('[data-switch="toggleMemory"]')
    idle = page.locator('[data-switch="pauseIdleTabs"]')
    expect(memory).to_have_count(int(host == "windows"))
    expect(idle).to_have_count(int(host == "windows"))
    if host == "windows":
        expect(memory).to_have_accessible_name(labels.get(TITLE, TITLE))
        deliver(page, dict(kind="locale", locale="en", labels={}))
        expect(memory).to_have_accessible_name(TITLE)
        expect(idle).to_have_count(1)
    assert not commands(page)


def exercise(page, host, enabled):
    page.set_viewport_size(dict(width=560, height=320))
    page.evaluate("() => new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done)))")
    if enabled:
        deliver(page, CAPABILITY)
    else:
        deliver(page, dict(kind="memoryControl", available="true"))
    initial = library(1)
    if not enabled or host != "windows":
        # Neither a saved opt-in nor a library attribute advertises support.
        initial = dict(library(1, reduce_background_memory=True), memoryControl=True)
    settings = dict(kind="action", cmd="settings")
    deliver(page, initial, dict(kind="state", revision=1, active=1, home=True, zoom=100,
                                tabs=[dict(id=1, title="New tab", url="")]), settings)
    switch = page.locator('[data-switch="toggleMemory"]')
    pins = page.locator('[data-switch="togglePins"]')
    expect(pins).to_be_checked()
    expect(page.locator('[data-switch="toggleSave"]')).to_have_count(int(host == "windows"))
    if not enabled or host != "windows":
        expect(switch).to_have_count(0)
        expect(page.locator("#memoryNote")).to_have_count(0)
        assert not commands(page)
        return

    def layout(labels):
        expect(switch).to_have_accessible_name(labels.get(TITLE, TITLE))
        expect(switch).to_have_accessible_description(labels.get(NOTE, NOTE))
        assert page.locator("#memorySetting").evaluate("""row => {
            row.scrollIntoView({block:"center"});
            const panel = row.closest("#panel"), p = panel.getBoundingClientRect();
            const r = row.getBoundingClientRect(), box = row.querySelector("input");
            const b = box.getBoundingClientRect(), note = row.querySelector("p").getBoundingClientRect();
            return p.top >= 0 && p.bottom <= innerHeight && p.left >= 0 && p.right <= innerWidth &&
                r.top >= p.top && r.bottom <= p.bottom && panel.scrollWidth <= panel.clientWidth + 1 &&
                b.right <= p.right && b.bottom <= note.top && note.height > 0 &&
                document.elementFromPoint(b.x + b.width / 2, b.y + b.height / 2) === box;
        }"""), "Clipped memory control or explanation"

    layout({})
    expect(switch).not_to_be_checked()
    pins.focus()
    page.keyboard.press("Tab")
    expect(switch).to_be_focused()
    page.keyboard.press("Space")
    assert commands(page) == [dict(cmd="toggleMemory")]
    assert page.evaluate("db.reduce_background_memory === undefined")
    scroll = page.locator("#panel").evaluate("el => el.scrollTop")
    deliver(page, CAPABILITY, library(2, reduce_background_memory=True))
    expect(switch).to_be_checked()
    expect(switch).to_be_focused()
    assert page.locator("#panel").evaluate("el => el.scrollTop") == scroll
    page.keyboard.press("Escape")
    deliver(page, settings)
    expect(switch).to_be_checked()
    page.locator("#memorySetting label").click()
    assert commands(page) == [dict(cmd="toggleMemory")]
    deliver(page, library(3, reduce_background_memory=False))
    expect(switch).not_to_be_checked()
    expect(switch).to_be_focused()
    for language in ("es", "ru"):
        labels = json.loads((ROOT / "locales" / (language + ".json")).read_text("utf-8"))
        deliver(page, dict(kind="locale", locale=language, labels=labels))
        layout(labels)
    deliver(page, dict(kind="memoryControl", available=False))
    expect(switch).to_have_count(0)
    expect(pins).to_be_checked()
    assert not commands(page)


def main():
    if os.name == "nt":
        psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    html = shell(None)
    flags = ["--disable-background-networking", "--disable-component-update", "--disable-sync",
             "--no-proxy-server", "--host-resolver-rules=MAP * ~NOTFOUND"]
    with sync_playwright() as p:
        for engine, hosts in ((p.chromium, ("windows",)), (p.webkit, ("linux", "macos"))):
            browser = engine.launch(headless=True, args=flags if engine == p.chromium else [])
            try:
                for host in hosts:
                    for language in ("en", "es"):
                        with offline(browser, document(html, host), host) as page:
                            startup_controls(page, host, language)
                    for enabled in (False, True):
                        with offline(browser, document(html, host), host) as page:
                            exercise(page, host, enabled)
                    print(engine.name, host, "memory settings PASS", flush=True)
            finally:
                browser.close()


if __name__ == "__main__":
    main()
