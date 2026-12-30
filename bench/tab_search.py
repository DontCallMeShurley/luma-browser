"""Offline tab search regressions. Run with Python 3.11+ and Playwright."""
import os

import psutil
from playwright.sync_api import expect, sync_playwright

from bookmarks import shell
from downloads import commands
from tabs import BRIDGE


FIXTURE = """() => {
  window.testTabs = Array.from({length: 5000}, (_, i) => ({
    id: 12000 - i * 2, pinned: i < 2, sleeping: i > 5, busy: false, mute: i === 1, icon: "",
    title: (i < 160 || i === 4999 ? "Tagged " : "") + 'Tab <b>' + i + '</b> & "label"',
    url: "https://site-" + i + ".invalid/"
  }));
  window.updateTabs = () => deliver({kind: "state", active: testTabs[0].id, home: false,
    zoom: 100, tabs: testTabs.map(tab => ({...tab}))});
  deliver({kind: "library", revision: 1, data: {stars: [], pins: [], history: [],
           show_bar: false, theme: "system", engine: "Google", locale: "en", startup: "new"}});
  updateTabs();
}"""


def exercise(page):
    page.evaluate(FIXTURE)
    field = page.locator("#filter")
    more = page.get_by_role("button", name="Show more tabs", exact=True)
    rows = page.locator("#rows [data-select]")
    close = page.locator("#rows [data-close]")
    press = page.keyboard.press

    def count(n):
        assert rows.count() == close.count() == n, "Unexpected tab batch"

    page.locator("#tabmenu").click()
    count(80)
    expect(field).to_be_focused()
    expect(more).to_be_visible()
    expect(rows.first).to_contain_text('Tagged Tab <b>0</b> & "label"')
    assert not page.locator("#rows b").count(), "Tab titles must remain text"
    assert page.evaluate("pop.scrollWidth <= pop.clientWidth + 1"), "Horizontal overflow"

    field.fill("tAgGeD")
    count(80)
    page.evaluate("""() => {
      window.originalField = $("#filter");
      originalField.setSelectionRange(1, 4, "backward");
      pop.scrollTop = 180;
      updateTabs();
    }""")
    assert page.evaluate("""document.activeElement === originalField && originalField.value === "tAgGeD" &&
        originalField.selectionStart === 1 && originalField.selectionEnd === 4 && pop.scrollTop === 180""")
    press("ArrowDown")
    expect(rows.first).to_be_focused()
    press("ArrowUp")
    expect(field).to_be_focused()
    more.click()
    count(160)
    expect(rows.nth(80)).to_be_focused()

    # Shift the focused match within the expanded page and change its title.
    page.evaluate("""() => {
      window.beforeScroll = pop.scrollTop;
      [testTabs[80], testTabs[81]] = [testTabs[81], testTabs[80]];
      testTabs[81].title = "Tagged updated";
      updateTabs();
    }""")
    count(160)
    expect(rows.nth(81)).to_be_focused()
    expect(rows.nth(81)).to_contain_text("Tagged updated")
    assert page.evaluate("beforeScroll > 0 && pop.scrollTop === beforeScroll")
    close.nth(81).focus()
    page.evaluate("updateTabs()")
    expect(close.nth(81)).to_be_focused()
    press("Enter")
    assert commands(page) == [{"cmd": "close", "id": 11840}]
    page.evaluate("() => { testTabs.splice(81, 1); updateTabs(); }")
    count(160)
    expect(close.nth(81)).to_be_focused()
    expect(more).to_be_hidden()

    field.fill("")
    count(80)
    rows.last.focus()
    press("ArrowDown")
    count(160)
    expect(rows.nth(80)).to_be_focused()
    press("ArrowUp")
    expect(rows.nth(79)).to_be_focused()
    press("Enter")
    assert commands(page) == [{"cmd": "select", "id": 11842}]
    expect(field).to_have_count(0)

    # The native accelerator sends the same command from the address bar and page.
    mac = page.evaluate('document.documentElement.dataset.platform === "macos"')
    menu = page.locator("#tabmenu")
    expect(menu).to_have_attribute("aria-keyshortcuts", ("Meta" if mac else "Control") + "+Shift+A")
    expect(menu).to_have_attribute("title", "Search tabs (" + ("⇧⌘A" if mac else "Ctrl+Shift+A") + ")")
    page.locator("#address").focus()
    for opened in (True, False, True):
        page.evaluate("deliver({kind:'action',cmd:'tabs'})")
        if opened:
            expect(field).to_be_focused()
        else:
            expect(field).to_have_count(0)
    press("Escape")
    expect(field).to_have_count(0)
    page.evaluate("deliver({kind:'action',cmd:'tabs'})")
    field.fill("absent term")
    count(0)
    press("Enter")
    expect(field).to_be_focused()
    assert not commands(page)
    field.fill("SITE-4999.INVALID")
    count(1)
    expect(more).to_be_hidden()
    field.evaluate("""el => el.dispatchEvent(new KeyboardEvent("keydown",
        {key: "Enter", bubbles: true, isComposing: true}))""")
    assert not commands(page), "IME composition triggered a selection"
    press("Enter")
    assert commands(page) == [{"cmd": "select", "id": 2002}]
    expect(field).to_have_count(0)


def main():
    if os.name == "nt":
        psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    source = shell(None).replace("<script>", "<script>" + BRIDGE, 1)
    with sync_playwright() as p:
        for engine, host in [(p.chromium, "windows"), (p.webkit, "linux"), (p.webkit, "macos")]:
            errors = []
            browser = engine.launch(headless=True)
            try:
                context = browser.new_context(offline=True, accept_downloads=False, service_workers="block",
                                              locale="en-US", viewport={"width": 780, "height": 520})
                context.route("**/*", lambda route: route.abort())
                page = context.new_page()
                page.set_default_timeout(5000)
                page.on("pageerror", lambda exc: errors.append(str(exc)))
                page.on("request", lambda _: errors.append("Unexpected network request"))
                page.evaluate("h => window.engine = h", host)
                page.set_content(source.replace('const platform = "windows";', f'const platform = "{host}";'))
                assert page.evaluate("document.documentElement.dataset.platform") == host
                exercise(page)
                assert not errors, errors
                print(engine.name, browser.version, host, "PASS", flush=True)
            finally:
                browser.close()


if __name__ == "__main__":
    main()
