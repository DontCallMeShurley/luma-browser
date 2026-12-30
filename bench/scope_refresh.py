"""Offline regression checks for live @history and @bookmarks results."""
import os

import psutil
from playwright.sync_api import expect, sync_playwright

from bookmark_folder import document, offline
from bookmarks import shell
from downloads import commands, deliver


def records(kind):
    count = 5000 if kind == "bookmarks" else 400
    rows = [dict(title=f"Entry {i}", url=f"https://{kind}.invalid/{i}", time=1700000000 - i)
            for i in range(count)]
    for i in range(6):
        rows[i]["title"] = f'Anchorage {i} <b data-fake="1">Café & notes</b>'
    rows[6]["title"] = "Ancestor"
    rows[-2]["title"] = "Anchor point"
    if kind == "bookmarks":
        rows[-1]["folders"] = ["Archive", "Anchored <i data-fake>log</i>"]
    else:
        rows[-1]["url"] += "?page=anchored"
    for i, url in enumerate(("javascript:void(0)", "https://user@private.invalid/", "https://", "file:///"), 10):
        rows[i].update(title="Unsafe target", url=url)
    return rows


def urls(locator):
    return locator.evaluate_all("rows => rows.map(el => el.dataset.go)")


def exercise(page, kind, selector, revision):
    stars = kind == "bookmarks"
    entries = records(kind)
    data = dict(stars=entries if stars else [], history=[] if stars else entries, pins=[],
                show_bar=False, show_pins=False, engine="Google", theme="system", locale="en")

    def publish(number):
        deliver(page, dict(kind="library", revision=number, historyRevision=number, data=data))

    publish(revision)
    field = page.locator(selector)
    results = page.locator(f'#scopeResults[data-scope="{kind}"]')
    links = results.locator("[data-go]")
    marked = results.locator('[aria-selected="true"]')
    more = results.locator("#scopeMore")
    prefix = f"@{kind} "
    press = page.keyboard.press
    first = [e["url"] for e in entries[:6]]

    def check(expected, extra=False):
        expect(field).to_be_focused()
        expect(field).to_have_attribute("aria-controls", "scopeResults")
        expect(results).to_have_accessible_name(kind.title())
        assert urls(links) == expected and bool(more.count()) == extra, field.input_value()
        assert not marked.count() and field.get_attribute("aria-activedescendant") is None
        assert not results.locator("[data-fake]").count()
        assert not commands(page)

    # Identical first six rows, a changing filter, and then an exact six-hit boundary.
    field.fill(prefix + "Anc")
    press("ArrowUp")
    expect(more).to_have_attribute("aria-selected", "true")
    for char in "hor":
        page.keyboard.type(char)
        check(first, True)
    expect(links.first).to_contain_text(entries[0]["title"])
    more.click()
    expect(page.locator("#filter")).to_have_value("Anchor")
    assert urls(page.locator("#rows [data-go]")) == first + [e["url"] for e in entries[-2:]]
    press("Escape")

    field.fill(prefix + "anchor")
    page.keyboard.type("a")
    check(first)
    press("Backspace")
    check(first, True)
    page.keyboard.type("ed")
    check([entries[-1]["url"]])
    if stars:
        expect(links.first).to_contain_text(entries[-1]["folders"][-1])
    page.keyboard.type("z")
    expect(page.locator("#scopeEmpty")).to_be_visible()
    press("Enter")
    press("Backspace")
    check([entries[-1]["url"]])

    # A same-length replacement invalidates a cached late hit, including its URL.
    old = links.first.element_handle()
    entries[-1]["url"] += "#new"
    publish(revision + 1)
    check([entries[-1]["url"]])
    old.evaluate("row => row.click()")
    assert not commands(page)
    links.first.click()
    assert commands(page) == [dict(cmd="go", url=entries[-1]["url"])]

    field.fill(prefix + "anchora")
    press("ArrowDown")
    press("ArrowDown")
    selected = first[1]
    expect(marked).to_have_attribute("data-go", selected)
    fresh = dict(title="Anchorage today", url="https://new.invalid/", time=1700000001)
    entries.insert(0, fresh)
    entries.pop()
    if stars:
        publish(revision + 2)
    else:
        deliver(page, dict(kind="historyPush", historyRevision=revision + 2, visit=fresh))
    assert urls(links) == [fresh["url"], *first[:5]]
    expect(marked).to_have_attribute("data-go", selected)
    expect(field).to_have_attribute("aria-activedescendant", links.nth(2).get_attribute("id"))
    field.dispatch_event("compositionstart")
    press("Enter")
    field.dispatch_event("compositionend")
    assert not commands(page)
    press("Enter")
    assert commands(page) == [dict(cmd="go", url=selected)]

    # A changed folder also invalidates the selected destination, even at the same URL.
    field.fill(prefix + "anchor")
    press("ArrowDown")
    stale = marked.element_handle()
    if stars:
        fresh["folders"] = ["Moved"]
        publish(revision + 3)
        expect(links.first).to_contain_text("Moved")
    else:
        entries.pop(0)
        deliver(page, dict(kind="historyUpdated", historyRevision=revision + 3, history=entries),
                dict(kind="historyPush", historyRevision=revision + 2, visit=fresh))
        assert urls(links) == first
    stale.evaluate("row => row.click()")
    press("Enter")
    press("Alt+Enter")
    check([e["url"] for e in entries[:6]], True)
    press("ArrowDown")
    press("Alt+Enter")
    assert commands(page) == [dict(cmd="open", url=entries[0]["url"])]

    field.fill(prefix + "anchor")
    detached = links.first.element_handle()
    press("Escape")
    expect(results).to_have_count(0)
    detached.evaluate("row => row.click()")
    field.fill(prefix + "unsafe")
    expect(page.locator("#scopeEmpty")).to_be_visible()
    press("Enter")
    press("Escape")
    press("Alt+Enter")
    assert not commands(page), "Detached, unsafe or missing result reached the host"
    press("Escape")


def main():
    if os.name == "nt":
        psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    source = shell(None)
    with sync_playwright() as p:
        for engine, host in [(p.chromium, "windows"), (p.webkit, "linux"), (p.webkit, "macos")]:
            with engine.launch(headless=True) as browser, offline(browser, document(source, host), host) as page:
                version = browser.version
                deliver(page, dict(kind="state", active=8, home=True, zoom=100,
                                   tabs=[dict(id=8, title="New tab", url="")]))
                page.evaluate("() => new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done)))")
                exercise(page, "bookmarks", "#address", 1)
                exercise(page, "history", "#query", 10)
            print(engine.name, version, host, "PASS", flush=True)


if __name__ == "__main__":
    main()
