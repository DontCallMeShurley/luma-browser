"""Offline per-window tab group checks for the three Luma desktop shells."""
import json
import os

import psutil
from playwright.sync_api import expect, sync_playwright

from bookmark_folder import document, offline
from bookmarks import ROOT, shell
from downloads import commands, deliver
from marked_tabs import fixture
from memory_settings import library
from tabs import MENU


NAME = 'Café <i data-forged="1">A & B</i>'


def exercise(page, host):
    tabs = fixture(8)
    pinned, active, a, b, c, other = tabs[:6]
    pinned["pinned"], b["sleeping"] = True, True
    c["url"] = a["url"]  # Groups belong to tab IDs, even with repeated addresses.
    revision = 0
    panel, strip = page.locator("#panel"), page.locator("#tabs")
    menu = panel.locator("#tabContext")
    editor = panel.locator("#tabGroupEditor")
    name, choice = editor.locator("#tabGroupName"), editor.locator("#tabGroupChoice")
    save, error = editor.locator("#saveTabGroup"), editor.locator("#tabGroupError")
    field, mode = panel.locator("#filter"), panel.locator("#tabFilterMode")
    results, more = panel.locator("#rows [data-select]"), panel.locator("#moreTabs")
    nav = panel.locator("#tabGroupNav")
    prev, following = nav.locator("#prevTabGroup"), nav.locator("#nextTabGroup")
    press = page.keyboard.press

    def publish(kind="state", **fields):
        nonlocal revision
        if kind != "selection":
            revision += 1
        if kind == "state":
            fields["tabs"] = tabs
        deliver(page, dict(kind=kind, revision=revision, active=active["id"], home=False, back=True,
                           forward=False, zoom=100, reopen=False, max=False, full=False, recovery=0, **fields))

    def tab(row):
        return strip.locator(f'[data-tab="{row["id"]}"]')

    def check(members=(), marked=(), title=NAME, color="rose"):
        # The shell may decorate rendered nodes but must not edit, reorder or persist the tab records.
        expected = {row["id"] for row in members}
        marks = {row["id"] for row in marked}
        state = page.evaluate("""() => ({
          order:state.tabs.map(t => t.id), active:state.active, marks:[...markedTabs],
          visible:[...tablist.children].map(el => ({
            id:+el.dataset.tab, group:el.dataset.group, color:el.dataset.groupColor,
            title:el.title, label:el.getAttribute("aria-label"), marked:el.classList.contains("marked"),
            stripe:getComputedStyle(el).getPropertyValue("--group-color"),
            paint:getComputedStyle(el).backgroundImage
          }))
        })""")
        assert state["active"] == active["id"] and state["order"] == [t["id"] for t in tabs]
        assert set(state["marks"]) == marks and 0 < len(state["visible"]) <= 128
        groups = set()
        for node in state["visible"]:
            assert node["marked"] == (node["id"] in marks)
            if node["id"] in expected:
                groups.add(node["group"])
                assert node["color"] == color and node["stripe"].strip() and "linear-gradient" in node["paint"]
                assert title in node["title"] and title in node["label"]
            else:
                assert not node.get("group") and not node.get("color") and title not in node["title"]
        assert len(groups) == (1 if expected else 0)
        assert not page.locator("[data-forged]").count()
        assert not commands(page), "Group operation sent a native command"
        return next(iter(groups), None)

    def context(row, keyboard=False):
        if keyboard:
            tab(row).focus()
            press("Shift+F10")
        else:
            tab(row).click(button="right", position={"x": 9, "y": 12})
        info = menu.evaluate(MENU)
        assert info["fits"], "Clipped context menu"
        return [item["cmd"] for item in info["items"]]

    def edit(row, keyboard=False, label="Tab group", action="tabGroup"):
        items = context(row, keyboard)
        button = menu.locator(f'[data-action="{action}"]')
        if keyboard:
            for _ in range(items.index(action)):
                press("ArrowDown")
            expect(button).to_be_focused()
            press("Enter")
        else:
            button.click()
        expect(editor).to_have_attribute("role", "dialog")
        expect(editor).to_have_accessible_name(label)
        expect(name).to_be_focused()
        assert editor.evaluate("""el => {
          const panel = el.closest("#panel"), box = panel.getBoundingClientRect();
          return box.left >= 0 && box.right <= innerWidth && box.top >= 0 && box.bottom <= innerHeight &&
            panel.scrollWidth <= panel.clientWidth + 1 && panel.scrollHeight <= panel.clientHeight + 1 &&
            [...el.querySelectorAll("button, input, select")].filter(b => b.offsetWidth).every(b => {
              const r = b.getBoundingClientRect();
              return b.contains(document.elementFromPoint(r.x + r.width/2, r.y + r.height/2));
            });
        }"""), f"Clipped group editor: {label}"
        assert not commands(page)

    def save_as(row, text, color):
        editor.locator(f'input[name=tabGroupColor][value="{color}"]').check()
        name.fill(text)
        name.press("Enter")
        expect(panel).to_be_hidden()
        expect(tab(row)).to_be_focused()

    def mark(row):
        tab(row).press("Shift+Space" if host == "macos" else "Control+Space")

    def clear(row):
        tab(row).press("Escape")

    def search(group):
        page.locator("#tabmenu").click()
        expect(field).to_be_focused()
        expect(mode).to_have_value("all")
        expect(nav).to_be_hidden()
        options = mode.locator('optgroup[label="Tab groups"]')
        expect(options.locator(f'option[value="group:{group}"]')).to_have_text(NAME)
        mode.select_option("group:" + group)

    def matches(group, members, text="", title=NAME, limit=80):
        hits = [t["id"] for t in members if text.lower() in (t["title"] + " " + t["url"]).lower()]
        expect(mode).to_have_value("group:" + group if group else "all")
        expect(field).to_have_value(text)
        if group:
            expect(nav.locator("#tabGroupLabel")).to_have_text(title)
            expect(nav.locator("#tabGroupCount")).to_have_text(f"Tabs: {len(members)}")
        else:
            expect(nav).to_be_hidden()
        assert results.evaluate_all("els => els.map(el => +el.dataset.select)") == hits[:limit]
        assert more.is_visible() == (len(hits) > limit)
        assert not panel.locator("[data-forged]").count()
        assert not commands(page), "Group search activated a tab"

    deliver(page, library(1))
    publish()
    check()
    assert "tabGroup" not in context(pinned)
    press("Escape")
    edit(a, keyboard=True)
    expect(choice).to_have_value("new")
    save.press("Tab")
    expect(editor.locator("h3 [data-action=hide]")).to_be_focused()
    press("Shift+Tab")
    expect(save).to_be_focused()
    for invalid in ("   ", "x"*41, "a\x7fb"):
        name.fill(invalid)
        save.click()
        expect(error).to_have_text("Enter a group name of up to 40 characters.")
        check()
    press("Escape")
    expect(tab(a)).to_be_focused()
    check()
    edit(a)
    save_as(a, "  Study  ", "teal")
    group = check([a], title="Study", color="teal")
    edit(c)
    name.fill(" study ")
    save.click()
    expect(error).to_have_text("That group name is already in use.")
    choice.select_option(group)
    expect(name).to_be_hidden()
    save.click()
    check([a, c], title="Study", color="teal")

    edit(a)
    expect(choice).to_have_value(group)
    expect(name).to_have_value("Study")
    a.update(title="Updated", url="https://changed.invalid/", busy=True)
    publish("tabUpdated", index=tabs.index(a), tab=a)
    save_as(a, NAME, "rose")
    assert check([a, c]) == group
    expect(tab(a)).to_contain_text("Updated")
    edit(other)
    expect(choice.locator(f'option[value="{group}"]')).to_contain_text(NAME)
    editor.locator('.actions [data-action="hide"]').click()
    check([a, c])
    edit(c)
    editor.locator("#removeFromGroup").click()
    check([a])

    # A mixed selection only adds unpinned rows. Group selection replaces unrelated marks.
    for row in (pinned, b, c):
        mark(row)
    edit(c)
    expect(editor.locator("#tabGroupNote")).to_contain_text("Pinned tabs are excluded.")
    expect(editor.locator(".groupCount")).to_have_text("Selected tabs: 2")
    choice.select_option(group)
    save.click()
    check([a, b, c], [pinned, b, c])
    edit(a)
    editor.locator("#markGroup").click()
    check([a, b, c], [a, b, c])
    assert "closeMarked" in context(b)
    menu.locator('[data-action="closeMarked"]').click()
    expect(panel.locator("#markedSummary")).to_contain_text("Tabs to close: 3")
    press("Escape")
    clear(b)
    check([a, b, c])

    # Live edits and moves must keep the selected group and follow the focused result by ID.
    search(group)
    matches(group, [a, b, c])
    expect(prev).to_be_hidden()
    expect(following).to_be_hidden()
    field.fill("uPdaTed")
    matches(group, [a, b, c], "uPdaTed")
    a.update(title="Revised", busy=False)
    publish("tabUpdated", index=tabs.index(a), tab=a)
    press("Enter")
    expect(field).to_be_focused()
    matches(group, [a, b, c], "uPdaTed")
    field.fill("")
    press("ArrowDown")
    expect(results.first).to_be_focused()
    start, end = tabs.index(a), tabs.index(other)
    tabs.insert(end, tabs.pop(start))
    publish("tabMoved", **{"from": start, "to": end, "id": a["id"], "target": other["id"]})
    matches(group, [b, c, a])
    expect(results.last).to_be_focused()
    press("Escape")
    check([a, b, c])
    edit(b)
    stale = save.element_handle()
    index = tabs.index(b)
    tabs.pop(index)
    publish("tabRemoved", index=index, id=b["id"], count=len(tabs))
    expect(panel).to_be_hidden()
    stale.evaluate("button => button.click()")
    check([a, c])
    edit(c)
    tabs.insert(1, tabs.pop(tabs.index(c)))
    c["pinned"] = True
    publish()
    expect(panel).to_be_hidden()
    check([a])
    c["pinned"] = False
    publish()
    check([a])

    def resize(width, height):
        page.set_viewport_size(dict(width=width, height=height))
        page.evaluate("() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")

    resize(480, 360)
    edit(active)
    press("Escape")
    expect(tab(active)).to_be_focused()
    mark(pinned)
    mark(a)
    for lang in ("es", "ru"):
        labels = json.loads((ROOT / "locales" / (lang + ".json")).read_text(encoding="utf-8"))
        deliver(page, dict(kind="locale", locale=lang, labels=labels))
        edit(a, keyboard=True, label=labels["Tab group"])
        expect(editor.locator("#tabGroupNote")).to_contain_text(labels["Pinned tabs are excluded."])
        press("Escape")
        expect(tab(a)).to_be_focused()
        check([a], [pinned, a])
    clear(a)
    deliver(page, dict(kind="locale", locale="en", labels={}))
    resize(1280, 900)
    edit(a)
    active = other
    publish("selection")
    expect(panel).to_be_hidden()
    check([a])
    edit(a)
    editor.locator("#deleteGroup").click()
    check()
    edit(other)
    expect(choice.locator("option")).to_have_count(1)
    press("Escape")

    # Never silently retarget a menu command to the remaining subset.
    mark(a)
    mark(tabs[-1])
    context(a)
    stale = menu.locator('[data-action="tabGroup"]').element_handle()
    removed = tabs.pop()
    publish("tabRemoved", index=len(tabs), id=removed["id"], count=len(tabs))
    stale.evaluate("button => button.click()")
    expect(panel).to_be_hidden()
    check(marked=[a])
    clear(a)

    # Members at opposite ends must survive removal and recreation of their DOM nodes.
    tabs = fixture(5000)
    active, first, last = tabs[0], tabs[1], tabs[-1]
    publish()

    def scroll(fraction):
        page.locator("#address").focus()
        strip.evaluate("""async (el, fraction) => {
          el.scrollLeft = fraction * el.scrollWidth;
          await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));
        }""", fraction)

    mark(first)
    scroll(1)
    expect(tab(first)).to_have_count(0)
    mark(last)
    edit(last)
    save_as(last, NAME, "rose")
    group = check([first, last], [first, last])
    clear(last)
    scroll(0)
    expect(tab(last)).to_have_count(0)
    assert check([first, last]) == group
    edit(first)
    editor.locator("#markGroup").click()
    check([first, last], [first, last])
    scroll(1)
    assert check([first, last], [first, last]) == group
    clear(last)

    # Create a second group spanning two result batches. Switching groups keeps
    # the query, resets the limit and scroll, and never selects a tab by itself.
    archive = tabs[2:102]
    scroll(0)
    mark(archive[0])
    scroll(98 / len(tabs))
    tab(archive[-1]).click(modifiers=["Shift"], position={"x": 9, "y": 12})
    edit(archive[-1])
    save_as(archive[-1], "Archive", "blue")
    second = tab(archive[-1]).get_attribute("data-group")
    assert second and second != group
    clear(archive[-1])
    scroll(0)
    expect(tab(last)).to_have_count(0)
    search(group)
    field.fill("notes")
    matches(group, [first, last], "notes")
    for button, label, key in ((prev, "Previous group", "Up"), (following, "Next group", "Down")):
        expect(button).to_have_accessible_name(label)
        expect(button).to_have_attribute("aria-keyshortcuts", "Alt+Arrow" + key)
    press("Alt+ArrowDown")
    expect(field).to_be_focused()
    matches(second, archive, "notes", "Archive")
    more.press("Enter")
    expect(results.nth(80)).to_be_focused()
    matches(second, archive, "notes", "Archive", 160)
    press("Alt+ArrowDown")
    expect(field).to_be_focused()
    matches(group, [first, last], "notes")
    press("Alt+ArrowUp")
    matches(second, archive, "notes", "Archive")
    assert panel.evaluate("el => el.scrollTop") == 0
    following.press("Space")
    expect(following).to_be_focused()
    matches(group, [first, last], "notes")
    prev.press("Enter")
    expect(prev).to_be_focused()
    matches(second, archive, "notes", "Archive")
    mode.select_option("group:" + group)
    field.fill("invalid/4999")
    matches(group, [first, last], "invalid/4999")
    expect(tab(last)).to_have_count(0)
    press("Enter")
    assert commands(page) == [dict(cmd="select", id=last["id"])]
    active = last
    publish("selection")
    expect(tab(last)).to_have_attribute("aria-selected", "true")

    # Removing one member keeps the filter. Pinning the last drops the option
    # and returns focus to the field, even when the same row still matches.
    search(group)
    tabs.pop(1)
    publish("tabRemoved", index=1, id=first["id"], count=len(tabs))
    matches(group, [last])
    field.fill("invalid/4999")
    press("ArrowDown")
    expect(results.first).to_be_focused()
    stale = results.first.element_handle()
    last["pinned"] = True
    tabs.insert(0, tabs.pop())
    publish()
    stale.evaluate("button => button.click()")
    matches(None, tabs, "invalid/4999")
    expect(field).to_be_focused()
    expect(mode.locator(f'option[value="group:{group}"]')).to_have_count(0)
    field.fill("")
    matches(None, tabs)
    assert panel.evaluate("el => el.scrollTop === 0 && el.scrollWidth <= el.clientWidth + 1")
    mode.select_option("group:" + second)
    matches(second, archive, title="Archive")
    expect(following).to_be_hidden()
    press("Escape")

    # The pinned active tab, a collapsed group and marks are interleaved with
    # eligible tabs. Most eligible IDs are outside the rendered strip.
    sleeper, home = tabs[1], tabs[102]
    sleeper["sleeping"] = True
    home.update(title="New tab", url="")
    publish()
    tab(archive[0]).locator("[data-group-toggle]").click()
    for row in (last, archive[0], sleeper):
        mark(row)
    action, label = "groupUngroupedTabs", "Group ungrouped tabs"
    button = menu.locator(f'[data-action="{action}"]')

    def verify_groups(saved=False):
        expected = [["Archive", [t["id"] for t in archive]]]
        if saved:
            expected.append(["Remaining", [t["id"] for t in [sleeper, *tabs[102:]]]])
        assert page.evaluate("""() => [...tabGroups.values()].map(g => [g.name, [...g.members]])""") == expected
        assert page.evaluate("[state.active, [...markedTabs], markAnchor, [...collapsedGroups]]") == [
            last["id"], [last["id"], archive[0]["id"], sleeper["id"]], sleeper["id"],
            [[int(second), archive[0]["id"]]]]
        assert page.evaluate("state.tabs.map(t => t.id)") == [t["id"] for t in tabs]
        assert page.evaluate("state.tabs[1].sleeping && tablist.childElementCount <= 128")
        assert not commands(page), "Grouping must not select, load or reorder tabs"

    assert action in context(home)
    expect(button).to_have_accessible_name(label)
    expect(button).to_have_attribute("aria-haspopup", "dialog")
    stale = button.element_handle()
    removed = tabs.pop()
    publish("tabRemoved", index=len(tabs), id=removed["id"], count=len(tabs))
    stale.evaluate("el => el.click()")
    expect(panel).to_be_hidden()
    verify_groups()

    edit(last, keyboard=True, label=label, action=action)
    expect(editor.locator(".groupCount")).to_have_text(f"Selected tabs: {len(tabs)-len(archive)-1}")
    expect(choice.locator("option:not([value=new])")).to_have_count(0)
    name.fill("Cancelled")
    press("Escape")
    expect(tab(last)).to_be_focused()
    verify_groups()

    # A move of two offscreen targets invalidates the snapshot, even at equal count.
    edit(archive[0], label=label, action=action)
    name.fill("Stale")
    stale = save.element_handle()
    tabs[-2], tabs[-1] = tabs[-1], tabs[-2]
    publish("tabMoved", **{"from": len(tabs)-2, "to": len(tabs)-1, "id": tabs[-1]["id"], "target": tabs[-2]["id"]})
    expect(panel).to_be_hidden()
    stale.evaluate("el => el.click()")
    verify_groups()
    edit(last, label=label, action=action)
    sleeper["title"] = "Updated while sleeping"
    publish("tabUpdated", index=1, tab=sleeper)
    save_as(last, "Remaining", "amber")
    verify_groups(saved=True)
    expect(tab(sleeper)).to_have_attribute("data-group-color", "amber")
    for row in (home, last):
        assert action not in context(row)
        expect(button).to_have_count(0)
        press("Escape")

    # Create the last member first. The saved folder must still follow strip order.
    tabs = fixture(6)
    for row in tabs:
        row["id"] += 100000
    active, a, other, home, sleeper, copy = tabs
    home.update(url="", title="New tab")
    sleeper.update(sleeping=True, url="http://reading.invalid/a?b=1&c=2")
    copy["url"] = a["url"]
    publish()
    edit(copy)
    save_as(copy, NAME, "rose")
    group = tab(copy).get_attribute("data-group")
    for row in (sleeper, home, a):
        mark(row)
    edit(a)
    choice.select_option(group)
    save.click()
    clear(a)
    edit(other)
    save_as(other, "Separate", "blue")
    tab(a).locator("[data-group-toggle]").click()
    mark(other)
    resize(480, 360)

    # Group unload includes hidden copies, not unrelated marks, Home or sleepers.
    unload = editor.locator("#unloadGroup")
    dialog = panel.get_by_role("alertdialog")
    confirm = dialog.locator("#confirmUnloadBackground")

    def ask_unload():
        edit(a)
        expect(unload).to_be_enabled()
        name.fill("Unsaved rename")
        unload.click()
        expect(dialog).to_be_visible()
        label = dialog.locator("#unloadGroupName")
        expect(label).to_have_attribute("dir", "auto")
        assert label.text_content() == NAME and not panel.locator("[data-forged]").count()
        expect(dialog.locator("#unloadBackgroundCount")).to_have_text("2")
        expect(dialog.locator('.actions [data-action="hide"]')).to_be_focused()
        assert dialog.evaluate(MENU)["fits"] and not commands(page)
        expect(tab(copy)).to_have_count(0)

    ask_unload()
    detached = confirm.element_handle()
    press("Enter")  # Cancel is the default.
    expect(panel).to_be_hidden()
    expect(tab(a)).to_be_focused()
    detached.evaluate("el => el.click()")
    assert not commands(page)
    for change in (dict(url="https://moved.invalid/"), dict(busy=True)):
        ask_unload()
        copy.update(change)
        publish("tabUpdated", index=tabs.index(copy), tab=copy)
        confirm.click()
        expect(panel).to_be_hidden()
        expect(page.locator("#toast")).to_have_text("Tabs changed. No tabs were unloaded.")
        assert not commands(page)
        copy.update(url=a["url"], busy=False)
        publish("tabUpdated", index=tabs.index(copy), tab=copy)
    ask_unload()
    confirm.press("Enter")
    targets = [dict(id=t["id"], url=t["url"]) for t in (a, copy)]
    assert commands(page) == [dict(cmd="unloadBackground", id=active["id"], targets=targets)]
    expect(panel).to_be_hidden()
    expect(tab(a).locator("[data-group-toggle]")).to_have_attribute("aria-expanded", "false")
    assert page.evaluate("[state.active, state.tabs, [...markedTabs]]") == [active["id"], tabs, [other["id"]]]

    bookmark = editor.locator("#bookmarkGroup")
    form = panel.locator("#bookmarkForm")
    folder = form.locator("#newFolder")

    def bookmark_group(keyboard=False):
        edit(a, keyboard=keyboard)
        expect(bookmark).to_have_accessible_name("Bookmark group")
        if keyboard:
            name.fill("Unsaved rename")
            for _ in range(8):
                press("Tab")
                if bookmark.evaluate("el => el === document.activeElement"):
                    break
            expect(bookmark).to_be_focused()
            press("Enter")
        else:
            bookmark.click()
        expect(panel.locator("#bookmarkGroupEditor")).to_have_accessible_name("Bookmark group")
        expect(folder).to_be_focused()
        expect(folder).to_have_value(NAME)
        assert folder.evaluate("el => el.selectionStart === 0 && el.selectionEnd === el.value.length")
        expect(form.locator("#bookmarkGroupCount")).to_have_text("Open pages to save: 3")
        assert not panel.locator("[data-forged]").count() and not commands(page)

    def blocked(message="Open tabs changed. Try again."):
        folder.press("Enter")
        expect(form.locator("#bookmarkError")).to_have_text(message)
        assert not commands(page)
        press("Escape")
        expect(tab(a)).to_be_focused()

    bookmark_group(keyboard=True)
    original = [dict(id=t["id"], url=t["url"]) for t in (a, sleeper, copy)]
    form.locator("#saveBookmark").press("Tab")
    expect(panel.locator("h3 [data-action=hide]")).to_be_focused()
    press("Shift+Tab")
    expect(form.locator("#saveBookmark")).to_be_focused()
    press("Enter")
    assert commands(page) == [dict(cmd="saveMarkedBookmarks", folder=NAME, targets=original)]
    expect(form.locator("#saveBookmark")).to_be_disabled()
    deliver(page, dict(kind="bookmarkResult", ok=False, error="That folder already exists"))
    expect(form.locator("#bookmarkError")).to_have_text("That folder already exists")
    expect(folder).to_be_focused()
    expect(folder).to_have_value(NAME)
    press("Escape")
    expect(tab(a)).to_be_focused()
    bookmark_group()
    sleeper["url"] = "https://changed.invalid/"
    publish("tabUpdated", index=tabs.index(sleeper), tab=sleeper)
    blocked()
    bookmark_group()
    tabs[4], tabs[5] = tabs[5], tabs[4]
    publish()
    blocked()
    bookmark_group()
    tabs.remove(home)  # Even removal of a skipped Home member invalidates the snapshot.
    publish("tabRemoved", index=3, id=home["id"], count=len(tabs))
    blocked()
    sleeper["url"] = "https://large.invalid/" + "\u754c" * 11000
    publish()
    bookmark_group()
    blocked("This bookmark request is too large")

    sleeper["url"] = "http://reading.invalid/a?b=1&c=2"
    publish()
    bookmark_group()
    targets = [dict(id=t["id"], url=t["url"]) for t in (a, copy, sleeper)]
    folder.fill("My reading")
    folder.press("Enter")
    assert commands(page) == [dict(cmd="saveMarkedBookmarks", folder="My reading", targets=targets)]
    updated = library(2)
    updated["data"]["stars"] = [dict(title=t["title"], url=t["url"], folders=["My reading"])
                                for t in (a, copy, sleeper)]
    deliver(page, updated, dict(kind="bookmarkResult", ok=True, count=3, backup=True))
    expect(panel).to_be_hidden()
    expect(tab(a)).to_be_focused()
    expect(tab(a).locator("[data-group-toggle]")).to_have_attribute("aria-expanded", "false")
    assert page.evaluate("[state.active, state.tabs, [...markedTabs]]") == [active["id"], tabs, [other["id"]]]
    assert page.evaluate("id => [...tabGroups.get(+id).members].sort((a,b)=>a-b)", group) == sorted(
        t["id"] for t in targets)
    assert not commands(page)

    # Only the active page, a busy duplicate and a sleeper remain in this group.
    active = a
    copy["busy"] = True
    publish()
    edit(a)
    expect(unload).to_be_disabled()
    press("Escape")
    copy.update(busy=False, pinned=True)
    tabs.insert(0, tabs.pop(tabs.index(copy)))
    publish()
    edit(a)
    expect(unload).to_be_disabled()
    press("Escape")
    assert not commands(page)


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
                    source = document(html, host)
                    with offline(browser, source, host) as page:
                        exercise(page, host)
                    with offline(browser, source, host) as page:
                        tabs = fixture(4)
                        tabs[1].update(title="New tab", url="")
                        deliver(page, library(1), dict(kind="state", revision=1, tabs=tabs,
                                                       active=tabs[0]["id"], home=False, zoom=100))
                        expect(page.locator("#tabs [data-tab]")).to_have_count(4)
                        expect(page.locator("#tabs [data-group]")).to_have_count(0)
                        for creating in (True, False):
                            page.locator("#tabs [data-tab]").nth(1).press("Shift+F10")
                            page.locator('#tabContext [data-action="tabGroup"]').click()
                            if creating:
                                expect(page.locator("#bookmarkGroup")).to_be_hidden()
                                page.locator("#tabGroupName").fill("Home only")
                                page.keyboard.press("Enter")
                        expect(page.locator("#unloadGroup")).to_be_disabled()
                        page.locator("#bookmarkGroup").click()
                        expect(page.locator("#toast")).to_have_text("No open pages to bookmark")
                        expect(page.locator("#tabGroupEditor")).to_be_visible()
                        assert not commands(page)
                    print(engine.name, host, "tab groups PASS", flush=True)
            finally:
                browser.close()


if __name__ == "__main__":
    main()
