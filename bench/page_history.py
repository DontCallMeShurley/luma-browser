"""Exercise the per-page Back and Forward menus on three offline shell bridges."""
import json
import os

import psutil
from playwright.sync_api import expect, sync_playwright

from bookmark_folder import document, offline
from bookmarks import ROOT, shell
from downloads import commands, deliver
from memory_settings import library


TAB = dict(id=7, title="Active", url="https://active.invalid/", busy=False, pinned=False,
           sleeping=False, mute=False, icon="")
OTHER = dict(TAB, id=9, url="https://other.invalid/")
CONTROLS = dict(revision=1, active=7, back=True, forward=True, home=False, max=False,
                full=False, recovery=0, zoom=100, reopen=False)
STATE = dict(CONTROLS, kind="state", tabs=[TAB, OTHER])


def entry(offset):
    return dict(offset=offset, host=f"site-{abs(offset)}.invalid", title=f"Page {abs(offset)}")


def exercise(page):
    find, press = page.locator, page.keyboard.press
    back, forward = find("#back"), find("#forward")
    menu, status = find("#pageHistory"), find("#pageHistoryStatus")
    rows = find('#pageHistoryRows [role="menuitem"]')
    history = find("#pageHistoryAll")
    latest = 0
    page.set_viewport_size(dict(width=480, height=320))
    page.evaluate("() => new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done)))")
    deliver(page, library(1), STATE)

    def sent(*expected):
        actual = commands(page)
        assert actual == list(expected), actual

    def show(direction="back", key=None, replaces=None):
        nonlocal latest
        button = find("#" + direction)
        if key:
            button.press(key)
        else:
            button.click(button="right")
        packets = commands(page)
        if replaces:
            assert packets.pop(0) == dict(cmd="dismissPageHistory", **replaces)
        packet, = packets
        rid = packet["requestId"]
        assert type(rid) is int and latest < rid < 2**53
        latest = rid
        request = dict(id=7, requestId=rid, direction=direction)
        assert packet == dict(cmd="pageHistory", **request)
        expect(menu).to_have_attribute("data-direction", direction)
        expect(button).to_have_attribute("aria-expanded", "true")
        expect(find("#pageHistoryRows")).to_have_attribute("aria-busy", "true")
        expect(status).to_be_visible()
        expect(rows).to_have_count(0)
        return request

    def reply(request, items, ok=True):
        deliver(page, dict(kind="pageHistory", **request, items=items, ok=ok))

    def dismissed(request):
        sent(dict(cmd="dismissPageHistory", **request))
        expect(menu).to_have_count(0)
        assert find("#" + request["direction"]).get_attribute("aria-expanded") is None

    def fits():
        assert menu.evaluate("""el => {
          const p = el.parentNode, b = p.getBoundingClientRect();
          const inside = node => {
            const r = node.getBoundingClientRect();
            return node.contains(document.elementFromPoint(r.x+r.width/2, r.y+r.height/2));
          };
          return b.left >= 0 && b.right <= innerWidth && b.top >= 0 && b.bottom <= innerHeight &&
            p.scrollHeight <= p.clientHeight+1 && p.scrollWidth <= p.clientWidth+1 &&
            inside(document.activeElement) && inside(el.querySelector("#pageHistoryAll"));
        }"""), "Menu overflow or unreachable action"

    back.click()
    forward.click()
    sent(dict(cmd="back"), dict(cmd="forward"))
    for state in (dict(STATE, home=True, tabs=[dict(TAB, url=""), OTHER]),
                  dict(STATE, tabs=[dict(TAB, busy=True), OTHER]), dict(STATE, back=False, forward=False)):
        deliver(page, state)
        for origin in (back, forward):
            origin.dispatch_event("contextmenu")
        sent()
        expect(menu).to_have_count(0)
    deliver(page, STATE)

    old = show()
    press("Escape")
    dismissed(old)
    expect(back).to_be_focused()
    pending = show()
    replacement = show("forward", replaces=pending)
    reply(pending, [entry(-1)])
    expect(rows).to_have_count(0)
    press("Escape")
    dismissed(replacement)
    request = show(key="Alt+ArrowDown")
    for stale in (old, dict(request, id=9), dict(request, direction="forward")):
        reply(stale, [entry(-1)])
    expect(rows).to_have_count(0)
    expect(status).to_have_text("Loading…")
    title = '<b data-fake="1">First & last</b>'
    reply(request, [dict(entry(-1), title=title), dict(entry(-3), title=""), entry(-12)])
    reply(request, [entry(-2)])
    expect(rows).to_have_count(3)
    expect(rows.first).to_be_focused()
    expect(rows.first).to_contain_text(title)
    expect(rows.first.locator("small")).to_have_text("site-1.invalid")
    expect(rows.nth(1)).to_have_text("site-3.invalid")
    assert not menu.locator("[data-go], [data-fake], a").count()
    for key, index in (("End", 2), ("Home", 0), ("ArrowDown", 1), ("ArrowUp", 0), ("ArrowDown", 1)):
        press(key)
        expect(rows.nth(index)).to_be_focused()
    press("Enter")
    sent(dict(cmd="jumpHistory", **request, offset=-3))
    expect(menu).to_have_count(0)
    request = show("forward", "ContextMenu")
    reply(request, [entry(2), entry(5)])
    rows.last.click()
    sent(dict(cmd="jumpHistory", **request, offset=5))

    for items, ok in (([], False), ([entry(-1)], True), ([entry(1), entry(1)], True),
                      ([entry(13)], True), ([dict(entry(2), host="")], True)):
        request = show("forward", "Shift+F10")
        reply(request, items, ok)
        expect(status).to_have_text("Could not load page history.")
        expect(rows).to_have_count(0)
        press("Escape")
        dismissed(request)
        expect(forward).to_be_focused()
    request = show("forward")
    reply(request, [])
    expect(status).to_have_text("No later pages")
    history.click()
    dismissed(request)
    expect(find("#groupHistory")).to_be_visible()
    press("Escape")

    # Title changes and background loads preserve the list. Active navigation,
    # tab switches and history removal invalidate even a detached old button.
    for packet in (dict(CONTROLS, kind="selection", active=9),
                   dict(CONTROLS, kind="tabUpdated", index=0, revision=2, tab=dict(TAB, busy=True)),
                   dict(STATE, tabs=[dict(TAB, url="https://changed.invalid/"), OTHER]),
                   dict(kind="historyUpdated", historyRevision=2, history=[]), library(2),
                   dict(kind="dismiss")):
        deliver(page, STATE)
        request = show()
        reply(request, [entry(-1)])
        old_row = rows.first.element_handle()
        deliver(page, dict(STATE, tabs=[dict(TAB, title="Changed"), dict(OTHER, busy=True)]))
        expect(rows).to_have_count(1)
        deliver(page, packet)
        dismissed(request)
        old_row.evaluate("el => el.click()")
        reply(request, [entry(-2)])
        sent()
        expect(menu).to_have_count(0)

    for lang in ("es", "ru"):
        labels = json.loads((ROOT / "locales" / f"{lang}.json").read_text(encoding="utf-8"))
        deliver(page, dict(kind="locale", locale=lang, labels=labels), STATE)
        request = show("forward")
        expect(status).to_have_text(labels["Loading…"])
        reply(request, [dict(entry(i), title="Wide " * 40) for i in range(1, 13)])
        expect(find("#pageHistoryRows")).to_have_accessible_name(labels["Later pages"])
        expect(history).to_have_text(labels["Show full history"])
        expect(rows).to_have_count(12)
        fits()
        press("End")
        expect(rows.last).to_be_focused()
        fits()
        press("Escape")
        dismissed(request)
        expect(forward).to_be_focused()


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
                        exercise(page)
                    print(engine.name, host, "page history PASS", flush=True)
            finally:
                browser.close()


if __name__ == "__main__":
    main()
