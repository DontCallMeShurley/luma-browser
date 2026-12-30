"""Offline bookmark folder renaming checks for all three Luma shell targets."""
import json
import os

import psutil
from playwright.sync_api import expect, sync_playwright

from bookmark_folder import document, offline
from bookmarks import ROOT, shell
from downloads import commands, deliver


def exercise(page):
    page.set_viewport_size({"width": 560, "height": 520})
    # Let the Windows resize event dismiss old menus before opening a new one.
    page.evaluate("() => new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done)))")
    parent = 'Work / Study & "notes"'
    leaf = '<i data-injected="1">Reading</i>'
    path = [parent, leaf]
    url = "https://repeat.invalid/"
    stars = [
        dict(title="First", url=url, folders=path),
        dict(title="Copy", url=url, folders=[*path, "Child"], group="bookmark_bar"),
        dict(title="Other", url=url, folders=path, group="other"),
        dict(title="Mobile", url=url, folders=path, group="synced"),
        dict(title="Similar", url=url, folders=[parent, leaf + " extra"]),
    ]
    panel = page.locator("#panel")
    field, save = panel.locator("#newFolder"), panel.locator("#saveBookmark")
    error = panel.locator("#bookmarkError")

    def library(revision, links=stars):
        data = dict(stars=links, pins=[], history=[], engine="Google", theme="system", show_bar=False)
        deliver(page, dict(kind="library", revision=revision, data=data))

    def picker():
        deliver(page, dict(kind="action", cmd="stars"))
        panel.locator("#chooseFolder").press("Enter")
        select = panel.locator("#folderChoice")
        expect(select).to_be_focused()
        expect(panel.locator("#openFolder")).to_be_visible()
        return select

    def choose(root="Bookmarks bar"):
        label = " / ".join([root, *path])
        picker().select_option(label=label)
        panel.locator("#renameFolder").press("Enter")
        expect(panel.get_by_role("dialog", name="Rename folder")).to_be_visible()
        expect(panel.locator("#folderPath")).to_have_text(label)
        expect(panel.locator("#folderCount")).to_have_text("2" if root == "Bookmarks bar" else "1")
        expect(field).to_be_focused()
        expect(field).to_have_value(leaf)
        assert field.evaluate("el => el.selectionStart === 0 && el.selectionEnd === el.value.length")
        expect(page.locator("[data-injected]")).to_have_count(0)
        assert not commands(page)

    def expected(name, revision=11, group="bookmark_bar"):
        return [dict(cmd="renameFolder", revision=revision, folder=dict(group=group, folders=path),
                     count=2 if group == "bookmark_bar" else 1, name=name)]

    def escape():
        page.keyboard.press("Escape")
        expect(panel).to_be_hidden()
        assert not commands(page)

    library(11)
    deliver(page, dict(kind="state", active=1, home=True, zoom=100,
                       tabs=[dict(id=1, title="New tab", url="")]))
    choose()
    field.fill("Cancelled")
    panel.locator(".actions [data-action=hide]").click()
    expect(panel).to_be_hidden()
    choose("Other bookmarks")
    escape()
    choose()
    for invalid in ("   ", "Z" * 81, "a\x7fb"):
        field.fill(invalid)
        field.press("Enter")
        expect(error).to_have_text("Enter a folder name of up to 80 characters")
        expect(save).to_be_enabled()
        assert not commands(page)
    valid = "📚" * 80
    field.fill("  " + valid + " ")
    field.press("Enter")
    expect(save).to_be_disabled()
    expect(panel.locator("#bookmarkForm")).to_have_attribute("aria-busy", "true")
    field.evaluate("el => el.form.requestSubmit()")
    assert commands(page) == expected(valid)
    deliver(page, dict(kind="bookmarkResult", ok=False, error="That folder already exists"))
    expect(error).to_have_text("That folder already exists")
    expect(field).to_be_focused()
    expect(save).to_be_enabled()
    renamed = 'Résumé / "guides" & <notes>'
    field.fill(renamed)
    save.click()
    assert commands(page) == expected(renamed)
    updated = [dict(link, folders=[parent, renamed, *link["folders"][2:]]) if i < 2 else link
               for i, link in enumerate(stars)]
    library(12, updated)
    deliver(page, dict(kind="bookmarkResult", ok=True, count=2, backup=True))
    expect(panel).to_be_hidden()
    expect(page.locator("#toast")).to_have_text("Folder renamed")
    select = picker()
    select.select_option(label=" / ".join(["Bookmarks bar", parent, renamed]))
    panel.locator("#openFolder").click()
    expect(panel.locator("#folderCount")).to_have_text("2")
    escape()

    # Even identical rows in a newer snapshot require the user to choose again.
    library(13)
    choose()
    library(14)
    field.fill("Stale")
    save.click()
    expect(error).to_have_text("Bookmarks changed. Choose the folder again.")
    expect(field).to_have_value("Stale")
    escape()

    # The old response must never populate, disable or close a replacement form.
    choose("Other bookmarks")
    field.fill("Study")
    save.click()
    assert commands(page) == expected("Study", 14, "other")
    escape()
    choose("Mobile bookmarks")
    field.fill("Phone")
    save.click()
    assert not commands(page)
    deliver(page, dict(kind="bookmarkResult", ok=False, error=leaf))
    expect(error).to_be_hidden()
    expect(field).to_have_value("Phone")
    save.click()
    assert commands(page) == expected("Phone", 14, "synced")
    escape()
    deliver(page, dict(kind="action", cmd="addBookmark"))
    deliver(page, dict(kind="bookmarkResult", ok=True, count=1, backup=True))
    expect(panel.locator("#bookmarkTitle")).to_be_visible()
    expect(save).to_be_enabled()
    escape()

    # A name can fit in UTF-16 but exceed the native UTF-8 command limit.
    library(15, [dict(stars[0], folders=["界" * 11000])])
    picker()
    panel.locator("#renameFolder").click()
    field.fill("Short")
    save.click()
    expect(error).to_have_text("This folder path is too long to rename")
    escape()
    library(16)
    for code in ("es", "ru"):
        labels = json.loads((ROOT / f"locales/{code}.json").read_text(encoding="utf-8"))
        deliver(page, dict(kind="locale", locale=code, labels=labels))
        picker()
        rename = panel.locator("#renameFolder")
        expect(rename).to_have_text(labels["Rename"])
        assert panel.evaluate("el => el.scrollWidth <= el.clientWidth + 1")
        rename.click()
        expect(panel.get_by_role("dialog", name=labels["Rename folder"])).to_be_visible()
        expect(field).to_have_value(parent)
        assert panel.evaluate("el => el.scrollWidth <= el.clientWidth + 1")
        escape()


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
                    print(engine.name, browser.version, host, "folder rename passed", flush=True)
            finally:
                browser.close()


if __name__ == "__main__":
    main()
