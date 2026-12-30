"""Exercise local Settings search in offline Luma shells on all three platform bridges."""
import argparse
import json
import os

import psutil
from playwright.sync_api import expect, sync_playwright

from bookmark_folder import document, offline
from bookmarks import ROOT, shell
from downloads import commands, deliver
from home_control import SETTINGS, STATE
from memory_settings import CAPABILITY, library


def settle(page):
    page.evaluate("() => new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done)))")


def reachable(locator):
    assert locator.evaluate("""el => {
      const panel = el.closest("#panel"), p = panel.getBoundingClientRect(), r = el.getBoundingClientRect();
      const results = panel.querySelector("#settingsResults");
      const hit = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
      return r.width && r.height && el.contains(hit) && p.left >= 0 && p.right <= innerWidth &&
        p.top >= 0 && p.bottom <= innerHeight && panel.scrollWidth <= panel.clientWidth + 1 &&
        results.scrollWidth <= results.clientWidth + 1 &&
        r.left >= p.left && r.right <= p.right && r.top >= p.top && r.bottom <= p.bottom;
    }"""), f"Clipped or obstructed {locator}"


def exercise(page, host):
    find, press = page.locator, page.keyboard.press
    field, empty, panel = find("#settingsSearch"), find("#settingsEmpty"), find("#panel")
    mode, pages = find("#startup"), find("#startupPages")
    home, enabled = find("#homeUrl"), find("#showHome")
    bar = find('[data-switch="toggleBar"]')
    windows = host == "windows"

    def matches(text, *expected):
        actual = find("#settingsResults [data-setting]:visible").evaluate_all(
            "rows => rows.map(row => row.dataset.setting)")
        assert actual == list(expected), (text, actual, expected)
        expect(field).to_have_value(text)
        assert empty.is_visible() == (not expected)

    def query(text, *expected):
        field.fill(text)
        matches(text, *expected)
        expect(field).to_be_focused()

    def clear():
        press("Escape")
        expect(field).to_be_focused()
        expect(field).to_have_value("")
        expect(empty).to_be_hidden()
        expect(mode).to_be_visible()
        expect(home).to_be_visible()

    deliver(page, library(1, startup="new"), STATE)
    settle(page)  # Windows dismisses open panels on resize.
    deliver(page, SETTINGS)
    expect(field).to_be_focused()
    expect(field).to_have_role("searchbox")
    expect(field).to_have_accessible_name("Search settings")
    expect(empty).to_have_attribute("role", "status")
    expect(empty).to_be_hidden()
    expect(pages).to_be_hidden()
    reachable(field)
    settle(page)
    assert not commands(page)

    # Watch the raw transport as well as navigation and preference commands.
    # Local keystrokes should not even change the native popup bounds.
    page.keyboard.type("BoOkMaRkS")
    matches("BoOkMaRkS", "toggleBar", "stars")
    settle(page)
    assert page.evaluate("sent.length") == 0
    press("Enter")
    expect(bar).to_be_focused()
    expect(bar).not_to_be_checked()
    clear()
    expect(pages).to_be_hidden()
    query("Violet", "theme")
    press("Enter")
    expect(find('[data-themeid="violet"]')).to_be_focused()
    query("DuckDuckGo", "engine")
    press("Enter")
    expect(find("#engine")).to_be_focused()
    expect(find("#engine")).to_have_value("Google")
    query("Open specific pages", "startup")
    expect(pages).to_be_hidden()
    press("Enter")
    expect(mode).to_be_focused()
    expect(mode).to_have_value("new")
    clear()
    query('<img id="probe"> & no such setting')
    expect(empty).to_have_text("No matching settings")
    expect(find("#probe")).to_have_count(0)
    press("Enter")
    expect(field).to_be_focused()
    reachable(empty)
    clear()
    assert not commands(page)

    # Both drafts survive filters and ordinary host updates. Typed addresses
    # themselves must not become searchable settings.
    draft_home = "https://draft-only.invalid/home"
    draft_pages = "https://first.invalid/start\nhttps://draft-only.invalid/next"
    mode.select_option("pages")
    pages.fill(draft_pages)
    enabled.check()
    home.fill(draft_home)
    query("draft-only")
    query("Home page", "home")
    expect(pages).to_be_hidden()
    deliver(page, dict(STATE, revision=2), library(2, startup="new", show_home=False))
    matches("Home page", "home")
    expect(field).to_be_focused()
    press("Enter")
    expect(home).to_be_focused()
    expect(enabled).to_be_checked()
    expect(home).to_have_value(draft_home)
    query("Show Home button", "home")
    press("Enter")
    expect(enabled).to_be_focused()
    expect(enabled).to_be_checked()
    query("On startup", "startup")
    expect(home).to_be_hidden()
    expect(mode).to_have_value("pages")
    expect(pages).to_have_value(draft_pages)

    for name, key in (("Prepare new tabs while typing", "prepareNewTabs"),
                      ("Offer to save passwords", "toggleSave")):
        query(name, *([key] if windows else []))
        expect(find(f'[data-switch="{key}"]')).to_have_count(int(windows))
    query("Passwords and import", *(["vault"] if windows else []))
    memory = "Reduce background memory"
    query(memory)
    deliver(page, CAPABILITY)
    matches(memory, *(["toggleMemory"] if windows else []))
    deliver(page, dict(CAPABILITY, available=False))
    matches(memory)
    clear()
    expect(find('[data-switch="toggleMemory"]')).to_have_count(0)
    expect(home).to_have_value(draft_home)
    expect(pages).to_have_value(draft_pages)
    expect(enabled).to_be_checked()
    query("Bookmarks bar", "toggleBar")
    spanish = json.loads((ROOT / "locales/es.json").read_text("utf-8"))
    deliver(page, dict(kind="locale", locale="es", labels=spanish))
    matches("Bookmarks bar")
    expect(empty).to_have_text(spanish["No matching settings"])
    clear()
    expect(home).to_have_value(draft_home)
    expect(pages).to_have_value(draft_pages)
    press("Escape")
    expect(panel).to_be_hidden()
    assert not commands(page)

    # An open panel owns its drafts and filter. Reopening starts clean.
    page.set_viewport_size(dict(width=480, height=320))
    settle(page)
    for locale in ("es", "ru"):
        labels = json.loads((ROOT / "locales" / f"{locale}.json").read_text("utf-8"))
        deliver(page, dict(kind="locale", locale=locale, labels=labels), SETTINGS)
        expect(field).to_have_accessible_name(labels["Search settings"])
        expect(field).to_have_value("")
        expect(field).to_be_focused()
        expect(home).to_have_value("")
        expect(mode).to_have_value("new")
        reachable(field)
        if locale == "es":
            query("SITIOS  busqueda", "siteSearch")
            press("Enter")
            expect(panel.locator('[data-action="siteSearch"]')).to_be_focused()
            clear()
        query(labels["Bookmarks bar"].upper(), "toggleBar")
        press("Enter")
        expect(bar).to_be_focused()
        reachable(bar)
        clear()
        query("zzzz9999")
        expect(empty).to_have_text(labels["No matching settings"])
        reachable(empty)
        clear()
        press("Escape")
        expect(panel).to_be_hidden()
        assert not commands(page)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--browser", choices=("chromium", "webkit"), help="Default runs both engines")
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
                    print(engine.name, host, "settings search PASS", flush=True)
            finally:
                browser.close()


if __name__ == "__main__":
    main()
