"""Check local address searches in Luma's production HTML, offline and without a profile."""
import os

import psutil
from playwright.sync_api import expect, sync_playwright

from bookmarks import shell
from downloads import commands, deliver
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


def scope_picker(page):
    address, home = page.locator("#address"), page.locator("#query")
    picker = page.locator('#scopeResults[data-scope="picker"]')
    options = picker.locator('button[role="option"][data-scope-key]')
    selected = picker.locator('[aria-selected="true"]')
    press = page.keyboard.press

    def opened(field):
        field.fill("")
        page.keyboard.type("@")
        expect(field).to_be_focused()
        expect(field).to_have_attribute("aria-controls", "scopeResults")
        expect(picker).to_have_accessible_name("Search in Luma")
        assert options.evaluate_all("els => els.map(el => el.dataset.scopeKey)") == [
            "tabs", "bookmarks", "history", "reading"]
        assert not picker.locator("[data-go], [data-select]").count()
        assert not commands(page)

    def picked(field, key):
        value = "@" + key + " "
        expect(field).to_have_value(value)
        expect(field).to_be_focused()
        assert field.evaluate("el => [el.selectionStart,el.selectionEnd]") == [len(value)] * 2
        expect(page.locator("#scopeResults")).to_have_attribute("data-scope", key)
        assert field.get_attribute("aria-activedescendant") is None
        assert not commands(page), "Choosing a scope opened a result"
        press("Escape")

    for field, other in ((address, home), (home, address)):
        opened(field)
        press("ArrowUp")
        expect(selected).to_have_attribute("data-scope-key", "reading")
        expect(field).to_have_attribute("aria-activedescendant", selected.get_attribute("id"))
        field.evaluate("""el => el.dispatchEvent(new KeyboardEvent("keydown",
            {key:"Enter",isComposing:true,bubbles:true}))""")
        field.dispatch_event("compositionstart")
        press("Enter")
        field.dispatch_event("compositionend")
        expect(field).to_have_value("@")
        expect(selected).to_have_attribute("data-scope-key", "reading")
        press("Alt+Enter")
        picked(field, "reading")

        opened(field)
        press("ArrowUp")
        press("ArrowDown")
        expect(selected).to_have_attribute("data-scope-key", "tabs")
        press("ArrowDown")
        press("Enter")
        picked(field, "bookmarks")
        opened(field)
        options.nth(2).click()
        picked(field, "history")

        opened(field)
        press("ArrowUp")
        press("Escape")
        expect(picker).to_have_count(0)
        expect(field).to_be_focused()
        expect(field).to_have_value("@")
        for attr in ("aria-activedescendant", "aria-controls", "aria-expanded"):
            assert field.get_attribute(attr) is None
        # Holding Enter while choosing a scope must not open its first result.
        page.keyboard.down("Enter")
        page.keyboard.down("Enter")
        page.keyboard.up("Enter")
        picked(field, "tabs")

        # A detached picker must never rewrite the other input or send a command.
        opened(field)
        detached = options.last.element_handle()
        other.focus()
        expect(picker).to_have_count(0)
        other.fill("draft")
        detached.evaluate("el => el.click()")
        expect(other).to_have_value("draft")
        expect(field).to_have_value("@")
        assert not commands(page)

        # Keep typing through the picker, including partial and unknown handles.
        opened(field)
        page.keyboard.type("TaBs project")
        expect(page.locator('#scopeResults[data-scope="tabs"] [data-select]')).to_have_count(2)
        assert not commands(page)
        press("Escape")
        for suffix in ("ta", "readingExtra"):
            opened(field)
            page.keyboard.type(suffix)
            expect(page.locator("#scopeResults")).to_have_count(0)
            press("Enter")
            assert commands(page) == [dict(cmd="go", url="@" + suffix)]

    opened(home)
    page.locator("#qgo").click()
    picked(home, "tabs")


def exercise(page):
    page.evaluate(FIXTURE)
    # Let the initial viewport resize run before opening a popup. Windows
    # intentionally closes popups on resize.
    page.evaluate("() => new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done)))")
    scope_picker(page)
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
    assert commands(page) == [{"cmd": "openBackground", "id": 8, "url": "https://saved.invalid/1"}]
    search.fill("@history saved")
    press("ArrowDown")
    page.evaluate("deliver({kind:'historyUpdated',history:[]})")
    expect(empty).to_be_visible()
    press("Enter")
    assert not commands(page), "Cleared history still selectable"

    for field in (address, search):
        for query in ("@tabs missing", "@history", "@bookmarks Bad target", "@bookmarks no-match", "@reading"):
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
    reading(page)


def reading(page):
    address, search = page.locator("#address"), page.locator("#query")
    local, more = page.locator('#scopeResults[data-scope="reading"]'), page.locator("#scopeMore")
    links, chosen = local.locator("[data-go]"), local.locator(".chosen")
    press = page.keyboard.press
    base = "https://books.invalid/guide?part=1&lang=en#"
    first = dict(title='Journal <i data-forged="1">Café & "notes"</i>', url=base + "one", time=42, read=False)
    second = dict(first, title="Journal draft", url=base + "two")
    journals = [dict(title=f"Journal {i}", url=f"https://notes.invalid/{i}", time=100-i, read=i % 3 == 0)
                for i in range(9)]
    journals[1:3] = [first, second]
    unsafe = [dict(first, title="Unsafe", url=url) for url in
              ("file:///example", "https://user@site.invalid/", "https://notes.invalid/two words")]

    def publish(revision, entries):
        unrelated = [dict(title="Journal bookmark", url="https://other.invalid/")]
        data = dict(reading=entries, stars=unrelated, history=unrelated, pins=[], engine="Google",
                    show_bar=False, theme="system", locale="en")
        deliver(page, dict(kind="library", revision=revision, historyRevision=1, data=data))

    def urls(rows):
        return rows.evaluate_all("rows => rows.map(el => el.dataset.go)")

    publish(2, [dict(first, title="Notes", url="https://extra.invalid/"), *unsafe, *journals])
    expected = [e["url"] for e in sorted(journals, key=lambda e: e["read"])]
    for field in (address, search):
        field.fill("  @ReAdInG   JoUrNaL  ")
        expect(local).to_have_accessible_name("Reading list")
        assert urls(links) == expected[:6]
        expect(links.first).to_contain_text(first["title"])
        assert not local.locator("[data-forged]").count()
        if field is address:
            press("ArrowUp")
            expect(more).to_have_attribute("aria-selected", "true")
            press("Enter")
        else:
            more.click()
        expect(page.locator("#readingFilter")).to_be_focused()
        expect(page.locator("#readingFilter")).to_have_value("JoUrNaL")
        assert urls(page.locator("#readingRows [data-go]")) == expected
        press("Escape")
        field.fill("@reading unsafe")
        expect(page.locator("#scopeEmpty")).to_have_text("No matching reading list entries")
        press("Alt+Enter")
        press("Escape")
        press("Enter")
        if field is search:
            page.locator("#qgo").click()
        assert not commands(page), "A local-only query reached the host"
        field.fill("@reading CAFÉ")
        assert urls(links) == [first["url"]]
        field.evaluate("""el => el.dispatchEvent(new KeyboardEvent("keydown",
            {key:"Enter",isComposing:true,bubbles:true}))""")
        assert not commands(page)
        press("Alt+Enter")
        assert commands(page) == [dict(cmd="open", url=first["url"])]
        field.fill("@reading PART=1&LANG=EN#TWO")
        press("Enter")
        assert commands(page) == [dict(cmd="go", url=second["url"])]
        assert page.evaluate("db.reading.filter(e => e.title.startsWith('Journal'))") == journals

    # Follow a highlighted URL across reorder, never fall through to its neighbour on deletion.
    address.fill("@reading guide?")
    press("ArrowDown")
    expect(chosen).to_have_attribute("data-go", first["url"])
    publish(3, [second, first])
    assert urls(links) == [second["url"], first["url"]]
    expect(chosen).to_have_attribute("data-go", first["url"])
    detached = chosen.element_handle()
    publish(4, [second])
    expect(chosen).to_have_count(0)
    detached.evaluate("el => el.click()")
    press("Alt+Enter")
    assert not commands(page)
    press("ArrowDown")
    press("Enter")
    assert commands(page) == [dict(cmd="go", url=second["url"])]

    # A pending panel mutation can finish after the user starts a Home search.
    publish(5, [first, second])
    deliver(page, dict(kind="action", cmd="readingList"))
    page.locator("#readingRows [data-reading-remove]").first.click()
    assert commands(page) == [dict(cmd="readingRemove", revision=5, url=first["url"])]
    press("Escape")
    search.fill("@reading journal")
    press("ArrowDown")
    expect(chosen).to_have_attribute("data-go", first["url"])
    deliver(page, dict(kind="readingResult", ok=True, revision=6, entries=[second], backup=True))
    assert urls(links) == [second["url"]]
    expect(chosen).to_have_count(0)
    press("Enter")
    assert not commands(page)
    search.fill("@reading draft")
    page.locator("#qgo").click()
    assert commands(page) == [dict(cmd="go", url=second["url"])]
    assert page.evaluate("db.reading") == [second], "Opening a reading result changed its read status"

    publish(7, journals)
    compact_picker(page)


def compact_picker(page):
    page.set_viewport_size({"width": 560, "height": 375})
    page.evaluate("() => new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done)))")
    for selector in ("#query", "#address"):
        field = page.locator(selector)
        field.fill("@")
        box = page.locator("#scopeBox")
        expect(box.get_by_role("listbox")).to_have_accessible_name("Search in Luma")
        assert box.evaluate("""el => el.scrollHeight <= el.clientHeight && el.scrollWidth <= el.clientWidth &&
            [...el.querySelectorAll('span,kbd')].every(t => t.scrollWidth <= t.clientWidth) &&
            [...el.querySelectorAll('[role=option]')].every(row => {
                const r = row.getBoundingClientRect();
                return row.contains(document.elementFromPoint(r.x+r.width/2, r.y+r.height/2));
            })"""), "Compact picker hides an option or clips its label"
        page.keyboard.press("ArrowUp")
        page.keyboard.press("Enter")
        expect(field).to_have_value("@reading ")
        page.keyboard.press("ArrowUp")
        expect(page.locator("#scopeMore")).to_have_attribute("aria-selected", "true")
        expect(page.locator("#scopeMore")).to_be_in_viewport(ratio=0.99)
        assert page.locator("#panel").evaluate("el => el.scrollHeight <= el.clientHeight"), "Nested scrolling"
        page.keyboard.press("Escape")
    assert not commands(page)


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
