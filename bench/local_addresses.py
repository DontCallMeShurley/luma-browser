"""Only the shell can open a Luma panel. Check both search inputs offline."""
import argparse
import os

import psutil
from playwright.sync_api import expect, sync_playwright

from bookmark_folder import document, offline
from bookmarks import shell
from downloads import commands, deliver
from home_control import STATE
from memory_settings import library
from settings_search import settle


def exercise(page, host):
    find, press = page.locator, page.keyboard.press
    address, query = find("#address"), find("#query")
    results = find('#scopeResults[data-scope="internal"]')
    options = results.get_by_role("option")
    deliver(page, library(1, prepare_new_tabs=True), STATE)
    # The first viewport resize can arrive after set_content. Windows
    # deliberately dismisses open panels on resize, so let it finish first.
    settle(page)
    address.fill(" LUMA://Settings/ ")
    expect(options).to_have_count(1)
    press("Enter")
    expect(find("#settingsSearch")).to_be_focused()
    expect(address).to_have_value(STATE["tabs"][0]["url"])
    press("Escape")
    for text in ("luma://settings?term=private text", "luma://unknown", "luma://clearHistory",
                 "LUMA://example.invalid/a", "luma:bad", "luma://<b>"):
        address.fill(text)
        expect(options).to_have_count(0)
        expect(find('#panel [role="status"]')).to_be_visible()
        press("Alt+Enter")
        expect(address).to_have_value(text)
        expect(results).to_be_attached()
        expect(find('#panel [role="status"]')).to_be_visible()
        expect(find("#panel b")).to_have_count(0)
    assert not commands(page)

    address.fill("luma://")
    expect(options).to_have_count(7)
    press("ArrowUp")
    expect(address).to_have_attribute("aria-activedescendant", "localPanel6")
    press("Enter")
    expect(find('#panel [data-action="support"]')).to_be_visible()
    expect(find('#panel [data-action="hide"]')).to_be_focused()
    expect(address).not_to_have_attribute("role", "combobox")
    press("Escape")
    deliver(page, dict(kind="state", revision=2, active=8, zoom=100, home=True,
                       tabs=[dict(id=8, title="New tab", url="")]))
    query.fill("luma://")
    stale = options.first.element_handle()
    query.fill("luma://h")
    stale.evaluate("button => button.click()")
    expect(options).to_have_count(1)
    options.first.click()
    expect(find("#groupHistory")).to_be_visible()
    expect(query).to_have_value("")
    press("Escape")
    for destination, selector in (("tabs", "#tabFilterMode"), ("reading-list", "#readingList"),
                                  ("bookmarks", "#importBookmarks")):
        address.fill("luma://" + destination)
        press("Enter")
        expect(find(selector)).to_be_visible()
        press("Escape")
    assert not commands(page)
    query.fill("luma://downloads")
    find("#qgo").click()
    if host == "windows":
        assert commands(page) == [dict(cmd="downloads")]
    else:
        expect(find("#downloadsPanel")).to_be_visible()
        press("Escape")
    query.fill("https://example.invalid/")
    if host == "windows":
        assert commands(page) == [dict(cmd="preparePage", id=8)]
    query.fill("luma://history")
    if host == "windows":
        assert commands(page) == [dict(cmd="cancelPrepare", id=8)]
    press("Escape")
    press("Enter")
    expect(find("#groupHistory")).to_be_visible()
    assert not commands(page)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--browser", choices=("chromium", "webkit"))
    args = cli.parse_args()
    if os.name == "nt":
        psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    html = shell(None)
    flags = ["--disable-background-networking", "--disable-component-update", "--disable-sync",
             "--no-proxy-server", "--host-resolver-rules=MAP * ~NOTFOUND"]
    with sync_playwright() as p:
        for engine, hosts in ((p.chromium, ("windows",)), (p.webkit, ("linux", "macos"))):
            if args.browser and args.browser != engine.name:
                continue
            browser = engine.launch(headless=True, args=flags if engine == p.chromium else [])
            try:
                for host in hosts:
                    with offline(browser, document(html, host), host) as page:
                        exercise(page, host)
                    print(engine.name, host, "local addresses PASS", flush=True)
            finally:
                browser.close()


if __name__ == "__main__":
    main()
