"""Offline Recently closed checks for the WebView2 and WebKit shell bridges."""
import json
import os

import psutil
from playwright.sync_api import expect, sync_playwright

from bookmarks import ROOT, shell
from downloads import commands, deliver
from tabs import BRIDGE


URL = "https://duplicate.invalid/notes"
SPECIAL = 'https://special.invalid/<i data-fake="1">Café</i>?v=1&b=2'
URLS = [URL, SPECIAL, URL] + ["https://example.invalid/" + str(i) for i in range(3, 30)]
STATE = dict(kind="state", active=1, revision=1, home=False, zoom=100, back=True,
             forward=False, full=False, max=False, recovery=0, reopen=True,
             tabs=[dict(id=1, title="Active", url="https://active.invalid/")])
LIBRARY = dict(kind="library", revision=1, historyRevision=1,
               data=dict(stars=[], history=[], pins=[], show_bar=False, theme="system", engine="Google"))


def filter_controls(page):
    field = page.locator("#recentFilter")
    press = page.keyboard.press
    # These edits match every row. Repeated writes also disturb live-region announcements.
    assert page.evaluate("""() => {
        const watch = new MutationObserver(() => {});
        watch.observe($("#recentRows"), {attributes:true, childList:true, subtree:true});
        watch.observe($("#recentStatus"), {characterData:true, childList:true, subtree:true});
        const field = $("#recentFilter");
        for (const text of ["h", "Ht", "https", " HTTPS:// ", ""]) {
            field.value = text;
            field.dispatchEvent(new Event("input", {bubbles:true}));
        }
        const count = watch.takeRecords().length;
        watch.disconnect();
        return count;
    }""") == 0, "Unchanged search matches rewrote buttons or status"

    page.locator("#recentRows").evaluate("""el => {
        el.scrollTop = el.scrollHeight;
        return new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done)));
    }""")
    field.fill("https")
    expect(page.locator("#recentRows button").first).to_be_in_viewport(ratio=0.99)
    field.fill("example.invalid")
    matches = page.locator("#recentRows button:visible")
    press("ArrowDown")
    expect(matches.first).to_be_focused()
    step = matches.first.evaluate("el => Math.floor(el.parentElement.clientHeight / el.offsetHeight)")
    assert step >= 3, "Compact results should fit three complete addresses"
    press("PageDown")
    expect(matches.nth(step)).to_be_focused()
    expect(matches.nth(step)).to_be_in_viewport(ratio=0.99)
    press("PageUp")
    expect(matches.first).to_be_focused()
    press("End")
    press("PageDown")
    expect(matches.last).to_be_focused()
    press("ArrowDown")
    expect(field).to_be_focused()
    expect(matches.first).to_be_in_viewport(ratio=0.99)
    field.fill("")
    assert not commands(page)


def exercise(page, host):
    deliver(page, LIBRARY, STATE)
    menu = page.locator("#menu")
    field = page.locator("#recentFilter")
    rows = page.locator("#recentRows button:visible")
    status = page.locator("#recentStatus")
    press = page.keyboard.press
    last = 0

    def request():
        nonlocal last
        packet, = commands(page)
        assert set(packet) == {"cmd", "requestId"}, "Search text must stay in the local panel"
        assert packet["cmd"] == "recentTabs" and type(packet["requestId"]) is int
        assert last < packet["requestId"] < 2**53
        last = packet["requestId"]
        return last

    def show(source="menu"):
        if source == "menu":
            menu.click()
        else:
            deliver(page, dict(kind="action", cmd=source))
        page.locator('#panel [data-action="recentTabs"]').click()
        expect(field).to_be_focused()
        expect(field).to_have_value("")
        return request()

    def reply(rid, revision, urls):
        deliver(page, dict(kind="recentTabs", requestId=rid, revision=revision, urls=urls))
        assert not commands(page), "Reply started a request loop"

    def fits():
        assert page.evaluate("""() => {
            const r = pop.getBoundingClientRect(), input = $("#recentFilter").getBoundingClientRect();
            const results = $("#recentRows");
            return r.left >= 0 && r.right <= innerWidth && r.top >= 0 && r.bottom <= innerHeight &&
                input.top >= r.top && input.bottom <= r.bottom && pop.scrollWidth <= pop.clientWidth + 1 &&
                pop.scrollHeight <= pop.clientHeight + 1 && results.scrollWidth <= results.clientWidth + 1;
        }"""), "Clipped or overflowing popover"

    menu.click()
    reopen = page.locator('[data-action="reopen"]')
    expect(reopen.locator("kbd")).to_have_text("⇧⌘T" if host == "macos" else "Ctrl+Shift+T")
    reopen.click()
    assert commands(page) == [{"cmd": "reopen"}]

    rid = show()
    for revision, urls in [(0, URLS), (1.5, URLS), (1, URLS + [URL]), (1, [None]),
                           (1, ["file:///local"]), (1, ["https://u:p@example.invalid/"])]:
        reply(rid, revision, urls)
        assert rows.count() == 0
    reply(rid, 2, URLS)
    expect(rows).to_have_count(30)
    fits()
    expect(rows.nth(1)).to_contain_text(SPECIAL)
    assert not page.locator("#recentRows [data-fake], #recentRows [data-go]").count()
    filter_controls(page)
    press("ArrowDown")
    expect(rows.first).to_be_focused()
    press("End")
    expect(rows.last).to_be_focused()
    press("Home")
    press("ArrowUp")
    expect(field).to_be_focused()
    field.fill("missing")
    expect(status).to_have_text("No matches")
    press("Enter")
    assert not commands(page)
    field.fill("DUPLICATE")
    expect(rows).to_have_count(2)
    press("ArrowUp")
    expect(rows.last).to_be_focused()
    deliver(page, STATE)
    same = request()
    press("Enter")
    assert not commands(page), "Stale row opened while awaiting a refresh"
    reply(same, 2, URLS)
    expect(rows.last).to_be_focused()
    press("Enter")
    assert commands(page) == [dict(cmd="reopenRecent", revision=2, index=2)]
    expect(field).to_have_count(0)

    # Search both lists with the same query without losing the open-tab filter.
    deliver(page, dict(kind="action", cmd="tabs"))
    source, mode = page.locator("#filter"), page.locator("#tabFilterMode")
    recent = page.locator('#panel [data-action="recentTabs"]')
    back = page.locator('#recentTabs [data-action="tabs"]')
    mode.select_option("sleeping")
    source.fill("DuPLicAte")
    recent.click()
    rid = request()
    expect(field).to_be_focused()
    expect(field).to_have_value("DuPLicAte")
    expect(back).to_have_accessible_name("Search tabs")
    reply(rid, 2, URLS)
    expect(rows).to_have_count(2)
    fits()
    field.fill("special")
    expect(rows).to_have_count(1)
    detached = page.locator("#recentTabs").element_handle()
    back.press("Enter")
    expect(source).to_be_focused()
    expect(source).to_have_value("DuPLicAte")
    expect(mode).to_have_value("sleeping")
    assert detached.evaluate("el => !el.tabSearch && !el.querySelector('input').value")
    assert not commands(page)

    # An accelerator can return before the native list arrives. Never put the
    # query into HTML as markup, or let a late reply overwrite the active panel.
    unsafe_text = '"><i data-fake>café</i>'
    source.fill(unsafe_text)
    recent.click()
    old = request()
    expect(field).to_have_value(unsafe_text)
    deliver(page, dict(kind="action", cmd="tabs"))
    reply(old, 2, URLS)
    expect(source).to_have_value(unsafe_text)
    expect(mode).to_have_value("sleeping")
    expect(page.locator("#panel [data-fake]")).to_have_count(0)
    press("Escape")

    old = show("tabs")
    press("Escape")
    expect(page.locator("#tabmenu")).to_be_focused()
    rid = show("history")
    expect(back).to_have_count(0)
    reply(old, 3, URLS)
    reply(rid, 1, URLS)
    expect(rows).to_have_count(0)
    reply(rid, 3, URLS)
    field.fill("café")
    field.evaluate("el => el.dispatchEvent(new KeyboardEvent('keydown', {key:'Enter',bubbles:true,isComposing:true}))")
    assert not commands(page)
    press("Enter")
    assert commands(page) == [dict(cmd="reopenRecent", revision=3, index=1)]

    # A lost reply and late replies from a previous stack must not block the newest response.
    rid = show()
    reply(rid, 4, URLS)
    old_row = rows.first.element_handle()
    field.fill("duplicate")
    selection = dict(STATE, kind="selection")
    selection.pop("tabs")
    deliver(page, selection)
    request()
    deliver(page, dict(kind="historyPush", historyRevision=2, visit=dict(title="Visit", url="https://visit.invalid/", time=1)))
    old = request()
    deliver(page, dict(kind="historyUpdated", historyRevision=3, history=[]))
    rid = request()
    expect(rows).to_have_count(0)
    reply(rid, 5, [SPECIAL, URL])
    reply(old, 4, URLS)
    expect(field).to_have_value("duplicate")
    expect(rows).to_have_count(1)
    old_row.evaluate("el => el.click()")
    assert not commands(page)
    rows.first.click()
    assert commands(page) == [dict(cmd="reopenRecent", revision=5, index=1)]

    rid = show()
    reply(rid, 5, [SPECIAL, URL])
    field.fill("special")
    detached = page.locator("#recentTabs").element_handle()
    deliver(page, LIBRARY)
    rid = request()
    expect(rows).to_have_count(0)
    reply(rid, 6, [SPECIAL])
    expect(rows).to_have_count(1)
    deliver(page, dict(kind="dismiss"))
    assert detached.evaluate("""el => !el.isConnected && !el.querySelector("input").value &&
        !el.querySelector("#recentRows").childElementCount""")
    assert page.evaluate("!document.body.innerText.includes('special.invalid') && !JSON.stringify([db,state]).includes('special.invalid')")

    deliver(page, dict(STATE, reopen=False))
    for lang in ("en", "ru", "es"):
        labels = {} if lang == "en" else json.loads((ROOT / "locales" / (lang + ".json")).read_text("utf-8"))
        deliver(page, dict(kind="locale", locale=lang, labels=labels))
        rid = show("tabs")
        expect(back).to_have_accessible_name(labels.get("Search tabs", "Search tabs"))
        reply(rid, 7, [])
        expect(status).to_have_text(labels.get("No recently closed tabs", "No recently closed tabs"))
        fits()
        press("Enter")
        assert not commands(page)
        page.locator('#recentTabs [data-action="hide"]').click()
        reply(rid, 7, URLS)
        expect(field).to_have_count(0)


def main():
    if os.name == "nt":
        psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    source = shell(None).replace("<script>", "<script>" + BRIDGE, 1)
    with sync_playwright() as p:
        for engine, host in [(p.chromium, "windows"), (p.webkit, "linux"), (p.webkit, "macos")]:
            browser = engine.launch(headless=True)
            try:
                errors = []
                context = browser.new_context(offline=True, accept_downloads=False, service_workers="block",
                                              locale="en-US", viewport={"width": 640, "height": 350})
                context.route("**/*", lambda route: route.abort())
                page = context.new_page()
                page.set_default_timeout(4000)
                page.on("pageerror", lambda exc: errors.append(str(exc)))
                page.on("request", lambda _: errors.append("Unexpected network request"))
                page.evaluate("h => window.engine = h", host)
                page.set_content(source.replace('const platform = "windows";', f'const platform = "{host}";'))
                exercise(page, host)
                assert not errors, errors
                print(engine.name, host, "recent tabs PASS", flush=True)
            finally:
                browser.close()


if __name__ == "__main__":
    main()
