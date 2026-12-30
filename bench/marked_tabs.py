"""Offline tab marking, moving, pinning, closing, bookmarking and unloading on all shell targets."""
import json
import os

import psutil
from playwright.sync_api import expect, sync_playwright

from bookmark_folder import document, offline
from bookmarks import ROOT, shell
from downloads import commands, deliver
from tabs import GEOMETRY, MENU


def fixture(count):
    # Descending IDs distinguish strip order from ID order or click order.
    return [dict(id=61003 - i * 7, title=f'Tab <{i}> & "notes"', url=f"https://tab.invalid/{i}",
                 pinned=False, sleeping=False, busy=False, mute=False, icon="") for i in range(count)]


def exercise(page, host):
    modifier = "Meta" if host == "macos" else "Control"
    strip = page.locator("#tabs")
    panel = page.locator("#panel")
    menu = panel.locator('#tabContext[role="menu"]')
    confirm = panel.locator("#confirmUnloadBackground")
    close = panel.locator("#confirmMarked")
    cancel = panel.locator('.actions [data-action="hide"]')
    form = panel.locator("#bookmarkForm")
    folder = form.locator("#newFolder")
    save = form.locator("#saveBookmark")
    tabs = fixture(11)
    tabs[0]["pinned"] = True
    tabs[3]["sleeping"] = True
    tabs[4]["url"] = tabs[1]["url"]
    tabs[5]["busy"] = True
    tabs[9]["url"] = ""
    active, revision = 2, 0

    def publish():
        nonlocal revision
        revision += 1
        deliver(page, dict(kind="state", revision=revision, tabs=tabs, active=tabs[active]["id"],
                           home=False, back=True, forward=False, zoom=100, reopen=False,
                           max=False, full=False, recovery=0))

    def tab(i):
        return strip.locator(f'[data-tab="{tabs[i]["id"]}"]')

    def click(i, key=None, button="left"):
        point = tab(i).evaluate(GEOMETRY)
        assert point["ok"], (i, point)
        if key:
            page.keyboard.down(key)
        try:
            page.mouse.click(point["x"], point["y"], button=button)
        finally:
            if key:
                page.keyboard.up(key)

    def check(marked):
        # Include off-screen marks in the model, but expect only rendered IDs in the DOM.
        elements = strip.locator("[data-tab]").evaluate_all("""tabs => tabs.map(el => ({
            id: +el.dataset.tab, marked: el.classList.contains("marked"),
            selected: el.getAttribute("aria-selected") === "true"
        }))""")
        assert 0 < len(elements) <= 128
        if len(tabs) <= 128:
            assert [t["id"] for t in elements] == [t["id"] for t in tabs]
        assert [t["id"] for t in elements if t["selected"]] == [tabs[active]["id"]]
        expected = {tabs[i]["id"] for i in marked}
        assert all(t["marked"] == (t["id"] in expected) for t in elements), elements
        assert not commands(page), "Marking must not activate, load or close a tab"

    def context(i, keyboard=False):
        if keyboard:
            tab(i).focus()
            page.keyboard.press("Shift+F10")
        else:
            click(i, button="right")
        info = menu.evaluate(MENU)
        assert info["fits"], "Clipped marked-tab menu"
        actions = [row["cmd"] for row in info["items"]]
        assert "clearMarks" in actions and len(actions) == len(set(actions)), actions
        return actions

    def ask(i, count, keyboard=False):
        actions = context(i, keyboard)
        assert "unloadMarked" in actions
        if keyboard:
            page.keyboard.press("Home")
            for _ in range(actions.index("unloadMarked")):
                page.keyboard.press("ArrowDown")
            page.keyboard.press("Enter")
        else:
            menu.locator('[data-action="unloadMarked"]').click()
        expect(confirm).to_be_visible()
        expect(panel.locator("#unloadBackgroundCount")).to_have_text(str(count))
        expect(cancel).to_be_focused()
        assert panel.evaluate(MENU)["fits"]
        assert not commands(page), "Unloaded before confirmation"

    def submit(indices):
        confirm.click()
        expect(panel).to_be_hidden()
        targets = [dict(id=tabs[i]["id"], url=tabs[i]["url"]) for i in indices]
        assert commands(page) == [dict(cmd="unloadBackground", id=tabs[active]["id"], targets=targets)]

    def targets_for(indices):
        return [{key: tabs[i][key] for key in ("id", "pinned", "url")} for i in indices]

    def step(i, indices, direction, keyboard=False):
        action = "moveMarked" + direction.title()
        actions = context(i, keyboard)
        assert action in actions
        if keyboard:
            for _ in range(actions.index(action)):
                page.keyboard.press("ArrowDown")
            page.keyboard.press("Enter")
        else:
            menu.locator(f'[data-action="{action}"]').click()
        assert commands(page) == [dict(cmd="moveMarked", direction=direction, targets=targets_for(indices))]
        expect(tab(i)).to_be_focused()
        check(indices)

    def drag(i, dest, indices, allowed):
        tab(i).drag_to(tab(dest))
        expected = dict(cmd="moveMarked", id=tabs[i]["id"], to=tabs[dest]["id"], targets=targets_for(indices))
        assert commands(page) == ([expected] if allowed else [])
        assert page.evaluate("!dragging && !document.querySelector('.tab.dragover')")
        check(indices)

    def ask_close(i, count, keyboard=False):
        assert "closeMarked" in context(i, keyboard)
        if keyboard:
            page.keyboard.press("End")
            page.keyboard.press("Enter")
        else:
            menu.locator('[data-action="closeMarked"]').click()
        dialog = panel.get_by_role("alertdialog")
        expect(dialog).to_have_accessible_name("Close marked tabs?")
        expect(dialog).to_have_accessible_description(
            f"Tabs to close: {count}. Pinned tabs stay open. Unsaved changes may be lost.")
        expect(cancel).to_be_focused()
        assert dialog.evaluate(MENU)["fits"]
        assert not commands(page), "Closed before confirmation"

    def bookmark(i):
        assert "bookmarkMarked" in context(i)
        menu.locator('[data-action="bookmarkMarked"]').click()
        assert not commands(page), "Sent an edit before the user named the folder"
        expect(form).to_be_visible()
        expect(folder).to_be_focused()
        folder.fill("Read")

    def rejected(message):
        save.click()
        assert not commands(page), "Stale or oversized bookmark selection reached the host"
        expect(form.locator("#bookmarkError")).to_have_text(message)
        expect(form.locator("#bookmarkError")).to_be_visible()
        expect(folder).to_have_value("Read")
        expect(save).to_be_enabled()
        page.keyboard.press("Escape")
        expect(panel).to_be_hidden()

    publish()
    check([])
    click(1, modifier)
    click(6, modifier)
    check([1, 6])
    click(6, modifier)
    check([1])
    click(6, modifier)
    click(8, "Shift")
    check([6, 7, 8])
    click(active)
    check([])

    tab(6).focus()
    page.keyboard.press("Shift+Space" if host == "macos" else "Control+Space")
    check([6])
    page.keyboard.press("Shift+ArrowRight")
    expect(tab(7)).to_be_focused()
    check([6, 7])
    page.keyboard.press("Shift+ArrowRight")
    check([6, 7, 8])
    context(7, keyboard=True)
    page.keyboard.press("Escape")
    expect(panel).to_be_hidden()
    expect(tab(7)).to_be_focused()
    check([6, 7, 8])
    page.keyboard.press("Escape")
    check([])

    # The strip still has eligible pages, but none of these marks may be unloaded.
    for i in (0, active, 3, 5, 9):
        click(i, modifier)
    check([0, active, 3, 5, 9])
    assert "unloadMarked" not in context(3)
    menu.locator('[data-action="clearMarks"]').click()
    expect(panel).to_be_hidden()
    check([])

    # Home alone cannot be bookmarked, even when other unmarked pages are available.
    click(9, modifier)
    assert "bookmarkMarked" not in context(9)
    menu.locator('[data-action="clearMarks"]').click()
    check([])

    # Include the boundary runs and let the host move only the eligible ones.
    # A full reply must retain marked IDs, active identity and keyboard focus.
    original = tabs.copy()
    indices = [0, 1, 3, 4, 9]
    for i in reversed(indices):
        click(i, modifier)
    drag(3, 7, indices, False)  # Mixed pinned and regular tabs cannot be dragged together.
    step(3, indices, "left", keyboard=True)
    tabs[2:5] = [tabs[3], tabs[4], tabs[2]]
    tabs[8], tabs[9] = tabs[9], tabs[8]
    active = 4
    publish()
    expect(tab(2)).to_be_focused()
    step(2, [0, 1, 2, 3, 8], "right")
    tabs, active = original, 2
    publish()
    click(active)
    check([])

    click(0, modifier)
    click(1, modifier)
    actions = context(1)
    assert "moveMarkedLeft" not in actions and "moveMarkedRight" in actions
    page.keyboard.press("Escape")
    click(active)
    click(-1, modifier)
    click(-2, modifier)
    actions = context(-2)
    assert "moveMarkedRight" not in actions and "moveMarkedLeft" in actions
    page.keyboard.press("Escape")
    click(active)

    # Drag with real pointer events. Never select the source on mouse-down,
    # cross a pinned boundary, or reorder onto another member of the group.
    indices = [1, 3, 4, 9]
    for i in reversed(indices):
        click(i, modifier)
    drag(3, 4, indices, False)
    drag(3, 0, indices, False)
    drag(1, 7, indices, True)
    drag(9, 2, indices, True)
    tab(3).evaluate("el => tablist.ondragstart({target:el, dataTransfer:{setData(){}}})")
    tabs[1]["url"] = "https://changed.invalid/"
    publish()
    tab(7).evaluate("""el => {
        tablist.ondrop({target:el, preventDefault(){}});
        tablist.ondragend();
    }""")
    check(indices)
    tabs[1]["url"] = tabs[4]["url"]
    publish()
    click(1)  # A click without a drag still selects a marked background tab.
    assert commands(page) == [dict(cmd="select", id=tabs[1]["id"])]
    check([])
    tab(active).drag_to(tab(7))
    assert commands(page) == [dict(cmd="move", id=tabs[active]["id"], to=tabs[7]["id"])]
    tabs[1]["pinned"] = tabs[2]["pinned"] = True
    publish()
    click(1, modifier)
    click(0, modifier)
    drag(1, 2, [0, 1], True)
    drag(0, 4, [0, 1], False)
    click(active)
    tabs[1]["pinned"] = tabs[2]["pinned"] = False
    publish()
    check([])

    # A mixed set has one common destination. Include Home, sleeping, busy, active
    # and duplicate addresses, with IDs in strip order regardless of marking order.
    indices = [0, 1, 2, 3, 4, 5, 9]
    for i in reversed(indices):
        click(i, modifier)
    actions = context(1, keyboard=True)
    assert "pinMarked" in actions and "unpinMarked" not in actions
    for _ in range(actions.index("pinMarked")):
        page.keyboard.press("ArrowDown")
    page.keyboard.press("Enter")
    assert commands(page) == [dict(cmd="pinMarked", pinned=True, targets=targets_for(indices))]
    check([])
    tabs[1]["pinned"] = True
    publish()
    click(0, modifier)
    click(1, modifier)
    actions = context(1)
    assert "unpinMarked" in actions and "pinMarked" not in actions and "closeMarked" not in actions
    expect(menu.locator('[data-action="closeMarked"]')).to_be_disabled()
    menu.locator('[data-action="unpinMarked"]').click()
    assert commands(page) == [dict(cmd="pinMarked", pinned=False, targets=targets_for([0, 1]))]
    check([])

    # Never offer to close the last tab. Keeping even one pinned tab makes it safe.
    tabs[0]["pinned"] = tabs[1]["pinned"] = False
    publish()
    click(0, modifier)
    click(-1, "Shift")
    assert {"closeMarked", "moveMarkedLeft", "moveMarkedRight"}.isdisjoint(context(1))
    expect(menu.locator('[data-action="closeMarked"]')).to_be_disabled()
    page.keyboard.press("Escape")
    tabs[0]["pinned"] = True
    publish()
    ask_close(1, len(tabs) - 1, keyboard=True)
    page.keyboard.press("Enter")
    expect(panel).to_be_hidden()
    expect(tab(1)).to_be_focused()
    check(range(len(tabs)))
    click(active)

    for i in reversed(indices):
        click(i, modifier)
    ask_close(3, 6)
    page.keyboard.press("Shift+Tab")
    expect(close).to_be_focused()
    page.keyboard.press("Tab")
    expect(cancel).to_be_focused()
    page.keyboard.press("Escape")
    expect(tab(3)).to_be_focused()
    check(indices)
    for change in ("url", "pin", "order", "active", "missing"):
        ask_close(3, 6)
        detached = close.element_handle()
        original = [t.copy() for t in tabs]
        if change == "active":
            deliver(page, dict(kind="selection", active=tabs[6]["id"], revision=revision, home=False,
                               back=False, forward=False, zoom=100, reopen=False, max=False, full=False, recovery=0))
        else:
            if change == "url":
                tabs[4]["url"] = "https://changed.invalid/"
            elif change == "pin":
                tabs[1]["pinned"] = True
            elif change == "order":
                tabs[1], tabs[4] = tabs[4], tabs[1]
            else:
                tabs.pop(9)
            publish()
        expect(panel).to_be_hidden()
        tabs = original
        publish()
        detached.evaluate("el => el.click()")
        if change == "missing":
            click(9, modifier)
        check(indices)
    ask_close(3, 6, keyboard=True)
    tabs[4]["title"] = "Background title change"
    publish()
    page.keyboard.press("Tab")
    expect(close).to_be_focused()
    page.keyboard.press("Enter")
    assert commands(page) == [dict(cmd="closeMarked", id=tabs[active]["id"], targets=targets_for(indices[1:]))]
    check([])

    # Localized prompts and menu items remain usable on a short desktop.
    viewport = page.viewport_size
    page.set_viewport_size(dict(width=viewport["width"], height=280))
    click(4, modifier)
    for lang in ("es", "ru"):
        labels = json.loads((ROOT / "locales" / (lang + ".json")).read_text("utf-8"))
        deliver(page, dict(kind="locale", locale=lang, labels=labels))
        assert {"moveMarkedLeft", "moveMarkedRight", "closeMarked"} <= set(context(4))
        for side in ("left", "right"):
            expect(menu.get_by_text(labels["Move marked tabs " + side], exact=True)).to_be_visible()
        menu.get_by_text(labels["Close marked tabs"], exact=True).click()
        expect(panel.get_by_role("alertdialog")).to_have_accessible_name(labels["Close marked tabs?"])
        assert panel.evaluate(MENU)["fits"]
        cancel.click()
    deliver(page, dict(kind="locale", locale="en", labels={}))
    page.set_viewport_size(viewport)
    click(active)
    check([])

    # Six targets easily fit as UTF-16 code units and exceed the bridge's UTF-8 limit.
    original = [t.copy() for t in tabs]
    for t in tabs[1:7]:
        t["url"] += "界" * 1900
    publish()
    click(1, modifier)
    click(6, "Shift")
    drag(4, 8, list(range(1, 7)), False)
    for command in ("pinMarked", "closeMarked", "moveMarkedRight"):
        assert command in context(1)
        menu.locator(f'[data-action="{command}"]').click()
        expect(panel).to_be_hidden()
        expect(page.locator("#toast")).to_have_text("Too many tab addresses. Mark fewer tabs and try again.")
        check(range(1, 7))
    tabs = original
    publish()
    click(active)

    # Include pinned, active, sleeping and busy pages, with two separate IDs
    # for the same address. Exclude marked Home (9) and the unmarked page (10).
    for case in ("cancel", "escape", "stale", "save"):
        click(active)
        click(9, modifier)
        click(0, "Shift")
        check(range(10))
        bookmark(3)
        if case == "cancel":
            cancel.click()
        elif case == "escape":
            page.keyboard.press("Escape")
        elif case == "stale":
            tabs[4]["url"] = "https://changed.invalid/"
            publish()
            rejected("Open tabs changed. Try again.")
            tabs[4]["url"] = tabs[1]["url"]
            publish()
        else:
            targets = [dict(id=t["id"], url=t["url"]) for t in tabs[:9]]
            folder.press("Enter")
            assert commands(page) == [dict(cmd="saveMarkedBookmarks", folder="Read", targets=targets)]
            expect(save).to_be_disabled()
            stars = [dict(url=t["url"], title=t["title"], folders=["Read"]) for t in tabs[:9]]
            data = dict(history=[], pins=[], stars=stars, engine="Google", theme="system")
            deliver(page, dict(kind="library", revision=1, data=data),
                    dict(kind="bookmarkResult", ok=True, count=len(targets), backup=True))
            check([])
        expect(panel).to_be_hidden()
        assert not commands(page), case

    for case in ("cancel", "escape", "stale", "submit"):
        click(active)
        click(6, modifier)
        click(0, "Shift")
        check(range(7))
        ask(4, 3, keyboard=case == "escape")
        if case == "submit":
            submit([1, 4, 6])
            continue
        if case == "stale":
            tabs[4]["url"] = "https://changed.invalid/"
            publish()
            if confirm.is_visible():
                confirm.click()
            tabs[4]["url"] = tabs[1]["url"]
            publish()
        elif case == "cancel":
            cancel.click()
        else:
            page.keyboard.press("Escape")
        expect(panel).to_be_hidden()
        assert not commands(page), case

    # A normal background click still selects only that tab.
    click(active)
    click(1, modifier)
    click(7)
    assert commands(page) == [dict(cmd="select", id=tabs[7]["id"])]
    active = 7
    publish()
    check([])

    # A marked tab can leave the rendered window entirely, then be selected for
    # unloading together with a second tab at the opposite end of the strip.
    tabs, active = fixture(5000), 0
    publish()
    click(1, modifier)
    check([1])

    def scroll(fraction):
        page.locator("#address").focus()
        strip.evaluate("""async (el, fraction) => {
          el.scrollLeft = fraction * el.scrollWidth;
          await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
        }""", fraction)

    scroll(1)
    expect(tab(1)).to_have_count(0)
    click(-1, modifier)
    check([1, -1])
    step(-1, [1, -1], "left")
    ask(-1, 2)
    submit([1, -1])
    scroll(0)
    click(active)
    click(active, modifier)
    scroll(1)
    click(-1, "Shift")
    check(range(len(tabs)))
    scroll(0.5)
    expect(tab(2500)).to_have_count(1)
    check(range(len(tabs)))
    bookmark(2500)
    rejected("This bookmark request is too large")

    # Mark all 5,000 again, with only 100 non-Home pages. This envelope
    # would pass a UTF-16 length check but exceeds the UTF-8 bridge limit.
    scroll(0)
    click(active)
    for i, row in enumerate(tabs):
        row["url"] = f"https://tab.invalid/{i}/" + "界" * 100 if i % 50 == 0 else ""
    publish()
    targets = [dict(id=t["id"], url=t["url"]) for t in tabs if t["url"]]
    packet = json.dumps(dict(cmd="saveMarkedBookmarks", folder="Read", targets=targets),
                        separators=(",", ":"), ensure_ascii=False)
    assert len(packet) < 32768 <= len(packet.encode("utf-8"))
    click(active, modifier)
    scroll(1)
    click(-1, "Shift")
    check(range(len(tabs)))
    scroll(0.5)
    bookmark(2500)
    rejected("This bookmark request is too large")
    tab(2500).focus()
    page.keyboard.press("Escape")
    scroll(0)
    check([])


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
                    print(engine.name, browser.version, host, "marked tabs passed", flush=True)
            finally:
                browser.close()


if __name__ == "__main__":
    main()
