"""Exercise background link gestures in the offline shell on all three desktop bridges."""
import os

import psutil
from playwright.sync_api import expect, sync_playwright

from bookmark_folder import document, offline
from bookmarks import shell
from downloads import commands, deliver
from marked_tabs import fixture
from memory_settings import library


SAVED = dict(title='Atlas <b data-forged="1">A & B</b>', url="https://saved.invalid/a?x=1&y=2#notes")
NESTED = dict(title="Reference", url="http://manual.invalid/help", folders=["Study"])
VISIT = dict(title="Recent notes", url="https://recent.invalid/today", time=1700000000)
READ = dict(title="Read later", url="https://papers.invalid/abstract#part", read=False, time=1700000000)
PIN = dict(title="Shortcut", url="https://shortcut.invalid/")


def exercise(page, host):
    find, press = page.locator, page.keyboard.press
    address, query, panel = find("#address"), find("#query"), find("#panel")
    modifier = "Meta" if host == "macos" else "Control"
    tabs, revision = fixture(3), 0
    active = tabs[1]
    tabs[0]["pinned"] = True

    def publish(insert=None):
        nonlocal revision
        revision += 1
        controls = dict(revision=revision, active=active["id"], home=not active["url"],
                        back=bool(active["url"]), forward=False, zoom=100, reopen=False,
                        max=False, full=False, recovery=0)
        if insert:
            deliver(page, dict(kind="tabInserted", index=len(tabs) - 1, count=len(tabs),
                               tab=insert, **controls))
        else:
            deliver(page, dict(kind="state", tabs=tabs, **controls))

    def sent(*expected):
        actual = commands(page)
        assert actual == list(expected), (host, actual, expected)

    def focus(field):
        expect(field).to_be_focused()
        return field.evaluate("""el => [el.value, el.selectionStart, el.selectionEnd,
          el.getAttribute('aria-activedescendant'), panel, editing, state.active, current().url]""")

    def background(link, target, field, *, middle=False, full=False):
        before = focus(field)
        if middle:
            link.click(button="middle")
        else:
            link.click(modifiers=[modifier])
        sent(dict(cmd="openBackground", id=active["id"], url=target["url"]))
        after = focus(field)
        assert after == before, (host, "gesture", target["url"], before, after)
        # Native accepts the request and appends a sleeping row, without a dismiss.
        row = dict(id=70000 + len(tabs), title=target["title"], url=target["url"],
                   pinned=False, sleeping=True, busy=False, mute=False, icon="")
        tabs.append(row)
        publish(None if full else row)
        sent()
        after = focus(field)
        assert after == before, (host, "append", target["url"], before, after)
        assert page.evaluate("state.tabs.at(-1)") == row
        expect(find('#tabs [aria-selected="true"]')).to_have_attribute("data-tab", str(active["id"]))
        if len(tabs) <= 128:
            expect(find(f'#tabs .sleeping[data-tab="{row["id"]}"]')).to_have_count(1)

    bad = [dict(title="Malformed", url=value) for value in
           ("file:///sample", "javascript:void(0)", "not a link", "https://user@unsafe.invalid/")]
    snapshot = library(1, reading=[READ])
    snapshot["data"].update(stars=[SAVED, NESTED, *bad], history=[VISIT], pins=[PIN], show_bar=True)
    deliver(page, snapshot)
    publish()
    page.evaluate("() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")

    # Preserve a partially selected draft and the current page through a bar click.
    address.fill("unfinished address")
    press("Escape")
    address.evaluate("el => el.setSelectionRange(2, 8)")
    bar = find("#barlinks [data-go]").first
    background(bar.locator(".ellipsis"), SAVED, address)
    expect(address).to_have_value("unfinished address")
    assert not find("[data-forged]").count()
    # A duplicate ID in an otherwise valid append must not mutate this strip.
    duplicate = dict(tabs[-1], id=tabs[0]["id"])
    tabs.append(duplicate)
    publish(duplicate)
    tabs.pop()
    sent(dict(cmd="syncTabs"))
    assert page.evaluate("state.tabs.map(t => t.id)") == [t["id"] for t in tabs]
    publish()
    expect(address).to_be_focused()
    expect(address).to_have_value("unfinished address")
    bar.click(modifiers=[modifier, "Shift"])
    sent(dict(cmd="open", url=SAVED["url"]))
    bar.click()
    sent(dict(cmd="go", url=SAVED["url"]))

    find("#barlinks [data-folder]").click()
    link = find("#folderRows [data-go]")
    background(link, NESTED, find("#openFolder"), middle=True, full=True)
    link.click(button="middle", modifiers=["Shift"])
    sent(dict(cmd="open", url=NESTED["url"]))
    expect(panel).to_be_hidden()

    # Nested edit/remove controls must not inherit the enclosing row's URL.
    find("#allstars").click()
    field = find("#filter")
    field.fill("atlas")
    for action in ('[data-action="editBookmark"]', "[data-remove]"):
        find("#rows " + action).click(button="middle")
        sent()
    field.focus()
    background(find("#rows [data-go] span"), SAVED, field)
    field.fill("malformed")
    for i in range(len(bad)):
        find("#rows [data-go] span").nth(i).click(modifiers=[modifier])
        sent()
    press("Escape")

    deliver(page, dict(kind="action", cmd="history"))
    field.fill("recent")
    background(find("#rows [data-go] small"), VISIT, field, middle=True)
    find("#rows [data-go] span").click(modifiers=[modifier, "Shift"])
    sent(dict(cmd="open", url=VISIT["url"]))
    expect(panel).to_be_hidden()
    deliver(page, dict(kind="action", cmd="readingList"))
    field = find("#readingFilter")
    field.fill("later")
    background(find("#readingRows [data-go]"), READ, field, full=True)
    expect(find("#readingCount")).to_have_text("Unread: 1")
    find("#readingRows [data-go]").click()
    sent(dict(cmd="go", url=READ["url"]))
    expect(panel).to_be_hidden()

    # Scope result handlers must not bubble to the shared data-go handler.
    for scope, item in (("bookmarks", SAVED), ("reading", READ), ("history", VISIT)):
        address.fill("@" + scope + " " + item["title"].split()[0])
        # Use a known caret position independent of fill/ArrowDown platform behavior.
        address.evaluate("el => el.setSelectionRange(el.value.length, el.value.length)")
        press("ArrowDown")
        chosen = find("#scopeResults [aria-selected=true]")
        background(chosen, item, address, middle=scope == "history")
        expect(chosen).to_have_attribute("data-go", item["url"])
        if scope == "bookmarks":
            chosen.click(modifiers=[modifier, "Shift"])
        else:
            press("Alt+Enter")
        sent(dict(cmd="open", url=item["url"]))
        expect(panel).to_be_hidden()

    # Only resolved suggestions qualify. Raw search text still goes through open.
    address.fill("Atlas")
    background(panel.locator("[data-go]").nth(1), SAVED, address)
    panel.locator("[data-go]").first.click(modifiers=[modifier])
    sent(dict(cmd="open", url="Atlas"))
    address.fill("https://typed.invalid/")
    press("Alt+Enter")
    sent(dict(cmd="open", url="https://typed.invalid/"))

    # On Home, use the new active identity and cross the virtual strip threshold.
    tabs = fixture(128)
    active = tabs[0]
    active.update(title="New tab", url="")
    publish()
    query.fill("a draft on Home")
    press("Escape")
    background(find("#pins [data-go] .orb"), PIN, query, middle=True)
    expect(query).to_have_value("a draft on Home")
    assert 0 < find("#tabs [data-tab]").count() < 128
    query.fill("@reading later")
    background(find("#scopeResults [data-go]"), READ, query)
    press("Alt+Enter")
    sent(dict(cmd="open", url=READ["url"]))
    assert page.evaluate("db.reading") == [READ]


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
                    print(engine.name, host, "background links PASS", flush=True)
            finally:
                browser.close()


if __name__ == "__main__":
    main()
