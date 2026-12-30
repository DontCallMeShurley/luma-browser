"""Offline checks for collapsing local tab groups on all three shell bridges."""
import os

import psutil
from playwright.sync_api import expect, sync_playwright

from bookmark_folder import document, offline
from bookmarks import shell
from downloads import commands, deliver
from marked_tabs import fixture
from memory_settings import library
from tabs import GEOMETRY


NAME = 'Math <i data-forged="1">A & B</i>'


def exercise(page, host):
    tabs = fixture(8)
    pinned, active, a, gap, b, peer, c, last = tabs
    pinned["pinned"], c["sleeping"], b["url"] = True, True, a["url"]
    revision = 0
    strip, menu = page.locator("#tabs"), page.locator("#tabContext")
    press = page.keyboard.press

    def publish(kind="state", **fields):
        nonlocal revision
        if kind != "selection":
            revision += 1
        if kind == "state":
            fields["tabs"] = tabs
        deliver(page, dict(kind=kind, revision=revision, active=active["id"], home=False,
                           back=True, forward=False, zoom=100, reopen=False, max=False,
                           full=False, recovery=0, **fields))

    def tab(row):
        return strip.locator(f'[data-tab="{row["id"]}"]')

    def toggle(row):
        return tab(row).locator("button[data-group-toggle]")

    def mark(row):
        tab(row).press("Shift+Space" if host == "macos" else "Control+Space")

    def context(row, action):
        tab(row).press("Shift+F10")
        menu.locator(f'[data-action="{action}"]').click()

    def create(row):
        context(row, "tabGroup")
        page.locator("#tabGroupName").fill(NAME)
        press("Enter")
        expect(tab(row)).to_be_focused()
        group = tab(row).get_attribute("data-group")
        assert group and not page.locator("[data-forged]").count()
        return group

    def check(hidden=(), marks=()):
        # Compare visible positions independently from the unfiltered native order.
        order = [t["id"] for t in tabs]
        omitted = {t["id"] for t in hidden}
        visible = [i for i in order if i not in omitted]
        marked = {t["id"] for t in marks}
        info = page.evaluate("""() => ({
          ids:state.tabs.map(t => t.id), revision:state.revision, marks:[...markedTabs],
          dom:[...tablist.querySelectorAll('[role=tab]')].map(el => ({
            id:+el.dataset.tab, active:el.getAttribute("aria-selected")==="true",
            pos:+el.getAttribute("aria-posinset"), size:+el.getAttribute("aria-setsize"),
            marked:el.classList.contains("marked")
          }))
        })""")
        assert info["ids"] == order and info["revision"] == revision
        assert set(info["marks"]) == marked and not marked.intersection(omitted)
        rows = info["dom"]
        assert 0 < len(rows) <= 128
        if len(visible) <= 128:
            assert [r["id"] for r in rows] == visible
        assert [r["id"] for r in rows if r["active"]] == [active["id"]]
        for r in rows:
            assert r["size"] == len(visible) and r["pos"] == visible.index(r["id"]) + 1
            assert r["marked"] == (r["id"] in marked)
        # Exhaust every anchor on small strips. One hidden target blocks the whole command.
        if len(tabs) <= 128:
            choices = page.evaluate("""() => state.tabs.map((tab, i) =>
              ["closeOthers", "closeRight"].map(cmd =>
                [canCloseTabs(i, cmd === "closeRight"), tabTargets(cmd, tab.id)]))""")
            for i, options in enumerate(choices):
                for right, (enabled, targets) in enumerate(options):
                    expected = [t["id"] for j, t in enumerate(tabs)
                                if not t["pinned"] and (j > i if right else j != i)]
                    if omitted.intersection(expected):
                        expected = []
                    assert enabled is bool(expected) and targets == expected, (i, right, targets, expected)
        assert not commands(page), "Group operation reached the host"

    def button(row, size, expanded):
        control = toggle(row)
        label = ("Collapse" if expanded else "Expand") + f" group {NAME} ({size} tabs)"
        expect(control).to_have_attribute("data-group-toggle", group)
        expect(control).to_have_attribute("aria-expanded", str(expanded).lower())
        expect(control).to_have_accessible_name(label)
        assert control.evaluate(GEOMETRY)["ok"], "Group toggle is clipped or obstructed"
        return control

    deliver(page, library(1))
    publish()
    members = [a, b, c, last]
    for t in members:
        mark(t)
    group = create(b)
    mark(peer)
    button(b, 4, True).click()
    expect(button(b, 4, False)).to_be_focused()
    hidden = [a, c, last]
    check(hidden, [b, peer])
    tab(b).press("Escape")

    # Directional keys and range marks skip hidden members. A confirmed close
    # may target only the visible pair, even when a hidden tab is between them.
    tab(gap).press("ArrowLeft")
    expect(tab(active)).to_be_focused()
    press("Shift+ArrowRight")
    expect(tab(gap)).to_be_focused()
    check(hidden, [active, gap])
    context(gap, "closeMarked")
    page.locator("#confirmMarked").click()
    targets = [{key: t[key] for key in ("id", "pinned", "url")} for t in (active, gap)]
    assert commands(page) == [dict(cmd="closeMarked", id=active["id"], targets=targets)]
    tab(active).press("Shift+F10")
    for action in ("closeOthers", "closeRight"):
        expect(menu.locator(f'[data-action="{action}"]')).to_be_disabled()
    menu.locator('[data-action="unloadBackground"]').click()
    expect(page.locator("#unloadBackgroundCount")).to_have_text("3")
    press("Escape")
    check(hidden)

    # Collapse from a different member while the group contains the active tab.
    toggle(b).press("Space")
    expect(button(b, 4, True)).to_be_focused()
    active = a
    publish("selection")
    toggle(last).press("Enter")
    expect(button(a, 4, False)).to_be_focused()
    check([b, c, last])
    a.update(title="Live title", mute=True)
    publish("tabUpdated", index=tabs.index(a), tab=a)
    expect(tab(a)).to_contain_text(a["title"])
    expect(button(a, 4, False)).to_be_focused()
    context(a, "tabGroup")
    page.locator("#markGroup").click()
    check(marks=members)
    tab(a).press("Escape")
    toggle(a).click()
    active = b
    publish("selection")
    check()
    button(b, 4, True)

    # Insertion, removal and reordering use native indices even while folded.
    active = gap
    publish("selection")
    toggle(b).click()
    inserted = dict(gap, id=777, title="New tab", url="https://new.invalid/")
    index = tabs.index(a)
    tabs.insert(index, inserted)
    active = inserted
    publish("tabInserted", index=index, tab=inserted, count=len(tabs))
    check(hidden)
    tabs.pop(index)
    active = a  # Closing the active tab can select a previously hidden neighbor.
    publish("tabRemoved", index=index, id=inserted["id"], count=len(tabs))
    check()
    active = gap
    publish("selection")
    toggle(b).click()
    start, end = tabs.index(last), tabs.index(a)
    tabs.insert(end, tabs.pop(start))
    publish("tabMoved", **{"from": start, "to": end, "id": last["id"], "target": a["id"]})
    check(hidden)
    # Losing the representative retains the first remaining member in strip order.
    index = tabs.index(b)
    tabs.pop(index)
    publish("tabRemoved", index=index, id=b["id"], count=len(tabs))
    check([a, c])
    button(last, 3, False)
    last["pinned"] = True
    tabs.insert(1, tabs.pop(tabs.index(last)))
    publish()
    check([c])
    button(a, 2, False)
    index = tabs.index(c)
    tabs.pop(index)
    publish("tabRemoved", index=index, id=c["id"], count=len(tabs))
    check()
    expect(toggle(a)).to_have_count(0)
    expect(tab(a)).to_have_attribute("data-group", group)
    context(a, "tabGroup")
    page.locator("#deleteGroup").click()
    active = tabs[-1]
    publish("selection")
    check()

    # One large range takes the strip from 5,000 virtualized tabs down to two.
    tabs = fixture(5000)
    active, first, middle, last = tabs[0], tabs[1], tabs[2500], tabs[-1]
    publish()
    mark(first)
    page.locator("#address").focus()
    strip.evaluate("el => el.scrollLeft = el.scrollWidth")
    expect(tab(last)).to_be_visible()
    tab(last).click(modifiers=["Shift"], position={"x": 9, "y": 12})
    group = create(last)
    tab(last).press("Escape")
    check()
    button(last, 4999, True).click()
    check(tabs[1:-1])
    button(last, 4999, False)
    middle["title"] = "Previously offscreen"
    publish("tabUpdated", index=2500, tab=middle)
    check(tabs[1:-1])

    # Virtualization can also stay enabled with a collapsed group. Verify
    # the last visible row can be reached and updated at its native index.
    hidden = tabs[1:-1]
    extra = [dict(active, id=i+1) for i in range(150)]
    tabs[2:2] = extra
    publish()
    tab(active).press("End")
    expect(tab(last)).to_be_focused()
    last["title"] = "Visible at the end"
    publish("tabUpdated", index=len(tabs)-1, tab=last)
    expect(tab(last)).to_contain_text(last["title"])
    button(last, 4999, False)
    check(hidden)
    del tabs[2:2+len(extra)]
    publish()
    check(hidden)

    page.locator("#tabmenu").click()
    page.locator("#tabFilterMode").select_option("group:" + group)
    expect(page.locator("#tabGroupCount")).to_have_text("Tabs: 4999")
    page.locator("#filter").fill(middle["title"])
    press("Enter")
    assert commands(page) == [dict(cmd="select", id=middle["id"])]
    active = middle
    publish("selection")
    check()
    button(middle, 4999, True)
    tab(middle).focus()
    for key, target in (("End", last), ("Home", tabs[0]), ("ArrowRight", first)):
        press(key)
        expect(tab(target)).to_be_focused()
        assert tab(target).evaluate(GEOMETRY)["ok"]
        check()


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
                        exercise(page, host)
                    print(engine.name, host, "group collapse PASS", flush=True)
            finally:
                browser.close()


if __name__ == "__main__":
    main()
