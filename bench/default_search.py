"""Offline checks for choosing a saved search shortcut as the default engine."""
import os
import re

import psutil
from playwright.sync_api import expect, sync_playwright

from bookmark_folder import document, offline
from bookmarks import shell
from downloads import deliver
from memory_settings import library
from site_search import HOME, MAP, NEW, fits, sent


SETTINGS = dict(kind="action", cmd="settings")
DISMISS = dict(kind="dismiss")
HOST = "docs.invalid:8443"
SITE = dict(keyword="docs", template="https://Docs.invalid:8443/検索?lang=en&term=%s&keep=%2F")
UNAVAILABLE = "Search engine unavailable"


def snapshot(revision, engine="Google", default=None, sites=(SITE, MAP)):
    msg = library(revision, site_search=list(sites))
    msg["data"]["engine"] = engine
    if default is not None:
        msg["data"]["default_site"] = default
    return msg


def home_label(page, label):
    expect(page.locator("#logo")).to_contain_text(label)
    for field in ("#query", "#address"):
        expect(page.locator(field)).to_have_attribute("placeholder", re.compile(re.escape(label)))


def exercise(page):
    # The Windows shell dismisses open popups on the first viewport resize.
    page.evaluate("() => new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done)))")
    find = page.locator
    engine, destination = find("#engine"), find("#engineDestination")
    sites = find('[data-action="siteSearch"]')
    edit, remove = find('[data-edit-site="0"]'), find('[data-remove-site="0"]')
    address, query = find("#address"), find("#query")
    suggestion = find("#panel [data-query]")
    deliver(page, snapshot(1), HOME, SETTINGS)
    expect(engine).to_have_accessible_name("Search engine")
    expect(engine).to_have_value("Google")
    expect(engine.locator('optgroup[label="Site search"] option')).to_have_text(
        ["@docs · " + HOST, "@maps · maps.invalid"])
    assert engine.locator("option").evaluate_all("els => els.map(e => e.value)") == [
        "Google", "Yandex", "DuckDuckGo", "@docs", "@maps"]
    engine.select_option("@docs")
    sent(page, dict(cmd="engine", value="@docs", template=SITE["template"]))

    # The same library revision can arrive again if saving the choice failed.
    deliver(page, snapshot(1))
    expect(engine).to_have_value("Google")
    engine.select_option("@docs")
    sent(page, dict(cmd="engine", value="@docs", template=SITE["template"]))
    deliver(page, snapshot(2, "@docs", SITE))
    expect(engine).to_have_value("@docs")
    expect(destination).to_contain_text(HOST)
    expect(engine).to_have_accessible_description(re.compile(re.escape(HOST)))
    sites.click()
    expect(find("#defaultSiteNote")).to_contain_text("Choose another default search engine first.")
    for button in (edit, remove):
        expect(button).to_be_disabled()
        button.evaluate("el => el.click()")
    expect(find('[data-remove-site="1"]')).to_be_enabled()
    expect(find("#siteSearchForm")).to_have_count(0)
    sent(page)
    deliver(page, DISMISS)

    home_label(page, HOST)
    expect(find("#logo")).to_contain_text("@docs")
    text = 'Café <b data-forged>guide</b> & "notes" #2'
    for field, key, command in [(address, "Enter", "go"), (query, "Alt+Enter", "open")]:
        field.fill(text)
        expect(suggestion).to_contain_text(text)
        expect(suggestion).to_contain_text(HOST)
        assert not find("[data-forged]").count()
        field.fill(text + "!")
        expect(suggestion).to_contain_text(HOST)
        field.press(key)
        sent(page, dict(cmd=command, url=text + "!"))
    query.fill("ordinary search")
    find("#qgo").click()
    sent(page, dict(cmd="go", url="ordinary search"))
    address.fill("https://page.invalid/article?q=one#part")
    address.press("Enter")
    sent(page, dict(cmd="go", url="https://page.invalid/article?q=one#part"))
    address.fill("@maps London")
    address.press("Enter")
    sent(page, dict(cmd="siteSearch", **MAP, query="London", other=False))

    # A saved keyword alone cannot authorize a different template.
    address.fill("pending words")
    deliver(page, snapshot(3, "@docs", SITE, [NEW, MAP]))
    expect(address).to_have_value("pending words")
    expect(suggestion).to_contain_text(UNAVAILABLE)
    home_label(page, UNAVAILABLE)
    deliver(page, DISMISS, SETTINGS)
    expect(engine).to_have_value("")
    expect(engine.locator("option:checked")).to_have_text(UNAVAILABLE)
    engine.select_option("@docs")
    sent(page, dict(cmd="engine", value="@docs", template=NEW["template"]))
    deliver(page, snapshot(4, "@docs", NEW, [NEW, MAP]))
    expect(destination).to_contain_text("guide.invalid")
    home_label(page, "guide.invalid")
    engine.select_option("DuckDuckGo")
    sent(page, dict(cmd="engine", value="DuckDuckGo"))
    deliver(page, snapshot(5, "DuckDuckGo", sites=[NEW, MAP]))
    home_label(page, "DuckDuckGo")
    expect(engine).to_have_value("DuckDuckGo")
    sites.click()
    expect(edit).to_be_enabled()
    expect(remove).to_be_enabled()

    # The list is identical, but the shortcut became protected after opening the dialog.
    remove.click()
    confirm = find("#confirmSiteRemoval")
    expect(confirm).to_be_enabled()
    deliver(page, snapshot(6, "@docs", NEW, [NEW, MAP]))
    expect(confirm).to_be_disabled()
    expect(find("#siteSearchError")).to_be_visible()
    confirm.evaluate("el => el.click()")
    sent(page)
    deliver(page, DISMISS)
    changed = dict(SITE, template=SITE["template"].replace("lang=en", "lang=fr"))
    for change in (snapshot(7, "@docs"), snapshot(8, "Google", SITE),
                   snapshot(9, "@<b data-forged>broken</b>"), snapshot(10, "@docs", changed)):
        deliver(page, change, SETTINGS)
        expect(engine).to_have_value("")
        home_label(page, UNAVAILABLE)
        deliver(page, DISMISS)
        query.fill(f"some words {change['revision']}")
        expect(suggestion).to_contain_text(UNAVAILABLE)
        assert not find("[data-forged]").count()
        deliver(page, DISMISS)
    sent(page)
    address.fill("https://page.invalid/")
    address.press("Enter")
    sent(page, dict(cmd="go", url="https://page.invalid/"))


def long_layout(page):
    host = ("a" * 48 + ".") * 4 + "invalid"
    site = dict(keyword="search-" + "a" * 17, template="https://" + host + "/?q=%s")
    deliver(page, snapshot(11, "@" + site["keyword"], site, [site]))
    for width, height in [(390, 360), (1280, 900)]:
        page.set_viewport_size(dict(width=width, height=height))
        page.evaluate("() => new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done)))")
        home_label(page, host)
        expect(page.locator("#logo")).to_contain_text("@" + site["keyword"])
        assert page.evaluate("""() => {
          const logo = $("#logo").getBoundingClientRect(), search = $("#search").getBoundingClientRect();
          const field = $("#query"), r = field.getBoundingClientRect();
          return $("#home").scrollWidth <= $("#home").clientWidth + 1 &&
            logo.width > 0 && logo.left >= -1 && logo.right <= innerWidth+1 &&
            logo.bottom <= search.top && search.left >= 0 && search.right <= innerWidth &&
            r.width > 80 && field === document.elementFromPoint(r.x+r.width/2, r.y+r.height/2);
        }"""), "Long engine label overlaps Home search"
        deliver(page, SETTINGS)
        fits(page.locator("#engine"))
        expect(page.locator("#engineDestination")).to_contain_text(host)
        deliver(page, DISMISS)
    sent(page)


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
                        long_layout(page)
                    print(engine.name, host, "default search PASS", flush=True)
            finally:
                browser.close()


if __name__ == "__main__":
    main()
