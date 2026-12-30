"""Offline bookmark transfer checks with synthetic native replies and no file picker."""
import json
import os

import psutil
from playwright.sync_api import expect, sync_playwright

from bookmark_folder import document, offline
from bookmarks import ROOT, shell
from downloads import commands, deliver


ORIGINAL = dict(title="Existing", url="https://example.invalid/a", folders=["Work"])
ADDED = dict(title='Imported <b data-fake="1">safe</b>', url="https://example.invalid/b",
             folders=["Reading & notes", "Nested"])


def exercise(page):
    panel = page.locator("#panel")
    field = page.locator("#filter")
    choose = page.locator("#importBookmarks")
    export = page.locator("#exportBookmarks")
    status = page.locator("#bookmarkMessage")
    dialog = panel.get_by_role("dialog")
    cancel = dialog.locator("#reviewCancel")
    confirm = dialog.locator("#reviewConfirm")
    counts = dialog.locator("#reviewCounts b")
    press = page.keyboard.press

    def send(*packets):
        deliver(page, *packets)

    def sent(*packets):
        assert commands(page) == list(packets), "Unexpected bookmark command or extra data"

    def publish(revision, stars):
        send(dict(kind="library", revision=revision, historyRevision=1,
                  data=dict(engine="Google", theme="system", pins=[], history=[], stars=stars, show_bar=True)))

    def start():
        choose.click()
        expect(panel).to_be_hidden()
        sent(dict(cmd="chooseBookmarkFile"))

    def preview(token, count=1, skipped=3):
        send(dict(kind="bookmarkPreview", token=token, count=count, skipped=skipped))
        expect(counts).to_have_text([str(count), str(skipped)])
        expect(cancel).to_be_focused()
        assert dialog.evaluate(FITS)
        sent()

    def result(action, **fields):
        send(dict(kind="bookmarkTransfer", action=action, **fields))
        expect(choose).to_be_visible()
        sent()

    def save_as(count):
        export.click()
        expect(counts).to_have_text([str(count)])
        expect(cancel).to_be_focused()
        assert dialog.evaluate(FITS)
        sent()

    # Let the initial resize finish before opening a Windows popup.
    page.evaluate("() => new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done)))")
    publish(1, [])
    send(dict(kind="state", active=1, revision=1, tabs=[dict(id=1, url="", title="New tab")],
              home=True, zoom=100), dict(kind="action", cmd="stars"))
    expect(export).to_be_disabled()
    start()
    send(dict(kind="dismiss"))  # Native modal focus changes cannot lose the pending request.
    result("import", cancelled=True)
    publish(2, [ORIGINAL])
    field.fill("Existing")
    start()
    preview(1)
    expect(dialog).to_have_accessible_name("Import bookmarks")
    detached = confirm.element_handle()
    press("Enter")
    sent(dict(cmd="cancelBookmarkImport", token=1))
    expect(field).to_have_value("Existing")
    expect(choose).to_be_focused()
    detached.evaluate("el => el.click()")
    sent()

    start()
    for token in (0, 1, 2.5, "2", 2**53):
        send(dict(kind="bookmarkPreview", token=token, count=9, skipped=1))
        expect(panel).to_be_hidden()
    send(dict(kind="bookmarkTransfer", action="export", ok=True, count=1))
    preview(2, count=0)
    expect(confirm).to_have_count(0)
    expect(dialog).to_contain_text("No new bookmarks in this file.")
    cancel.click()
    sent(dict(cmd="cancelBookmarkImport", token=2))
    start()
    preview(3)
    press("Escape")
    expect(panel).to_be_hidden()
    sent(dict(cmd="cancelBookmarkImport", token=3))

    # Changing panels must release a late preview and never replace the newer UI.
    send(dict(kind="action", cmd="stars"))
    start()
    send(dict(kind="action", cmd="tabs"), dict(kind="bookmarkPreview", token=4, count=1, skipped=1))
    expect(page.locator("#moreTabs")).to_have_count(1)
    sent(dict(cmd="cancelBookmarkImport", token=4))
    send(dict(kind="action", cmd="stars"))
    start()
    preview(5)
    publish(3, [ORIGINAL])
    sent(dict(cmd="cancelBookmarkImport", token=5))
    expect(status).to_have_text("Bookmarks changed. Choose the file again.")

    start()
    preview(6)
    confirm.click()
    sent(dict(cmd="confirmBookmarkImport", token=6))
    failure = "Could not save bookmarks. Check the profile folder."
    result("import", ok=False, error=failure)
    expect(status).to_have_text(failure)
    assert page.evaluate("db.stars") == [ORIGINAL]
    field.fill("Existing")
    start()
    preview(7)
    saved_button = confirm.element_handle()
    press("Tab")
    expect(confirm).to_be_focused()
    press("Enter")
    saved_button.evaluate("el => el.click()")
    sent(dict(cmd="confirmBookmarkImport", token=7))
    publish(4, [ORIGINAL, ADDED])  # Real host sends the complete library before the result.
    sent()
    result("import", ok=True, count=1, backup=False)
    expect(status).to_have_attribute("role", "alert")
    expect(status).to_contain_text("Bookmarks imported: 1")
    expect(status).to_contain_text("Could not update the backup.")
    expect(field).to_have_value("")
    expect(page.locator("#rows [data-go]")).to_have_count(2)
    expect(page.locator("#rows")).to_contain_text("Reading & notes / Nested")
    expect(page.locator("[data-fake]")).to_have_count(0)

    field.fill("Nested")
    save_as(2)  # All bookmarks, independent of the active search.
    expect(dialog).to_contain_text("new .html file")
    expect(dialog).to_contain_text("plain text")
    press("Enter")
    expect(export).to_be_focused()
    sent()
    for reply in (dict(cancelled=True), dict(ok=False, error="Could not export bookmarks. Choose a new HTML file."),
                  dict(ok=True, count=2, backup=True)):
        save_as(2)
        confirm.click()
        sent(dict(cmd="exportBookmarkFile"))
        result("export", **reply)
        expect(field).to_have_value("Nested")
        if not reply.get("cancelled"):
            expect(status).to_have_text(reply.get("error", "Bookmarks exported: 2"))
        assert page.evaluate("db.stars") == [ORIGINAL, ADDED]

    page.set_viewport_size(dict(width=600, height=350))
    page.evaluate("() => new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done)))")
    for token, lang in enumerate(("es", "ru"), 8):
        labels = json.loads((ROOT / "locales" / (lang + ".json")).read_text("utf-8"))
        send(dict(kind="dismiss"), dict(kind="locale", locale=lang, labels=labels),
             dict(kind="action", cmd="stars"))
        expect(choose).to_have_text(labels["Import HTML"])
        expect(export).to_have_text(labels["Export HTML"])
        assert page.locator(".bookmarkFiles").evaluate(FITS)
        start()
        preview(token, count=100000, skipped=123456)
        expect(dialog).to_have_accessible_name(labels["Import bookmarks"])
        cancel.click()
        sent(dict(cmd="cancelBookmarkImport", token=token))
        save_as(2)
        expect(dialog).to_have_accessible_name(labels["Export bookmarks"])
        cancel.click()
        start()
        error = "Choose a Chrome bookmarks HTML file up to 16 MiB."
        result("import", ok=False, error=error)
        expect(status).to_have_text(labels[error])


FITS = """el => {
    const r = el.getBoundingClientRect();
    return r.left >= 0 && r.top >= 0 && r.right <= innerWidth && r.bottom <= innerHeight &&
        el.scrollWidth <= el.clientWidth + 1 && [...el.querySelectorAll('button')].every(button => {
            const box = button.getBoundingClientRect();
            return button.contains(document.elementFromPoint(box.x + box.width / 2, box.y + box.height / 2));
        });
}"""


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
                    print(engine.name, host, "bookmark transfer PASS", flush=True)
            finally:
                browser.close()


if __name__ == "__main__":
    main()
