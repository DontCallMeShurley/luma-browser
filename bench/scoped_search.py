"""Check local address searches in Luma's production HTML, offline and without a profile."""
import os

import psutil
from playwright.sync_api import expect, sync_playwright

from bookmarks import shell
from downloads import commands
from tabs import BRIDGE


FIXTURE = """() => {
  window.tabsFixture = [
    {id: 8, title: "New tab", url: ""},
    {id: 4, title: "Project <b>draft</b>", url: "https://project.invalid/"},
    {id: 21, title: "Project draft", url: "https://project.invalid/", sleeping: true}
  ];
  window.pushState = () => deliver({kind:"state", active:8, tabs:structuredClone(tabsFixture), home:true, zoom:100});
  const saved = Array.from({length:5000}, (_, i) => ({
    title:'Saved ' + i + ' & "title"', url:"https://saved.invalid/" + i, folders:["Folder " + i]
  }));
  saved[4999].folders.push("Finances");
  saved.push({title:"Bad target", url:"not-a-url"});
  window.full = {stars:saved, history:[saved[1], {title:"Saved again", url:"https://recent.invalid/"}],
    pins:[], show_pins:false, engine:"Google", show_bar:false, theme:"system", locale:"en", startup:"new"};
  window.applyLibrary = () => deliver({kind:"library", revision:1, data:structuredClone(full)});
  applyLibrary();
  pushState();
}"""


def exercise(page):
    page.evaluate(FIXTURE)
    # Let the initial viewport resize run before opening a popup. Windows
    # intentionally closes popups on resize.
    page.evaluate("() => new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done)))")
    address = page.locator("#address")
    search = page.locator("#query")
    local = page.locator("#scopeResults")
    marked = page.locator("#panel .chosen")
    empty = page.locator("#scopeEmpty")
    press = page.keyboard.press
    # A tab ID, not its URL, disambiguates even a sleeping copy after a reorder.
    address.fill("  @TaBs   project ")
    expect(local).to_have_attribute("data-scope", "tabs")
    expect(local.locator("[data-select]")).to_have_count(2)
    expect(local).to_contain_text("Project <b>draft</b>")
    assert not local.locator("b").count()
    press("ArrowUp")
    expect(marked).to_have_attribute("data-select", "21")
    expect(address).to_have_attribute("aria-activedescendant", marked.get_attribute("id"))
    local.locator("[data-select]").first.hover()
    expect(marked).to_have_attribute("data-select", "21")
    assert marked.evaluate("row => getComputedStyle(row).boxShadow.includes('inset')")
    page.evaluate("() => { [tabsFixture[1],tabsFixture[2]] = [tabsFixture[2],tabsFixture[1]]; pushState(); }")
    expect(marked).to_have_attribute("data-select", "21")
    press("Enter")
    assert commands(page) == [{"cmd": "select", "id": 21}]
    assert address.get_attribute("aria-activedescendant") is None

    address.fill("@tabs")
    press("ArrowDown")
    press("ArrowDown")
    page.evaluate("() => { tabsFixture.splice(1,1); pushState(); }")
    press("Enter")
    assert not commands(page), "Enter switched to a neighbour after a close"
    press("ArrowUp")
    press("Alt+Enter")
    assert commands(page) == [{"cmd": "select", "id": 4}]

    address.fill("@bookmarks Finances")
    expect(local.locator("[data-go]")).to_have_count(1)
    expect(local).to_contain_text('Saved 4999 & "title"')
    press("Escape")
    expect(local).to_have_count(0)
    press("Alt+Enter")
    assert commands(page) == [{"cmd": "open", "url": "https://saved.invalid/4999"}]
    search.fill("@bookmarks Saved 1")
    expect(local.locator("[data-go]")).to_have_count(6)
    page.locator("#scopeMore").click()
    expect(page.locator("#filter")).to_have_value("Saved 1")
    expect(page.locator("#rows [data-go]").first).to_have_attribute("data-go", "https://saved.invalid/1")
    press("Escape")
    search.fill("@history recent.invalid")
    page.locator("#qgo").click()
    assert commands(page) == [{"cmd": "go", "url": "https://recent.invalid/"}]
    search.fill("@history")
    local.locator("[data-go]").first.click(button="middle")
    assert commands(page) == [{"cmd": "open", "url": "https://saved.invalid/1"}]
    search.fill("@history saved")
    press("ArrowDown")
    page.evaluate("deliver({kind:'historyUpdated',history:[]})")
    expect(empty).to_be_visible()
    press("Enter")
    assert not commands(page), "Cleared history still selectable"

    for field in (address, search):
        for query in ("@tabs missing", "@history", "@bookmarks Bad target", "@bookmarks no-match"):
            field.fill(query)
            expect(empty).to_be_visible()
            press("Enter")
            press("Escape")
            press("Enter")
            if field is search:
                page.locator("#qgo").click()
            assert not commands(page), "Local search escaped to the host"
            press("Escape")
    address.fill("@bookmarks Saved 4999")
    address.evaluate("""el => el.dispatchEvent(new KeyboardEvent("keydown",
        {key:"Enter", isComposing:true, bubbles:true}))""")
    assert not commands(page)
    local.locator("[data-go]").click()
    assert commands(page) == [{"cmd": "go", "url": "https://saved.invalid/4999"}]

    # Check ordinary suggestions, including repeated results, a cache miss and source replacement.
    page.evaluate("applyLibrary()")
    address.fill("Saved")
    matches = page.locator("#panel [data-go]")
    expect(matches).to_have_count(7)
    press("ArrowDown")
    press("ArrowDown")
    address.fill("Saved ")
    expect(marked).to_have_count(0)
    expect(matches.first).to_have_attribute("data-go", "Saved ")
    address.fill("Saved 1 &")
    expect(matches).to_have_count(2)
    address.fill("Saved 4999")
    expect(matches.nth(1)).to_have_attribute("data-go", "https://saved.invalid/4999")
    page.evaluate("() => { full.stars.splice(4999, 1); applyLibrary(); }")
    expect(matches).to_have_count(1)
    address.fill("nothing")
    address.fill('nothing <img> & "')
    assert not matches.locator("img").count()
    expect(matches.first).to_contain_text('nothing <img> & "')
    press("ArrowDown")
    search.focus()
    expect(matches).to_have_count(0)
    address.fill("@tabsExtra")
    press("Enter")
    assert commands(page) == [{"cmd": "go", "url": "@tabsExtra"}]


def main():
    if os.name == "nt":
        psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    source = shell(None).replace("<script>", "<script>" + BRIDGE, 1)
    with sync_playwright() as p:
        for engine, host in [(p.chromium, "windows"), (p.webkit, "linux"), (p.webkit, "macos")]:
            errors = []
            browser = engine.launch(headless=True)
            try:
                context = browser.new_context(offline=True, accept_downloads=False, service_workers="block",
                                              locale="en-US", viewport={"width": 780, "height": 520})
                context.route("**/*", lambda route: route.abort())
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
                browser.close()


if __name__ == "__main__":
    main()
