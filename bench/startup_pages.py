"""Offline settings checks for explicit startup pages. Python 3.11+ and Playwright."""
import os

import psutil
from playwright.sync_api import expect, sync_playwright

from bookmark_folder import document, offline
from bookmarks import shell
from downloads import commands, deliver
from memory_settings import library


SETTINGS = dict(kind="action", cmd="settings")
FIRST = "https://reading.invalid/guide"
SECOND = "https://notes.invalid/"


def exercise(page, host):
    page.set_viewport_size(dict(width=560, height=360))
    # Let the resize handler close any existing panel before opening settings.
    page.evaluate("() => new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done)))")
    tabs = [dict(id=4, title="Pinned", url="https://pinned.invalid/", pinned=True),
            dict(id=8, title="Active", url="https://open.invalid/"),
            dict(id=9, title="New tab", url="")]
    state = dict(kind="state", revision=1, active=8, tabs=tabs, home=False, zoom=100)
    deliver(page, library(1, startup="new"), state, SETTINGS)
    panel = page.locator("#panel")
    mode = panel.locator("#startup")
    editor = panel.locator("#startupPages")
    save = panel.locator("#saveStartupPages")
    error = panel.locator("#startupPagesError")
    shortcut = "Meta+Enter" if host == "macos" else "Control+Enter"

    def sent(*expected):
        actual = commands(page)
        assert actual == list(expected), actual

    def reopen():
        if panel.is_visible():
            page.keyboard.press("Escape")
            expect(panel).to_be_hidden()
        deliver(page, SETTINGS)
        sent()

    def choose():
        mode.select_option("pages")
        expect(editor).to_be_focused()
        expect(editor).to_have_value("")
        expect(panel.locator("#startupPagesNote")).to_be_visible()
        expect(panel.locator("#startupNote")).to_be_hidden()
        sent()

    def pending(addresses):
        sent(dict(cmd="startup", value="pages", pages=addresses))
        expect(mode).to_be_disabled()
        expect(save).to_be_disabled()
        expect(editor).not_to_be_editable()
        save.evaluate("button => button.click()")
        sent()

    def accept(revision, addresses):
        deliver(page, library(revision, startup="pages", startup_pages=addresses),
                dict(kind="startupResult", ok=True))
        expect(panel.locator("#startupPagesStatus")).to_have_text("Startup pages saved.")
        reopen()
        expect(mode).to_have_value("pages")
        expect(editor).to_have_value("\n".join(addresses))
        expect(editor).to_be_editable()
        expect(save).to_be_enabled()
        expect(error).to_be_hidden()

    expect(mode).to_have_accessible_name("On startup")
    expect(mode).to_have_value("new")
    expect(editor).to_be_hidden()
    choose()
    # Enter creates a new line. Focus changes and closing the popup never save.
    editor.fill(FIRST)
    editor.press("End")
    editor.press("Enter")
    expect(editor).to_have_value(FIRST + "\n")
    editor.press("Tab")
    sent()
    reopen()
    expect(mode).to_have_value("new")
    choose()

    entries = [f"https://site-{i}.invalid/guide" for i in range(17)]
    invalid = ["", "  \n  ", "\n".join(entries), FIRST + "\n" + FIRST,
               SECOND + "\nHTTPS://NOTES.INVALID", "http://site.invalid/", "data:text/plain,example",
               "https://name@site.invalid/", FIRST + "?q=1", FIRST + "#section",
               FIRST + "/two words", FIRST + "\\other", FIRST + "/" + "é" * 510]
    for text in invalid:
        editor.fill(text)
        save.click()
        expect(error).to_have_attribute("role", "alert")
        expect(error).to_be_visible()
        expect(error).not_to_have_text("")
        expect(editor).to_have_value(text)
        sent()

    # The draft belongs to the open editor. Neither a new tab nor a library
    # refresh may replace it with stored settings or copy the current tab URLs.
    raw = "  " + FIRST + "  \n\n  HTTPS://NOTES.INVALID \n"
    editor.fill(raw)
    editor.evaluate("el => el.setSelectionRange(3, 8)")
    extra = dict(id=13, title="Background", url="https://background.invalid/")
    deliver(page, dict(state, revision=2, tabs=[*tabs, extra]),
            library(2, startup="new", reduce_background_memory=True))
    expect(mode).to_have_value("pages")
    expect(editor).to_have_value(raw)
    expect(editor).to_be_focused()
    assert editor.evaluate("el => [el.selectionStart, el.selectionEnd]") == [3, 8]
    assert page.evaluate("db.startup") == "new"
    sent()

    # The native host validates storage and returns the canonical URL list.
    requested = [FIRST, "HTTPS://NOTES.INVALID"]
    save.click()
    pending(requested)
    failure = "Could not save startup pages."
    if host == "windows":
        # Windows sends the previous library before reporting a failed write.
        deliver(page, library(3, startup="new", startup_pages=[]))
    deliver(page, dict(kind="startupResult", ok=False, error=failure))
    expect(error).to_have_text(failure)
    expect(error).to_be_visible()
    expect(mode).to_be_enabled()
    expect(mode).to_have_value("pages")
    expect(editor).to_be_focused()
    expect(editor).to_be_editable()
    expect(editor).to_have_value(raw)
    assert page.evaluate("db.startup") == "new"
    sent()
    editor.press(shortcut)
    pending(requested)
    accept(4, [FIRST, SECOND])

    # Test both count boundaries and a 1,024-byte simple path with short segments.
    editor.fill(SECOND)
    deliver(page, library(5, startup="pages", startup_pages=[FIRST, SECOND]))
    expect(editor).to_have_value(SECOND)
    sent()
    editor.press(shortcut)
    pending([SECOND])
    accept(6, [SECOND])
    prefix = SECOND + "topic/" * 166
    boundary = prefix + "x" * (1024 - len(prefix))
    assert len(boundary.encode()) == 1024
    addresses = [*entries[:15], boundary]
    editor.fill("\n".join(addresses))
    assert panel.evaluate("p => p.scrollWidth <= p.clientWidth + 1"), "Clipped settings"
    save.click()
    pending(addresses)
    accept(7, addresses)

    # Leaving the editor discards its draft and sends only the requested mode.
    editor.fill(FIRST)
    for revision, value in enumerate(("recover", "continue", "new"), 8):
        mode.select_option(value)
        sent(dict(cmd="startup", value=value))
        deliver(page, library(revision, startup=value, startup_pages=[]))
        expect(editor).to_be_hidden()
        expect(save).to_be_hidden()
        expect(mode).to_have_value(value)
        assert panel.locator("#startupNote").is_visible() == (value != "new")
        sent()
    reopen()
    choose()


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
                    print(engine.name, host, "startup pages PASS", flush=True)
            finally:
                browser.close()


if __name__ == "__main__":
    main()
