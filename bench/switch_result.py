"""Offline tests for switching to exact open URLs from ordinary Luma suggestions."""
import json
import os

import psutil
from playwright.sync_api import expect, sync_playwright

from bookmark_folder import document, offline
from bookmarks import ROOT, shell
from downloads import commands, deliver


URL = "https://book.invalid/path?q=1&v=2#part"
PAST = "https://history.invalid/path"
OTHER = "https://other.invalid/"
LABEL = "Switch to this tab"


def tab(id, url, sleeping=False, busy=False):
    return dict(id=id, url=url, title=f"Document {id}", busy=busy, sleeping=sleeping,
                pinned=False, mute=False, icon="")


def packet(kind, revision, active=1, **kwargs):
    return dict(kind=kind, revision=revision, active=active, home=active == 1, back=False, forward=False,
                max=False, full=False, recovery=0, zoom=100, reopen=False, **kwargs)


def exercise(page):
    addr, query, panel = (page.locator("#" + key) for key in ("address", "query", "panel"))
    switches = panel.locator(".switchTab")
    links = panel.locator("[data-go]")
    press = page.keyboard.press
    stars = [dict(title='Guide <b data-fake>news</b> & "notes"', url=URL),
             dict(title="Guide unavailable", url=OTHER)]
    history = [dict(title="Guide duplicate", url=URL), dict(title="Guide past", url=PAST)]
    data = dict(history=history, stars=stars, pins=[], engine="Google", theme="system", show_bar=False)
    tabs = [tab(1, ""), tab(2, URL, sleeping=True), tab(3, URL), tab(4, URL),
            tab(5, PAST, sleeping=True), tab(6, OTHER, busy=True)]
    deliver(page, dict(kind="library", data=data, revision=1, historyRevision=1), packet("state", 1, tabs=tabs))
    page.evaluate("() => new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done)))")

    def search(field=addr, term="guide"):
        field.focus()
        field.fill("")
        field.fill(term)

    def highlight():
        press("ArrowDown")
        press("ArrowDown")
        expect(panel.locator(".chosen")).to_have_attribute("data-go", URL)

    def switched(id):
        expect(panel).to_be_hidden()
        assert commands(page) == [dict(cmd="select", id=id)]
        assert page.evaluate("""() => suggestionPool.every(row =>
            !row.parentNode && !row.hasAttribute("data-go") && !row.suggestionState &&
            !row.querySelector(".ellipsis").textContent)""")

    def geometry():
        assert panel.evaluate("""p => {
          const box = p.getBoundingClientRect();
          return p.scrollWidth <= p.clientWidth + 1 && [...p.querySelectorAll(".switchResult")].every(group => {
            const [link, button] = group.children;
            const a = link.getBoundingClientRect(), b = button.getBoundingClientRect();
            const hit = document.elementFromPoint(b.left + b.width / 2, b.top + b.height / 2);
            return a.width > 0 && b.width > 0 && a.right <= b.left && button.contains(hit) &&
                   b.right <= box.right && !link.contains(button) && !button.closest("[data-go]");
          });
        }"""), "Clipped or nested switch action"

    search()
    assert links.evaluate_all("rows => rows.map(r => r.dataset.go)") == ["guide", URL, OTHER, PAST]
    expect(switches).to_have_count(2)
    expect(switches.first).to_have_accessible_name(LABEL + " · " + URL)
    expect(switches.last).to_have_attribute("title", LABEL + " · Loads when selected")
    expect(panel.locator("[data-fake]")).to_have_count(0)
    geometry()
    # Default suggestion click, background click and Enter retain their own destinations.
    links.nth(1).click(button="middle")
    assert commands(page) == [dict(cmd="openBackground", id=1, url=URL)]
    expect(addr).to_be_focused()
    links.nth(1).click()
    assert commands(page) == [dict(cmd="go", url=URL)]
    for key, cmd in (("Enter", "go"), ("Alt+Enter", "open")):
        search()
        highlight()
        press(key)
        assert commands(page) == [dict(cmd=cmd, url=URL)]
    search(query)
    switches.last.click()
    switched(5)
    search()
    highlight()
    press("Tab")
    expect(switches.first).to_be_focused()
    press("Shift+Tab")
    expect(addr).to_be_focused()
    press("Tab")
    press("Escape")
    expect(addr).to_be_focused()
    expect(panel).to_be_hidden()
    assert not commands(page)
    search()
    highlight()
    press("Tab")
    press("Alt+Enter")
    assert commands(page) == [dict(cmd="open", url=URL)]

    # A collapsed group's live member outranks the sleeping copy earlier in the strip.
    page.evaluate("""() => {
      const group = {id:nextGroupId++, name:"Project", color:"blue", members:new Set()};
      tabGroups.set(group.id, group);
      assignTabGroup(2, group);
      assignTabGroup(3, group);
      refreshGroups();
      toggleGroup(2);
    }""")
    expect(page.locator('[data-tab="3"]')).to_have_count(0)
    search()
    highlight()
    press("Tab")
    expect(switches.first).to_be_focused()
    press("Enter")
    switched(3)
    deliver(page, packet("selection", 1, active=3))
    expect(page.locator('[data-tab="3"]')).to_have_attribute("aria-selected", "true")
    search()
    switches.first.click()
    switched(4)
    deliver(page, packet("selection", 1))
    search(term="@tabs Document 3")
    expect(switches).to_have_count(0)
    press("Enter")
    assert commands(page) == [dict(cmd="select", id=3)]

    # No host-only, case-folded, query-less or fragment-less comparison.
    similar = [URL.replace("path", "Path"), URL.split("#")[0], URL.replace("?q=1", "?q=2")]
    deliver(page, packet("state", 2, active=3, tabs=[tab(3, URL), *[tab(i+10, u) for i, u in enumerate(similar)]]))
    search()
    expect(switches).to_have_count(0)
    press("Escape")
    deliver(page, packet("state", 3, tabs=tabs[:4]))
    search()
    highlight()
    first = switches.first.element_handle()
    deliver(page, packet("tabUpdated", 4, index=2, tab=tab(3, OTHER)))
    first.evaluate("el => el.click()")
    assert not commands(page)
    expect(panel.locator(".chosen")).to_have_attribute("data-go", URL)
    expect(switches).to_have_count(2)
    old = switches.first.element_handle()
    deliver(page, packet("tabRemoved", 5, id=4, index=3, count=3))
    old.evaluate("el => el.click()")
    expect(switches.first).to_have_attribute("title", LABEL + " · Loads when selected")
    removed = switches.first.element_handle()
    deliver(page, packet("tabRemoved", 6, id=2, index=1, count=2))
    removed.evaluate("el => el.click()")
    expect(switches).to_have_count(1)
    expect(switches.first).to_have_accessible_name(LABEL + " · " + OTHER)
    assert not commands(page)
    deliver(page, packet("tabInserted", 7, tab=tab(7, URL, sleeping=True), index=2, count=3))
    expect(switches).to_have_count(2)
    switches.first.click()
    switched(7)

    # A stale suggestion after a filter edit, invalid delta or scope switch must be harmless.
    search()
    stale = switches.first.element_handle()
    addr.fill("guide unavailable")
    stale.evaluate("el => el.click()")
    expect(switches).to_have_count(1)
    expect(switches.first).to_have_accessible_name(LABEL + " · " + OTHER)
    assert not commands(page)
    stale = switches.first.element_handle()
    deliver(page, packet("tabRemoved", 9, id=3, index=1, count=2))
    expect(switches).to_have_count(0)
    stale.evaluate("el => el.click()")
    assert commands(page) == [dict(cmd="syncTabs")]
    press("Escape")
    search(term="guide unavailable")
    expect(switches).to_have_count(0)
    deliver(page, packet("state", 10, tabs=[tab(1, ""), tab(3, OTHER)]))
    expect(switches).to_have_count(1)
    stale = switches.first.element_handle()
    addr.fill("@bookmarks guide")
    stale.evaluate("el => el.click()")
    expect(switches).to_have_count(0)
    press("Escape")
    assert not commands(page)

    # A moved duplicate gets its own control. A title-only edit preserves button focus.
    deliver(page, packet("state", 11, tabs=tabs[:4]))
    search()
    highlight()
    press("Tab")
    stale = switches.first.element_handle()
    renamed = dict(tabs[2], title="Renamed")
    deliver(page, packet("tabUpdated", 12, index=2, tab=renamed))
    expect(switches.first).to_be_focused()
    expect(addr).to_have_value("guide")
    deliver(page, packet("tabMoved", 13, id=4, target=3, to=2, **{"from": 3}))
    stale.evaluate("el => el.click()")
    assert not commands(page)
    switches.first.click()
    switched(4)
    search()
    stale = switches.first.element_handle()
    deliver(page, dict(kind="library", revision=2, historyRevision=2, data=dict(data, stars=[], history=[])))
    stale.evaluate("el => el.click()")
    expect(switches).to_have_count(0)
    expect(links).to_have_count(1)
    deliver(page, dict(kind="library", revision=3, historyRevision=3, data=data))
    expect(switches).to_have_count(1)
    addr.dispatch_event("compositionstart")
    switches.first.evaluate("el => el.click()")
    addr.dispatch_event("compositionend")
    assert not commands(page)
    press("Escape")

    # Even a new set of search hits every few keystrokes should read a long strip just once.
    page.evaluate("""url => {
      const list = Array.from({length:5000}, (_, i) => ({id:i+1, title:"Title " + i,
        url:i === 4999 ? url : i ? "https://example.invalid/" + i : "",
        busy:false, sleeping:false, pinned:false, mute:false, icon:""}));
      deliver({kind:"state", active:1, revision:14, tabs:list, home:true, zoom:100});
      window.tabReads = 0;
      state.tabs = new Proxy(state.tabs, {get(rows, key) {
        if (typeof key === "string" && Number.isInteger(+key)) window.tabReads++;
        return rows[key];
      }});
    }""", URL)
    search(term="g")
    for text in ("guide", "guide unavailable", "guide", "guide past", "guide"):
        addr.fill(text)
    expect(switches).to_have_count(1)
    assert page.evaluate("window.tabReads") < 5100
    switches.first.click()
    switched(5000)

    page.set_viewport_size(dict(width=500, height=540))
    page.evaluate("() => new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done)))")
    for code in ("es", "ru"):
        labels = json.loads((ROOT / f"locales/{code}.json").read_text(encoding="utf-8"))
        deliver(page, dict(kind="locale", locale=code, labels=labels))
        search()
        expect(switches.first).to_have_attribute("title", labels[LABEL])
        geometry()
        press("Escape")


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
                    print(engine.name, browser.version, host, "switch suggestion passed", flush=True)
            finally:
                browser.close()


if __name__ == "__main__":
    main()
