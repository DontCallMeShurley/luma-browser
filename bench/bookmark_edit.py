"""Offline bookmark editing and Bookmark all tabs checks. Python 3.11+, Playwright."""
import json
from tempfile import TemporaryDirectory

from playwright.sync_api import expect, sync_playwright

from bookmarks import ROOT, shell
from downloads import commands, deliver
from tabs import BRIDGE


def exercise(page):
    url = "https://example.invalid/same?a=1&b=2"
    title = 'Second <i data-injected="1">résumé</i> & "notes"'
    stars = [
        dict(title="First copy", url=url, time=101),
        dict(title="Unrelated", url="https://other.invalid/", time=102),
        dict(title=title, url=url, time=103, group="other", folders=["A & B", "Nested"]),
        dict(title="Path holder", url="https://path.invalid/", time=104, folders=["Work / Team", "Notes"]),
    ]
    tabs = [
        dict(id=27, title="Pinned", url=url, pinned=True),
        dict(id=42, title="New tab", url=""),
        dict(id=16, title="Reading", url="https://reading.invalid/"),
        dict(id=53, title="Repeated", url=url),
    ]

    def library():
        data = dict(stars=stars, pins=[], history=[], theme="system", engine="Google", show_bar=True)
        deliver(page, dict(kind="library", data=data))

    def action(command):
        deliver(page, dict(kind="action", cmd=command))

    def sent(*expected):
        actual = commands(page)
        assert actual == list(expected), f"Expected {list(expected)!r}, received {actual!r}"

    def cancel():
        page.keyboard.press("Escape")
        expect(panel).to_be_hidden()
        sent()

    panel = page.locator("#panel")
    library()
    deliver(page, dict(kind="state", tabs=tabs, active=16, home=False, zoom=100))
    expect(page.locator("#star")).to_be_visible()
    page.locator("#allstars").click()
    page.locator("#filter").fill("nested")
    row = page.locator("#rows [data-go]")
    expect(row).to_have_count(1)
    expect(row).to_contain_text(title)
    expect(page.locator("[data-injected]")).to_have_count(0)
    sent()

    name = panel.locator("#bookmarkTitle")
    address = panel.locator("#bookmarkUrl")
    folder = panel.locator("#bookmarkFolder")
    new_folder = panel.locator("#newFolder")
    save = panel.locator("#saveBookmark")

    def rejected(error):
        deliver(page, dict(kind="bookmarkResult", ok=False, error=error))
        expect(panel.locator("#bookmarkError")).to_have_text(error)
        expect(panel.locator("#bookmarkError")).to_be_visible()
        expect(page.locator("[data-injected]")).to_have_count(0)
        expect(save).to_be_enabled()
        sent()

    def accepted(count=1):
        # The native host sends the updated library before acknowledging success.
        library()
        deliver(page, dict(kind="bookmarkResult", ok=True, count=count, backup=True))
        expect(panel).to_be_hidden()
        sent()

    # The only filtered result is the second copy of the URL at library index 2.
    edit = row.locator('[data-action="editBookmark"]')
    expect(edit).to_have_attribute("data-onid", "2")
    edit.click()
    expect(name).to_have_value(title)
    expect(address).to_have_value(url)
    expect(folder).to_have_value("keep")
    expect(folder).to_contain_text("A & B / Nested")
    expect(new_folder).not_to_be_visible()
    expect(page.locator("[data-injected]")).to_have_count(0)
    renamed = "Résumé & notes"
    changed = "https://changed.invalid/docs?x=1&y=2"
    name.fill(renamed)
    address.fill(changed)
    address.press("Enter")
    update = dict(cmd="saveBookmark", title=renamed, url=changed, index=2, original=stars[2])
    sent(update)
    expect(panel).to_be_visible()
    rejected('Cannot save <i data-injected="1">this bookmark</i>')
    expect(name).to_have_value(renamed)
    expect(address).to_have_value(changed)
    expect(folder).to_have_value("keep")
    folder.select_option("bar")
    save.click()
    sent(dict(update, folder=""))

    # Model only the host's accepted change, leaving the other copy intact.
    stars[2] = dict(title=renamed, url=changed, time=103)
    accepted()
    expect(page.locator("#barlinks [data-go]")).to_have_count(3)
    action("stars")
    expect(row.first).to_contain_text("First copy")
    expect(row.nth(2)).to_contain_text(renamed)
    row.first.locator('[data-action="editBookmark"]').click()
    expect(name).to_have_value("First copy")
    name.fill("Discard this change")
    cancel()

    # Move a different bookmark to an existing nested path. The slash inside
    # the first component must survive and the root must identify the bar.
    action("stars")
    row.first.locator('[data-action="editBookmark"]').click()
    expect(name).to_have_value("First copy")
    folder.select_option(label="Bookmarks bar / Work / Team / Notes")
    save.click()
    destination = dict(group="bookmark_bar", folders=["Work / Team", "Notes"])
    sent(dict(cmd="saveBookmark", title="First copy", url=url, index=0,
              original=stars[0], folder=destination))
    stars[0] = dict(stars[0], **destination)
    accepted()
    expect(page.locator("#barlinks [data-folder]")).to_have_text("Work / Team")

    action("stars")
    panel.locator('[data-action="addBookmark"]').click()
    name.fill(title)
    address.fill(url)
    folder.select_option("new")
    expect(new_folder).to_be_visible()
    group = 'Archive & "Travel"'
    new_folder.fill(group)
    save.click()
    sent(dict(cmd="saveBookmark", title=title, url=url, folder=group))
    stars.insert(0, dict(title=title, url=url, time=105, folders=[group]))
    accepted()
    expect(page.locator("#barlinks [data-folder]").first).to_have_text(group)

    labels = json.loads((ROOT / "locales/es.json").read_text(encoding="utf-8"))
    deliver(page, dict(kind="locale", locale="es", labels=labels))
    page.locator("#menu").click()
    menu = panel.locator('[data-action="bookmarkAll"]')
    expect(menu).to_contain_text(labels["Bookmark all tabs"])
    menu.click()
    expect(new_folder).to_be_visible()
    new_folder.fill("Discard this folder")
    cancel()

    # A tab navigates while the user names a folder. The host must see the
    # original order, including repeated addresses and excluding the home tab.
    group = "Reading list & travel"
    action("bookmarkAll")
    new_folder.fill(group)
    changed_tabs = [*tabs[:2], dict(tabs[2], url=changed), tabs[3]]
    deliver(page, dict(kind="state", tabs=changed_tabs, active=16, home=False, zoom=100))
    new_folder.press("Enter")
    sent(dict(cmd="saveAllBookmarks", folder=group, urls=[url, tabs[2]["url"], url]))
    rejected("Open tabs changed. Try again.")
    expect(new_folder).to_have_value(group)
    cancel()

    action("bookmarkAll")
    new_folder.fill(group)
    save.click()
    sent(dict(cmd="saveAllBookmarks", folder=group, urls=[url, changed, url]))
    stars[:0] = [dict(title=t["title"], url=t["url"], time=106, folders=[group])
                 for t in changed_tabs if t["url"]]
    accepted(count=3)
    page.locator("#barlinks [data-folder]").filter(has_text=group).click()
    urls = panel.locator("[data-go]").evaluate_all("els => els.map(el => el.dataset.go)")
    assert urls == [url, changed, url], urls
    sent()


def main():
    source = shell(None).replace("<script>", "<script>" + BRIDGE, 1)
    with TemporaryDirectory(prefix="luma-bookmark-test-") as temp, sync_playwright() as p:
        for engine, hosts in [(p.chromium, ("windows",)), (p.webkit, ("linux", "macos"))]:
            browser = engine.launch(headless=True, downloads_path=temp)
            try:
                for host in hosts:
                    errors = []
                    context = browser.new_context(offline=True, accept_downloads=False, service_workers="block")
                    context.route("**/*", lambda route: route.abort())
                    try:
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
                        context.close()
            finally:
                browser.close()


if __name__ == "__main__":
    main()
