"""Offline shell tests for downloads. Run with Python 3.11+ and Playwright."""
import json
from tempfile import TemporaryDirectory

from playwright.sync_api import expect, sync_playwright

from bookmarks import ROOT, shell
from tabs import BRIDGE, show_initial_tab


def event(number, state, received=0, total=4096, name=None):
    return dict(kind="downloadEvent", id=number, state=state, received=received,
                total=total, name=name or f"example-{number}.zip")


def deliver(page, *messages):
    page.evaluate("messages => messages.forEach(m => deliver(m))", messages)


def commands(page):
    # Match WebView2's JSON transport, which omits undefined properties.
    messages = page.evaluate("() => JSON.stringify(sent.splice(0))")
    return [m for m in json.loads(messages) if m["cmd"] not in ("ready", "panel")]


def exercise(page, host):
    toolbar = page.locator('nav [data-action="downloads"]')
    panel = page.locator("#downloadsPanel")
    rows = panel.locator("[data-download-id]")

    def row(number):
        return panel.locator(f'[data-download-id="{number}"]')

    def open_panel():
        deliver(page, {"kind": "action", "cmd": "downloads"})
        expect(panel).to_be_visible()
        assert commands(page) == [], "Native action echoed back to the host"

    def click(number, action):
        row(number).locator(f'[data-action="{action}"]').click()
        assert commands(page) == [{"cmd": action, "id": number}], action

    def forgotten(numbers):
        actual = sorted(commands(page), key=lambda message: message.get("id", -1))
        expected = [{"cmd": "forgetDownload", "id": number} for number in numbers]
        assert actual == expected, f"Unexpected cleanup messages {actual!r}"

    show_initial_tab(page)
    expect(toolbar).to_be_visible()
    toolbar.click()
    if host == "windows":
        assert commands(page) == [{"cmd": "downloads"}], "Expected one WebView2 request"
        expect(panel).not_to_be_visible()
        return

    expect(panel).to_be_visible()
    expect(rows).to_have_count(0)
    assert commands(page) == []
    page.keyboard.press("Escape")
    open_panel()

    # A filename is text even when it contains quotes, markup and non-ASCII characters.
    name = '<i data-fake="1"> & "Demo" – résumé.zip'
    deliver(page, event(11, "active", 1024, name=name), event(12, "active", 52, 0))
    expect(row(11)).to_contain_text(name)
    expect(page.locator("[data-fake]")).to_have_count(0)
    expect(row(12)).not_to_contain_text("NaN")
    expect(row(12)).not_to_contain_text("Infinity")
    progress = row(11).locator("progress")
    expect(progress).to_have_js_property("value", 1024)
    expect(progress).to_have_js_property("max", 4096)
    expect(row(12).locator("progress:not([value])")).to_have_count(1)
    deliver(page, event(11, "active", 3072, name=name))
    expect(rows).to_have_count(2)
    expect(progress).to_have_js_property("value", 3072)
    expect(row(11).locator("[data-action=revealDownload]")).to_have_count(0)

    click(12, "cancelDownload")
    deliver(page, event(12, "cancelled", 52, 0), event(13, "active"),
            event(13, "done", 4096), event(14, "active"), event(14, "error"))
    for number in (12, 14):
        expect(row(number)).to_be_visible()
        expect(row(number).locator("[data-action=revealDownload]")).to_have_count(0)
    # Late progress must never turn a terminal item back into an active transfer.
    for number in (12, 13, 14):
        deliver(page, event(number, "active", 1))
        expect(row(number).locator("[data-action=cancelDownload]")).to_have_count(0)
    click(13, "revealDownload")

    for locale in ("es", "ru"):
        page.keyboard.press("Escape")
        labels = json.loads((ROOT / "locales" / f"{locale}.json").read_text(encoding="utf-8"))
        deliver(page, dict(kind="locale", locale=locale, labels=labels))
        open_panel()
        expect(page.locator("#panel")).to_contain_text(labels["Downloads"])
        expect(row(11)).to_contain_text(name)

    def clear(completed):
        page.locator('#panel [data-action="clearDownloads"]').click()
        forgotten(completed)
        expect(rows).to_have_count(1)
        expect(row(11).locator("[data-action=cancelDownload]")).to_be_visible()

    clear([13])
    page.keyboard.press("Escape")
    # Keep the oldest transfer active while terminal items rotate out of the list.
    deliver(page, *(event(i, state, size) for i in range(300, 405)
                    for state, size in (("active", 0), ("done", 4096))))
    forgotten(range(300, 305))
    open_panel()
    expect(rows).to_have_count(101)
    ids = rows.evaluate_all("els => els.map(el => Number(el.dataset.downloadId))")
    assert set(ids) == {11, *range(305, 405)}, "Lost active transfer or incorrect retention order"
    clear(range(305, 405))


def main():
    source = shell(None).replace("<script>", "<script>" + BRIDGE, 1)
    with TemporaryDirectory(prefix="luma-download-test-") as temp, sync_playwright() as p:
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
                        page.on("request", lambda _: errors.append("Unexpected request"))
                        page.on("download", lambda _: errors.append("Unexpected real download"))
                        page.evaluate("h => window.engine = h", host)
                        page.set_content(source.replace('const platform = "windows";', f'const platform = "{host}";'))
                        assert page.evaluate("document.documentElement.dataset.platform") == host
                        exercise(page, host)
                        assert not errors, errors
                        print(engine.name, browser.version, host, "PASS", flush=True)
                    finally:
                        context.close()
            finally:
                browser.close()


if __name__ == "__main__":
    main()
