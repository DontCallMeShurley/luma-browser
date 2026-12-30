"""Take the keyboard from the toolbar to the menu, page and Home in offline shells."""
import argparse
import json
import os

import psutil
from playwright.sync_api import expect, sync_playwright

from bookmark_folder import document, offline
from bookmarks import ROOT, shell
from downloads import commands, deliver
from memory_settings import library
from page_history import CONTROLS, OTHER, STATE, TAB
from settings_search import settle


def retry(page):
    button = page.locator("#reload")
    deliver(page, library(2, show_home=True), STATE)
    # An error can follow the last busy update without changing the URL.
    update = dict(CONTROLS, kind="tabUpdated", index=0, tab=TAB, revision=2, retry=32)
    deliver(page, update)
    expect(button).to_have_accessible_name("Retry")
    button.press("Enter")
    assert commands(page) == [dict(cmd="retry", id=7, token=32)]
    deliver(page, dict(CONTROLS, kind="selection", active=9, revision=2))
    expect(button).to_have_attribute("data-action", "reload")
    deliver(page, dict(CONTROLS, kind="selection", revision=2, retry=32))
    deliver(page, dict(CONTROLS, kind="tabsAppended", index=2, count=3,
                       added=[dict(OTHER, id=10, sleeping=True)], revision=3, retry=32))
    button.click()
    assert commands(page) == [dict(cmd="retry", id=7, token=32)]
    deliver(page, dict(update, revision=4, tab=dict(TAB, busy=True)))
    expect(button).to_have_accessible_name("Stop")
    deliver(page, dict(CONTROLS, kind="tabUpdated", index=0, tab=TAB, revision=5))
    expect(button).to_have_attribute("data-action", "reload")
    button.click(modifiers=["Shift"])
    assert commands(page) == [dict(cmd="reloadBypass")]
    for invalid in ({"retry":0}, {"retry":"7"}, {"retry":2**53}, {"home":True},
                    {"tabs":[dict(TAB, url="about:blank")]}, {"tabs":[dict(TAB, sleeping=True)]},
                    {"tabs":[dict(TAB, url="https://user@other.invalid/")]}):
        deliver(page, {**STATE, "retry":33, **invalid})
        expect(button).to_have_attribute("data-action", "reload")
    deliver(page, dict(STATE, retry=34))
    for locale in ("es", "ru"):
        labels = json.loads((ROOT / "locales" / f"{locale}.json").read_text(encoding="utf-8"))
        deliver(page, dict(kind="locale", locale=locale, labels=labels))
        expect(button).to_have_accessible_name(labels["Retry"])
        for width in (390, 480, 560, 960):
            page.set_viewport_size(dict(width=width, height=360))
            settle(page)
            assert button.evaluate("""el => {
              const nav = el.closest("nav"), r = el.getBoundingClientRect();
              return nav.scrollWidth <= nav.clientWidth && $("#address").clientWidth >= 60 &&
                el.contains(document.elementFromPoint(r.x + r.width/2, r.y + r.height/2));
            }"""), "Clipped retry action"
    button.press("Space")
    assert commands(page) == [dict(cmd="retry", id=7, token=34)]


def exercise(page):
    find, press = page.locator, page.keyboard.press
    panel, search = find("#panel"), find("#settingsSearch")
    page.set_viewport_size(dict(width=560, height=420))
    settle(page)

    def action(cmd, *expected):
        deliver(page, dict(kind="action", cmd=cmd))
        actual = commands(page)
        assert actual == list(expected), (cmd, actual)

    deliver(page, library(1), STATE)
    for back, forward, target in ((False, False, "#reload"), (False, True, "#forward"), (True, True, "#back")):
        deliver(page, dict(STATE, back=back, forward=forward))
        find("#address").fill("Where did my keys go?")
        expect(panel).to_be_visible()
        action("focusToolbar")
        expect(panel).to_be_hidden()
        expect(find(target)).to_be_focused()

    press("Shift+F10")
    expect(find("#pageHistory")).to_be_visible()
    request, = commands(page)
    assert (request["cmd"], request["direction"], request["id"]) == ("pageHistory", "back", TAB["id"])
    press("Escape")
    assert commands(page) == [dict(request, cmd="dismissPageHistory")]
    expect(find("#back")).to_be_focused()
    find("#back").evaluate("button => button.hidden = true")
    action("focusToolbar")
    expect(find("#forward")).to_be_focused()
    find("#back").evaluate("button => button.hidden = false")

    find("#address").fill("@tabs ")
    expect(find("#scopeResults")).to_be_visible()
    action("focusMenu")
    expect(panel).to_be_hidden()
    expect(find("#menu")).to_be_focused()
    press("Enter")
    expect(find("#panel [data-action=settings]")).to_be_visible()
    press("Escape")
    expect(panel).to_be_hidden()

    action("settings")
    search.fill("theme")
    for cmd in ("focusToolbar", "focusMenu", "focusContent"):
        action(cmd)
        expect(search).to_be_focused()
        expect(search).to_have_value("theme")
    press("Escape")
    expect(search).to_have_value("")
    press("Escape")
    expect(panel).to_be_hidden()

    # Ctrl+F6 arrives as an action. Route it to the current page, never a sleeping view.
    deliver(page, dict(STATE, active=OTHER["id"]))
    find("#address").fill("Lost and found")
    expect(panel).to_be_visible()
    action("focusContent", dict(cmd="focusPage", id=OTHER["id"]))
    expect(panel).to_be_hidden()
    deliver(page, dict(STATE, tabs=[dict(TAB, sleeping=True), OTHER]))
    action("focusContent")
    deliver(page, dict(STATE, home=True, back=False, tabs=[dict(TAB, url=""), OTHER]))
    action("focusMenu")
    action("focusContent")
    expect(find("#query")).to_be_focused()
    retry(page)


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
                        exercise(page)
                    print(engine.name, host, "toolbar focus PASS", flush=True)
            finally:
                browser.close()


if __name__ == "__main__":
    main()
