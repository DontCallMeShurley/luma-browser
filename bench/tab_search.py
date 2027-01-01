"""Offline tab search regressions. Run with Python 3.11+ and Playwright."""
import os

import psutil
from playwright.sync_api import expect, sync_playwright

from bookmarks import shell
from downloads import commands, deliver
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


def previous_tab(page, host):
    press = page.keyboard.press
    field, mode = page.locator("#filter"), page.locator("#tabFilterMode")
    previous = page.locator("#previousTab")
    shortcut = "Meta+Enter" if host == "macos" else "Control+Enter"
    tabs = [dict(id=i, title=f"Page {i}", url=f"https://site-{i}.invalid/", pinned=False, busy=False,
                 sleeping=False, icon="", mute=False) for i in (101, 202, 303)]

    def publish(kind, active, revision=1, **fields):
        deliver(page, dict(kind=kind, revision=revision, active=active, back=False, forward=False,
                           max=False, full=False, home=False, zoom=100, recovery=0, reopen=False, **fields))

    def search():
        deliver(page, dict(kind="action", cmd="tabs"))
        expect(field).to_be_focused()

    publish("state", 202, tabs=tabs)
    search()
    expect(previous).to_have_count(0)
    press(shortcut)
    assert not commands(page)

    # The previous selection is neither the first row nor a second result.
    publish("selection", 303)
    expect(previous).to_have_attribute("aria-keyshortcuts", shortcut)
    expect(previous).to_have_accessible_name(previous.get_attribute("title"))
    assert "Previous tab · Page 202" in previous.get_attribute("title")
    assert page.locator("#rows [data-select]").evaluate_all(
        "rows => rows.map(row => +row.dataset.select)") == [101, 202, 303]
    field.fill("Page")
    expect(previous).to_have_count(0)
    press(shortcut)
    field.fill("")
    mode.select_option("pinned")
    expect(previous).to_have_count(0)
    field.focus()
    press(shortcut)
    mode.select_option("all")
    field.focus()
    field.evaluate("""(el, mac) => el.dispatchEvent(new KeyboardEvent("keydown",
        {key:"Enter", bubbles:true, ctrlKey:!mac, metaKey:mac, isComposing:true}))""", host == "macos")
    assert not commands(page)
    press("Enter")
    assert commands(page) == [dict(cmd="select", id=101)]

    # Change active ID only when the host confirms a selection.
    search()
    press(shortcut)
    assert commands(page) == [dict(cmd="select", id=202)]
    publish("selection", 202)
    search()
    previous.click()
    assert commands(page) == [dict(cmd="select", id=303)]
    publish("selection", 303)
    search()
    old = previous.element_handle()
    publish("selection", 101)
    old.evaluate("el => el.click()")
    tabs[2].update(title='<b data-fake>Sleeping</b>', sleeping=True)
    publish("tabUpdated", 101, 2, index=2, tab=tabs[2])
    expect(previous).to_contain_text(tabs[2]["title"])
    expect(previous.locator("[data-fake]")).to_have_count(0)
    assert "Loads when selected" in previous.get_attribute("title")
    assert not commands(page), "Opening search woke a background tab"

    # Reject stale updates, find the target by ID after a reorder, and
    # retire both mouse and keyboard actions when the target disappears.
    publish("tabRemoved", 101, 4, id=303, index=2, count=2)
    expect(previous).to_have_count(0)
    assert commands(page) == [dict(cmd="syncTabs")]
    publish("state", 101, 5, tabs=[tabs[2], *tabs[:2]])
    expect(previous).to_contain_text(tabs[2]["title"])
    previous.focus()
    removed = previous.element_handle()
    publish("tabRemoved", 101, 6, id=303, index=0, count=2)
    expect(previous).to_have_count(0)
    expect(field).to_be_focused()
    removed.evaluate("el => el.click()")
    press(shortcut)
    assert not commands(page)
    press("Escape")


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
                previous_tab(page, host)
                assert not errors, errors
                print(engine.name, browser.version, host, "PASS", flush=True)
            finally:
                browser.close()


if __name__ == "__main__":
    main()
