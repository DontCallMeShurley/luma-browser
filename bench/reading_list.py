"""Offline reading list regressions using Luma's synthetic desktop bridges."""
import os

import psutil
from playwright.sync_api import expect, sync_playwright

from bookmark_folder import document, offline
from bookmarks import shell
from downloads import commands, deliver
from memory_settings import library


URL = "https://reading.invalid/notes?part=1&view=full#end"
LINK = dict(url=URL, title='<i data-forged="1">Café & "notes"</i>', time=1700000000, read=False)
BATCH = 80


def exercise(page):
    page.set_viewport_size(dict(width=620, height=440))
    page.evaluate("() => new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done)))")
    panel = page.locator("#readingList")
    field, status = panel.locator("#readingFilter"), panel.locator("#readingStatus")
    add, more = panel.locator("#readingAdd"), panel.locator("#moreReading")
    rows = panel.locator("#readingRows .readingItem")
    links = rows.locator("[data-go]")
    mark, remove = rows.locator("[data-reading-mark]"), rows.locator("[data-reading-remove]")
    press = page.keyboard.press

    def active(revision, url, busy=False):
        tab = dict(id=9, title=LINK["title"], url=url, busy=busy, sleeping=False, pinned=False, mute=False, icon="")
        deliver(page, dict(kind="state", revision=revision, tabs=[tab], active=9, home=not url,
                           back=False, forward=False, zoom=100, recovery=0, reopen=False, max=False, full=False))

    def show():
        page.locator("#menu").click()
        page.locator('#panel [data-action="readingList"]').press("Enter")
        expect(panel).to_have_attribute("role", "dialog")
        expect(panel).to_have_accessible_name("Reading list")
        expect(field).to_have_accessible_name("Search reading list")
        expect(field).to_be_focused()
        expect(field).to_have_value("")
        assert not commands(page)

    def snapshot(revision, entries):
        assert page.evaluate("[libraryRevision, db.reading || []]") == [revision, entries]
        assert not commands(page), "Unrequested host action"

    def pending(button, command, revision, entries, **extra):
        button.press("Enter")
        assert commands(page) == [dict(cmd=command, revision=revision, url=URL, **extra)]
        expect(panel).to_have_attribute("aria-busy", "true")
        expect(button).to_be_disabled()
        button.evaluate("el => el.click()")
        snapshot(revision, entries)

    def success(revision, entries, backup=True):
        deliver(page, dict(kind="readingResult", ok=True, revision=revision, entries=entries, backup=backup))
        snapshot(revision, entries)

    def visible(entries):
        actual = rows.evaluate_all("""els => els.map(el => [
            el.querySelector("[data-go]").dataset.go, el.dataset.read])""")
        assert actual == [[e["url"], str(e["read"]).lower()] for e in entries]
        assert mark.count() == remove.count() == len(entries)
        assert not page.locator("[data-forged]").count()
        assert not commands(page)

    # Older libraries omit reading. Only the host can confirm a saved link.
    deliver(page, library(1))
    active(1, "")
    show()
    visible([])
    expect(add).to_be_disabled()
    for i, bad in enumerate(("file:///not-a-web-page", "https://test@notes.invalid/", "https://",
                             URL + "\x01", URL + "é"*2100), 2):
        active(i, bad)
        expect(add).to_be_disabled()
        add.evaluate("el => el.click()")
        snapshot(1, [])
    active(7, URL, busy=True)
    expect(add).to_be_disabled()
    active(8, URL)
    expect(add).to_be_enabled()
    pending(add, "readingAdd", 1, [])
    failure = 'Cannot save <i data-forged="1">this link</i>'
    deliver(page, dict(kind="readingResult", ok=False, error=failure))
    expect(status).to_have_text(failure)
    expect(add).to_be_enabled()
    visible([])
    pending(add, "readingAdd", 1, [])
    success(2, [LINK])
    expect(status).to_have_text("Added to reading list")
    expect(add).to_be_disabled()
    add.evaluate("el => el.click()")
    visible([LINK])
    active(9, URL + "-next")
    expect(add).to_be_enabled()
    active(10, URL)
    expect(add).to_be_disabled()
    expect(links.first).to_contain_text(LINK["title"])
    field.fill("absent title")
    press("Enter")
    visible([])
    field.fill("CAFÉ")
    visible([LINK])
    press("ArrowDown")
    expect(links.first).to_be_focused()
    press("ArrowUp")
    expect(field).to_be_focused()
    field.fill("PART=1&VIEW=FULL#END")
    visible([LINK])
    field.evaluate("""el => el.dispatchEvent(new KeyboardEvent("keydown",
        {key:"Enter", bubbles:true, isComposing:true}))""")
    snapshot(2, [LINK])
    press("Enter")
    assert commands(page) == [dict(cmd="go", url=URL)]
    expect(panel).to_have_count(0)
    snapshot(2, [LINK])

    show()
    read = dict(LINK, read=True)
    pending(mark.first, "readingMark", 2, [LINK], read=True)
    visible([LINK])
    expect(remove.first).to_be_disabled()
    success(3, [read], backup=False)
    expect(panel.locator("#readingCount")).to_have_text("Unread: 0")
    expect(status).to_have_attribute("role", "alert")
    expect(status).to_have_text("Reading list saved. Could not update the backup.")
    visible([read])
    pending(mark.first, "readingMark", 3, [read], read=False)
    success(4, [LINK])
    expect(status).to_have_text("Marked as unread")
    visible([LINK])

    # A reply for a dismissed panel updates the data, without taking over the replacement panel.
    pending(remove.first, "readingRemove", 4, [LINK])
    visible([LINK])
    press("Escape")
    show()
    expect(remove.first).to_be_disabled()
    field.fill("notes")
    success(5, [])
    expect(status).not_to_have_text("Removed from reading list")
    expect(field).to_have_value("notes")
    expect(field).to_be_focused()
    visible([])
    expect(add).to_be_enabled()
    pending(add, "readingAdd", 5, [])
    deliver(page, library(7, reading=[read]))
    deliver(page, dict(kind="readingResult", ok=True, revision=6, entries=[LINK], backup=True))
    snapshot(7, [read])
    visible([read])
    press("Escape")

    invalid = [dict(LINK, title="Unsafe", url=url) for url in
               ("file:///example", "data:text/plain,test", "https://test@notes.invalid/")]
    deliver(page, library(8, reading=[*invalid, LINK]))
    show()
    visible([LINK])
    field.fill("unsafe")
    press("Enter")
    visible([])
    press("Escape")

    # Search must include links beyond the current batch, with no implicit read mutation.
    entries = [dict(title=f"Article {i}", url=f"https://articles.invalid/story/{i}",
                    time=1700000500-i, read=i % 3 == 1) for i in range(500)]
    ordered = sorted(entries, key=lambda e: e["read"])
    deliver(page, library(9, reading=entries))
    show()
    expect(panel.locator("#readingCount")).to_have_text("Unread: 333")
    expect(add).to_be_disabled()
    visible(ordered[:BATCH])
    field.fill("article 499")
    visible(entries[-1:])
    expect(more).to_be_hidden()
    field.fill("")
    for start in range(BATCH, len(entries), BATCH):
        more.press("Enter")
        expect(links.nth(start)).to_be_focused()
        visible(ordered[:start+BATCH])
    expect(more).to_be_hidden()
    assert page.evaluate('$("#panel").scrollWidth <= $("#panel").clientWidth + 1'), "Clipped reading list"
    links.last.press("Enter")
    assert commands(page) == [dict(cmd="go", url=ordered[-1]["url"])]
    snapshot(9, entries)


def main():
    if os.name == "nt":
        psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    source = shell(None)
    flags = ["--disable-background-networking", "--disable-component-update", "--disable-sync",
             "--no-proxy-server", "--host-resolver-rules=MAP * ~NOTFOUND"]
    with sync_playwright() as p:
        for engine, hosts in ((p.chromium, ("windows",)), (p.webkit, ("linux", "macos"))):
            browser = engine.launch(headless=True, args=flags if engine == p.chromium else [])
            try:
                for host in hosts:
                    with offline(browser, document(source, host), host) as page:
                        exercise(page)
                    print(engine.name, host, "reading list PASS", flush=True)
            finally:
                browser.close()


if __name__ == "__main__":
    main()
