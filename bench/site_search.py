"""Check custom site shortcuts in Luma's offline shell with a simulated native bridge."""
import json
import os

import psutil
from playwright.sync_api import expect, sync_playwright

from bookmark_folder import document, offline
from bookmarks import ROOT, shell
from downloads import commands, deliver
from memory_settings import library


DOCS = dict(keyword="docs", template="https://docs.invalid/search?lang=en&q=%s")
MAP = dict(keyword="maps", template="https://maps.invalid/?place=%s")
NEW = dict(keyword="docs", template="https://guide.invalid/?term=%s")
HOME = dict(kind="state", revision=1, active=7, home=True, zoom=100,
            tabs=[dict(id=7, title="New tab", url="")])


def sent(page, *expected):
    actual = commands(page)
    assert actual == list(expected), actual


def fits(control):
    assert control.evaluate("""el => {
      el.scrollIntoView({block:"center"});
      const panel = el.closest("#panel"), p = panel.getBoundingClientRect(), r = el.getBoundingClientRect();
      return p.left >= 0 && p.top >= 0 && p.right <= innerWidth+1 && p.bottom <= innerHeight+1 &&
        panel.scrollWidth <= panel.clientWidth+1 && r.left >= p.left && r.right <= p.right+1 &&
        el.contains(document.elementFromPoint(r.x+r.width/2, r.y+r.height/2));
    }"""), "Clipped or obstructed control"


def settings(page):
    find, press = page.locator, page.keyboard.press
    add, save = find("#addSiteSearch"), find("#saveSiteSearch")
    keyword, template = find("#siteKeyword"), find("#siteTemplate")
    error, cancel = find("#siteSearchError"), find("#cancelSiteSearch")

    def draft(site):
        keyword.fill(site["keyword"])
        template.fill(site["template"])

    def accept(revision, previous, sites):
        sent(page, dict(cmd="saveSiteSearch", previous=previous, sites=sites))
        deliver(page, library(revision, site_search=sites), dict(kind="siteSearchResult", ok=True))
        expect(find("#siteSearchRows [data-edit-site]")).to_have_count(len(sites))
        sent(page)

    deliver(page, dict(kind="action", cmd="settings"))
    find('[data-action="siteSearch"]').click()
    add.click()
    draft(DOCS)
    press("Escape")
    expect(add).to_be_visible()
    sent(page)
    add.click()
    expect(keyword).to_have_value("")
    invalid = [dict(DOCS, keyword=k) for k in ("Docs", "tabs", "reading", "1bad", "two words")]
    invalid += [dict(DOCS, template=t) for t in (
        "http://docs.invalid/?q=%s", "https://user@docs.invalid/?q=%s", "https://docs.invalid/%s",
        "https://docs.invalid/?q=part%s", "https://docs.invalid/?q=%s&q=x", "https://docs.invalid/?q=x",
        "https://docs.invalid/?q=%s&lang=%S", "https://docs.invalid/?%00q=%s",
        "https://docs.invalid/?q=%s&k=%s", "https://docs.invalid/?q=%s#section")]
    for site in invalid:
        draft(site)
        save.click()
        expect(error).to_be_visible()
        expect(error).not_to_have_text("")
        sent(page)

    draft(DOCS)
    template.press("Enter")
    sent(page, dict(cmd="saveSiteSearch", previous=[], sites=[DOCS]))
    expect(save).to_be_disabled()
    save.evaluate("el => el.click()")
    sent(page)
    failure = "Save failed <b>retry</b>"
    deliver(page, dict(kind="siteSearchResult", ok=False, error=failure))
    expect(error).to_have_text(failure)
    assert not error.locator("b").count()
    expect(template).to_have_value(DOCS["template"])
    save.click()
    accept(2, [], [DOCS])
    add.click()
    draft(DOCS)
    save.click()
    expect(error).to_be_visible()
    sent(page)
    draft(MAP)
    save.click()
    accept(3, [DOCS], [DOCS, MAP])
    edit = find('[data-edit-site="0"]')
    edit.click()
    expect(template).to_have_value(DOCS["template"])
    draft(NEW)
    deliver(page, library(4, site_search=[DOCS, MAP], reduce_background_memory=True))
    expect(template).to_have_value(NEW["template"])
    save.click()
    accept(5, [DOCS, MAP], [NEW, MAP])
    expect(edit).to_be_focused()
    remove = find('[data-remove-site="1"]')
    remove.click()
    expect(cancel).to_be_focused()
    cancel.click()
    sent(page)
    remove.click()
    find("#confirmSiteRemoval").press("Enter")
    accept(6, [NEW, MAP], [NEW])

    # A changed site list invalidates the open editor even when the size is unchanged.
    edit.click()
    draft(MAP)
    deliver(page, library(7, site_search=[DOCS]))
    expect(error).to_be_visible()
    expect(save).to_be_disabled()
    template.press("Enter")
    sent(page)
    deliver(page, dict(kind="dismiss"))


def shortcuts(page):
    find, press = page.locator, page.keyboard.press
    preview = find("#siteSearchPreview")
    home = find("#query")
    query = 'Café <b data-fake>guide</b> & "notes" #2'
    command = dict(cmd="siteSearch", **DOCS, query=query, other=False)
    for field, change in ((find("#address"), library(8, site_search=[NEW])), (home, library(10))):
        field.fill("@")
        assert find("[data-scope-key]").evaluate_all("rows => rows.map(r => r.dataset.scopeKey)") == [
            "tabs", "bookmarks", "history", "reading"]
        field.fill("@tabs")
        expect(find('#scopeResults[data-scope="tabs"]')).to_be_visible()
        field.fill("@docs ")
        expect(preview).to_be_disabled()
        press("Enter")
        field.fill("@docs " + "é" * 4097)
        press("Alt+Enter")
        field.fill("  @DocS   " + query + "  ")
        expect(find("#siteSearchHost")).to_contain_text("docs.invalid")
        expect(field).to_have_attribute("aria-describedby", "siteSearchPreview")
        assert not find("#panel [data-fake], #panel [data-go]").count()
        field.dispatch_event("compositionstart")
        press("Enter")
        field.dispatch_event("compositionend")
        field.evaluate("""el => el.dispatchEvent(new KeyboardEvent("keydown",
            {key:"Enter",isComposing:true,bubbles:true}))""")
        press("Escape")
        expect(preview).to_be_hidden()
        press("Enter")
        expect(preview).to_be_visible()
        sent(page)
        press("Enter")
        sent(page, command)
        field.fill("@docs " + query)
        press("Alt+Enter")
        sent(page, dict(command, other=True))
        field.fill("@docs " + query + " ")
        (find("#qgo") if field is home else preview).click()
        sent(page, command)
        field.fill("@docsExtra test")
        press("Enter")
        sent(page, dict(cmd="go", url="@docsExtra test"))

        # Replacing or dropping the target cannot redirect an in-progress query.
        field.fill("@docs pending")
        old = preview.element_handle()
        deliver(page, change)
        expect(preview).to_be_disabled()
        old.evaluate("el => el.click()")
        press("Enter")
        press("Escape")
        field.fill("@docs changed term")
        expect(preview).to_be_disabled()
        press("Alt+Enter")
        sent(page)

        # Dismiss only the preview, then reset the entire field. A fresh paste
        # of the same keyword must work without first typing another keyword.
        press("Escape")
        expect(field).to_have_value("@docs changed term")
        if field is home:
            deliver(page, dict(kind="action", cmd="reload"), library(11, site_search=[DOCS]))
        else:
            press("Escape")
        expect(field).to_have_value("")
        field.fill("@docs fresh")
        expect(preview).to_be_enabled()
        sent(page)
        press("Enter")
        sent(page, dict(cmd="siteSearch", **(DOCS if field is home else NEW), query="fresh", other=False))
        if field is not home:
            deliver(page, library(9, site_search=[DOCS]))


def exercise(page):
    page.set_viewport_size(dict(width=480, height=360))
    page.evaluate("() => new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done)))")
    deliver(page, library(1), HOME)
    settings(page)
    shortcuts(page)
    entry, add = page.locator('[data-action="siteSearch"]'), page.locator("#addSiteSearch")
    for lang in ("es", "ru"):
        labels = json.loads((ROOT / "locales" / f"{lang}.json").read_text(encoding="utf-8"))
        deliver(page, dict(kind="locale", locale=lang, labels=labels), dict(kind="action", cmd="settings"))
        expect(entry).to_contain_text(labels["Site search"])
        fits(entry)
        entry.click()
        expect(add).to_have_accessible_name(labels["Add shortcut"])
        fits(add)
        add.click()
        for control in ("#siteKeyword", "#siteTemplate", "#saveSiteSearch", "#cancelSiteSearch"):
            fits(page.locator(control))
        deliver(page, dict(kind="dismiss"))
        page.locator("#query").fill("@docs guide " + lang)
        expect(page.locator("#siteSearchPreview")).to_contain_text(labels["Press Enter to search"])
        fits(page.locator("#siteSearchPreview"))
        page.keyboard.press("Escape")
        sent(page)
    sites = [dict(DOCS, keyword=f"docs{i}") for i in range(32)]
    deliver(page, library(12, site_search=sites), dict(kind="action", cmd="settings"))
    entry.click()
    expect(add).to_be_disabled()
    expect(page.locator("#siteSearchRows [data-edit-site]")).to_have_count(32)
    fits(page.locator('[data-edit-site="31"]'))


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
                    print(engine.name, host, "site search PASS", flush=True)
            finally:
                browser.close()


if __name__ == "__main__":
    main()
