"""Offline Home toolbar and settings checks on Luma's three shell bridges."""
import json
import os

import psutil
from playwright.sync_api import expect, sync_playwright

from bookmark_folder import document, offline
from bookmarks import ROOT, shell
from downloads import commands, deliver
from memory_settings import library


SETTINGS = dict(kind="action", cmd="settings")
START = "https://start.invalid/guide"
HOME = "https://reading.invalid/"
STATE = dict(kind="state", active=7, revision=1, zoom=100, home=False, back=True, forward=True,
             tabs=[dict(id=7, title="Page", url="https://current.invalid/")])


def snapshot(revision, **settings):
    return library(revision, startup="pages", startup_pages=[START], **settings)


def exercise(page, host):
    find, press = page.locator, page.keyboard.press
    button, switch = find("#homeButton"), find("#showHome")
    url, save = find("#homeUrl"), find("#saveHome")
    error, status = find("#homeError"), find("#homeStatus")
    keys = "⇧⌘H" if host == "macos" else "Alt+Home"

    def sent(*expected):
        actual = commands(page)
        assert actual == list(expected), actual

    def pending(enabled, value):
        sent(dict(cmd="setHome", enabled=enabled, url=value))
        expect(save).to_be_disabled()
        expect(switch).to_be_disabled()
        expect(url).not_to_be_editable()
        save.evaluate("el => el.click()")
        sent()

    def saved(revision, enabled, value, backup=True):
        deliver(page, snapshot(revision, show_home=enabled, home_url=value),
                dict(kind="homeSaved", ok=True, backup=backup))
        assert button.is_visible() == button.is_enabled() == enabled
        expect(url).to_have_value(value)
        expect(url).to_be_editable()
        expect(save).to_be_enabled()
        expect(status).to_have_text("Home settings saved." if backup else "")
        sent()

    def size(width):
        page.set_viewport_size(dict(width=width, height=320))
        page.evaluate("() => new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done)))")

    size(480)
    deliver(page, snapshot(1), STATE, SETTINGS)
    expect(button).to_be_hidden()
    expect(button).to_be_disabled()
    button.evaluate("el => el.click()")
    expect(switch).not_to_be_checked()
    expect(switch).to_have_accessible_name("Show Home button")
    expect(url).to_have_accessible_name("Home page")
    expect(url).to_have_value("")
    expect(find("#homeNote")).to_contain_text(keys)
    switch.press("Space")
    url.fill(HOME)
    url.press("Tab")
    press("Escape")
    deliver(page, SETTINGS)
    expect(switch).not_to_be_checked()
    expect(url).to_have_value("")
    sent()

    # A blank address opens the New tab page. Saving it does not navigate.
    switch.press("Space")
    save.click()
    pending(True, "")
    expect(button).to_be_hidden()
    saved(2, True, "")
    expect(find("#startupPages")).to_have_value(START)
    press("Escape")
    expect(button).to_have_accessible_name("Home (" + keys + ")")
    expect(button).to_have_attribute("aria-keyshortcuts", "Meta+Shift+H" if host == "macos" else keys)
    for width in (390, 480, 960):
        size(width)
        assert button.evaluate("""el => {
          const bar = el.closest("nav"), b = el.getBoundingClientRect();
          return el.previousElementSibling.id === "reload" && el.nextElementSibling.id === "omni" &&
            bar.scrollWidth <= bar.clientWidth && $("#address").clientWidth >= 60 &&
            el.contains(document.elementFromPoint(b.x + b.width/2, b.y + b.height/2));
        }"""), "Obstructed toolbar"
    button.click()
    button.press("Enter")
    button.press("Space")
    sent(*[dict(cmd="goHome")] * 3)

    size(480)
    deliver(page, SETTINGS)
    for value in ("http://docs.invalid/", "https://name@site.invalid/", HOME + "?a=b",
                  HOME + "#part", HOME + "two words", HOME + "\\path", HOME + "é" * 512):
        url.fill(value)
        press("Enter")
        expect(error).to_be_visible()
        expect(error).not_to_have_text("")
        expect(url).to_be_focused()
        sent()

    # Keep both drafts through unrelated updates. Native checks sign-in paths.
    draft = "https://startup.invalid/new"
    find("#startupPages").fill(draft)
    url.fill(HOME + "login")
    deliver(page, snapshot(3, show_home=True, reduce_background_memory=True))
    expect(url).to_have_value(HOME + "login")
    press("Enter")
    pending(True, HOME + "login")
    failure = "Use simple HTTPS addresses without sign-in paths, queries or fragments."
    deliver(page, dict(kind="homeSaved", ok=False, error=failure))
    expect(error).to_have_text(failure)
    expect(url).to_have_value(HOME + "login")
    expect(url).to_be_focused()
    url.fill("  HTTPS://READING.INVALID  ")
    url.evaluate("""el => el.dispatchEvent(new KeyboardEvent('keydown',
        {key:'Enter',isComposing:true,bubbles:true}))""")
    sent()
    press("Enter")
    pending(True, "HTTPS://READING.INVALID")
    saved(4, True, HOME, backup=False)
    expect(error).to_have_text("Home settings saved. Could not update the backup.")
    expect(find("#startupPages")).to_have_value(draft)
    expect(find("#startup")).to_have_value("pages")
    switch.uncheck()
    save.click()
    pending(False, HOME)
    deliver(page, dict(kind="homeSaved", ok=False, error="Could not save Home settings."))
    expect(button).to_be_visible()
    expect(error).to_have_text("Could not save Home settings.")
    save.click()
    pending(False, HOME)
    saved(5, False, HOME)
    expect(button).to_be_disabled()
    press("Escape")
    deliver(page, SETTINGS)
    expect(url).to_have_value(HOME)
    expect(switch).not_to_be_checked()
    expect(find("#startupPages")).to_have_value(START)

    # A late reply may unlock a reopened editor but cannot claim its draft was saved.
    switch.check()
    save.click()
    pending(True, HOME)
    press("Escape")
    deliver(page, SETTINGS)
    expect(save).to_be_disabled()
    deliver(page, snapshot(6, show_home=True, home_url=HOME), dict(kind="homeSaved", ok=True, backup=True))
    expect(status).to_have_text("")
    expect(save).to_be_enabled()
    expect(switch).to_be_checked()
    press("Escape")
    button.click()
    sent(dict(cmd="goHome"))

    deliver(page, SETTINGS)
    url.fill(START)
    for lang in ("es", "ru"):
        labels = json.loads((ROOT / "locales" / f"{lang}.json").read_text(encoding="utf-8"))
        deliver(page, dict(kind="locale", locale=lang, labels=labels))
        expect(button).to_have_accessible_name(labels["Home"] + " (" + keys + ")")
        expect(switch).to_have_accessible_name(labels["Show Home button"])
        expect(save).to_have_accessible_name(labels["Save Home settings"])
        expect(url).to_have_value(START)
        expect(status).to_have_text(labels["Not saved"])
        for control in (switch, url, save):
            assert control.evaluate("""el => {
              el.scrollIntoView({block:"center"});
              const panel = el.closest("#panel"), b = el.getBoundingClientRect();
              return panel.scrollWidth <= panel.clientWidth+1 &&
                el.contains(document.elementFromPoint(b.x+b.width/2, b.y+b.height/2));
            }"""), "Clipped Home editor"
        sent()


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
                    with offline(browser, document(html, host), host) as page:
                        exercise(page, host)
                    print(engine.name, host, "Home control PASS", flush=True)
            finally:
                browser.close()


if __name__ == "__main__":
    main()
