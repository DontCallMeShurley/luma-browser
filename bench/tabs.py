"""Offline Luma tab strip checks. Run at the repository root. Python 3.11+, Playwright."""
import json
import re
from bookmarks import ROOT, shell
from playwright.sync_api import sync_playwright


BRIDGE = """
window.sent = [];
if (window.engine === 'windows') {
    window.chrome ??= {};
    window.chrome.webview = { postMessage: m => sent.push(m), addEventListener: (k,f) => window.deliver = m => f({data:m}) };
} else {
    window.webkit = {messageHandlers:{luma:{postMessage: m => sent.push(JSON.parse(m))}}};
    window.deliver = m => receive(m);
}
"""


def show_initial_tab(page):
    """Make toolbar controls available before interacting with the shell."""
    tab = dict(id=1, title="New tab", url="", pinned=False, busy=False, sleeping=False, mute=False, icon="")
    page.evaluate("state => window.deliver(state)",
                  dict(kind="state", tabs=[tab], active=1, home=True, zoom=100, back=False, forward=False))


# Test bounds before any locator action can automatically scroll the tab into view.
GEOMETRY = """el => {
    if (!el) return null;
    const r = el.getBoundingClientRect(), a = document.querySelector('#tabs').getBoundingClientRect();
    const x = r.left + Math.min(10, r.width / 2), y = r.top + r.height / 2;
    const hit = document.elementFromPoint(x, y);
    const ok = r.width > 0 && r.height > 0 && r.left >= Math.max(0,a.left)-0.6 &&
        r.right <= Math.min(innerWidth,a.right)+0.6 && r.top >= a.top-0.6 && r.bottom <= a.bottom+0.6 &&
        hit && el.contains(hit);
    return {ok, x, y, right:Math.round(r.right), edge:Math.round(a.right)};
}"""


# Measure before Playwright can scroll a clipped command or confirmation into view.
MENU = """menu => {
    const panel = menu.closest('#panel'), box = panel.getBoundingClientRect();
    const rows = Array.from(menu.querySelectorAll('[role=menuitem], .actions button'));
    const fits = box.left >= 0 && box.top >= 0 && box.right <= innerWidth && box.bottom <= innerHeight &&
        panel.scrollWidth <= panel.clientWidth + 1 && panel.scrollHeight <= panel.clientHeight + 1 &&
        rows.every(row => {
            const r = row.getBoundingClientRect();
            const hit = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
            return r.width > 0 && r.height > 0 && r.left >= box.left && r.right <= box.right &&
                r.top >= box.top && r.bottom <= box.bottom && (row.disabled || row.contains(hit));
        });
    return {fits, items: rows.filter(r => !r.disabled).map(r => ({
        cmd: r.dataset.action, id: Number(r.dataset.onid), hint: r.querySelector('kbd')?.textContent || ''
    }))};
}"""


def exercise(page, count, host):
    failures = []
    tabs = [dict(id=6000-7*i, title=f'Sample <{i}> & "title"', url=f"https://tab-{i}.invalid/",
                 pinned=i<2, sleeping=False, busy=False, mute=False, icon="") for i in range(count)]
    strip = page.locator("#tabs")
    selector = lambda t: f'[data-tab="{t["id"]}"]'
    def check(value, name):
        if not value:
            failures.append(name)

    def state(active):
        page.evaluate("m => deliver(m)", dict(kind="state", tabs=tabs, active=active["id"], home=False, zoom=100))
        page.evaluate("() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")
        ordered = strip.locator("[data-tab]").evaluate_all("xs => xs.map(x => Number(x.dataset.tab))")
        check(ordered == [t["id"] for t in tabs], "DOM order")
        ids = strip.locator('[role=tab][aria-selected=true]').evaluate_all("xs=>xs.map(x=>Number(x.dataset.tab))")
        check(ids == [active["id"]], "aria-selected")
        tab = strip.locator(selector(active))
        check(active["title"] in (tab.get_attribute("title") or ""), "title")
        check(strip.get_by_role("tab", name=re.compile(re.escape(active["title"]))).count()==1, "accessible name")
        return tab

    def verify(el, name):
        r = el.evaluate(GEOMETRY)
        check(r["ok"], f'{name} beyond strip or obstructed (right {r["right"]}, edge {r["edge"]})')
        return r

    def commands():
        return page.evaluate("() => sent.splice(0).filter(m => !['panel','ready'].includes(m.cmd))")

    def sent(cmd, item):
        check([(m["cmd"], m.get("id")) for m in commands()] == [(cmd, item["id"])], f"{cmd} target {item['id']}")

    def select(target, label):
        # Pick from tab search to test automatic strip scrolling independently of Playwright.
        page.locator("#tabmenu").click()
        page.locator(f'#rows [data-select="{target["id"]}"]').click()
        sent("select",target)
        tab = state(target)
        verify(tab, label)
        return tab

    def context(target, moves, command=None, keyboard=False, blocked=None):
        tab = strip.locator(selector(target))
        point = verify(tab, "menu target")
        if not point["ok"]:
            return
        active = tab.get_attribute("aria-selected") == "true"
        if keyboard:
            tab.focus()
            page.keyboard.press("Shift+F10")
        else:
            page.mouse.click(point["x"], point["y"], button="right")
        menu = page.locator('#tabContext[role="menu"]')
        details = menu.evaluate(MENU)
        items = {item["cmd"]: item for item in details["items"]}
        check(details["fits"], f"clipped context menu for tab {target['id']}")
        check(len(items) == len(details["items"]), "duplicate menu commands")
        if active or target["pinned"] or blocked:
            reason = blocked or ("active" if active else "pinned")
            check("unloadTab" not in items, f"unload offered for {reason} tab")
        elif command == "unloadTab":
            check(items.get(command, {}).get("id") == target["id"], "missing or mistargeted unload action")
        if not active or blocked:
            check("unloadBackground" not in items, "group unload offered for an ineligible menu")
        elif command == "unloadBackground":
            check(items.get(command, {}).get("id") == target["id"], "missing or mistargeted group action")
        check(items.keys() & {"moveLeft", "moveRight"} == moves, f"move boundary for tab {target['id']}")
        for cmd in {"newRight", *moves}:
            check(items.get(cmd, {}).get("id") == target["id"], f"{cmd} menu target")
        for cmd, key in (("moveLeft", "PageUp"), ("moveRight", "PageDown")):
            if cmd in moves:
                hint = "Ctrl+Shift+" + key if active and host != "macos" else ""
                check(items.get(cmd, {}).get("hint") == hint, f"{cmd} shortcut")
        modifier = "⌘" if host == "macos" else "Ctrl+"
        check(items.get("new", {}).get("hint") == modifier + "T", "new menu shortcut")
        close_hint = modifier + "W" if active else ""
        check(items.get("close", {}).get("hint") == close_hint, "close menu shortcut")
        if keyboard:
            for key, index in (("Home", 0), ("ArrowDown", 1), ("End", -1), ("ArrowUp", -2)):
                page.keyboard.press(key)
                focused = page.evaluate("document.activeElement.dataset.action")
                check(focused == list(items)[index], f"menu focus after {key}")
        if command and command in items:
            check(active == (command == "unloadBackground"), f"wrong selection for {command}")
            if keyboard and command == "unloadBackground":
                page.keyboard.press("Home")
                for _ in range(list(items).index(command)):
                    page.keyboard.press("ArrowDown")
                page.keyboard.press("Enter")
            else:
                menu.locator(f'[data-action="{command}"]').click()
            if command not in ("unloadTab", "unloadBackground"):
                sent(command, target)
        else:
            page.keyboard.press("Escape")
            if keyboard:
                check(tab.evaluate("el => el === document.activeElement"), "restore menu focus")
        check(not menu.is_visible(), "context menu left open")

    state(tabs[2])
    regular = tabs[3]
    for pin in (True, False):
        # Use a non-active tab so a mistaken command targeting the selected tab fails.
        tab = strip.locator(selector(regular))
        r = verify(tab, "context target")
        if r["ok"]:
            page.mouse.click(r["x"], r["y"], button="right")
            menu = page.locator('#panel [data-action="togglePinned"]')
            if not menu.count():
                failures.append("missing togglePinned")
                page.keyboard.press("Escape")
                break
            check(("pin" if pin else "unpin") in menu.inner_text().lower().split(), "pin label")
            menu.click()
            sent("togglePinned",regular)
            tabs.remove(regular)
            regular["pinned"] = pin
            tabs.insert(2, regular)  # Mock the native host returning a new tab order.
            state(next(t for t in tabs if t["id"]==5986))
    select(tabs[0], "first")
    last = select(tabs[-1], "last")
    page.set_viewport_size({"width":560, "height":520})
    page.evaluate("() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")
    verify(last, "last after resize")
    context(tabs[-1], {"moveLeft"})
    close = last.locator(f'button[data-close="{tabs[-1]["id"]}"]')
    check(close.count()==1, "missing close")
    if close.count():
        hint = "⌘W" if host=="macos" else "Ctrl+W"
        check(hint in (close.get_attribute("title") or ""), "close shortcut")
        r = verify(close,"close")
        if r["ok"]:
            page.mouse.click(r["x"], r["y"])
            sent("close", tabs[-1])
    select(tabs[0], "first after resize")
    # Each probe starts with the same host order. The mock records requests
    # without simulating native insertion or movement.
    context(tabs[1], {"moveLeft"}, "moveLeft")
    context(tabs[2], {"moveRight"}, "moveRight")
    context(tabs[3], {"moveLeft", "moveRight"}, "newRight")
    state(tabs[3])
    context(tabs[3], {"moveLeft", "moveRight"}, keyboard=True)
    context(tabs[0], {"moveRight"}, "newRight")

    # Moving a background tab rebuilds the strip. Preserve keyboard focus
    # on that tab, then follow the active tab on a selection-only switch.
    page.set_viewport_size({"width": 480, "height": 360})
    page.evaluate("() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")
    context(tabs[3], {"moveLeft", "moveRight"}, keyboard=True)
    anchor, active = tabs[2], tabs[3]
    context(anchor, {"moveRight"}, "moveRight", keyboard=True)
    tabs[2], tabs[3] = active, anchor
    state(active)
    check(page.evaluate("document.activeElement.dataset.tab") == str(anchor["id"]), "background move focus")
    page.evaluate("window.priorTabs = Array.from(document.querySelectorAll('#tabs [role=tab]'))")
    changed = state(tabs[-1])
    verify(changed, "switched with keyboard focus")
    check(changed.evaluate("el => el === document.activeElement && el.tabIndex === 0"), "selected tab focus")
    check(strip.locator('[role=tab][tabindex="0"]').count() == 1, "single tab stop")
    check(page.evaluate("priorTabs.every((el,i) => el === document.querySelector('#tabs').children[i])"),
          "selection replaced tab nodes")
    page.locator("#address").focus()
    state(tabs[0])
    check(page.evaluate("document.activeElement.id") == "address", "stole address focus")

    # Probe the eligibility rules at 480 x 360 with a pinned tab selected.
    context(tabs[1], {"moveLeft"})
    target = tabs[2]
    original = target.copy()
    for reason, change in (
        ("busy", dict(busy=True)), ("sleeping", dict(sleeping=True)),
        ("home", dict(url="")), ("non-web", dict(url="about:blank")),
        ("malformed", dict(url="https://")), ("user info", dict(url="https://user@tab.invalid/")),
    ):
        target.update(change)
        state(tabs[0])
        context(target, {"moveRight"}, blocked=reason)
        target.update(original)

    panel = page.locator("#panel")
    cancel = panel.locator(".actions [data-action=hide]")
    confirm = panel.locator("#confirmUnload")
    for case in ("cancel", "escape", "navigate", "pin", "activate", "busy", "sleep", "http", "https"):
        # The fourth tab has both move commands. The third can become pinned in place.
        item = tabs[3] if case == "cancel" else target
        if case == "http":
            item["url"] = "http://tab.invalid/path?q=a&b=2#part"
        state(tabs[0])
        moves = {"moveLeft", "moveRight"} if item is tabs[3] else {"moveRight"}
        context(item, moves, "unloadTab")
        check(not commands(), f"command sent before unload confirmation ({case})")
        if not confirm.is_visible():
            failures.append(f"missing unload confirmation ({case})")
            break
        check(panel.evaluate(MENU)["fits"], "clipped unload confirmation")
        check(cancel.evaluate("el => el === document.activeElement"), "Cancel must have initial focus")
        expected = []
        if case in ("cancel", "escape"):
            if case == "cancel":
                cancel.click()
            else:
                page.keyboard.press("Escape")
            check(strip.locator(selector(item)).evaluate("el => el === document.activeElement"),
                  f"unload {case} focus")
        elif case in ("http", "https"):
            if case == "http":
                state(tabs[0])  # An identical host snapshot must keep the confirmation usable.
            confirm.click()
            expected = [dict(cmd="unloadTab", id=item["id"], url=item["url"])]
        else:
            # A host update can arrive after the user opened the confirmation.
            item.update({"navigate": dict(url="https://changed.invalid/"), "pin": dict(pinned=True),
                         "activate": {}, "busy": dict(busy=True), "sleep": dict(sleeping=True)}[case])
            state(item if case == "activate" else tabs[0])
            if confirm.is_visible() and confirm.is_enabled():
                confirm.click()
            elif panel.is_visible():
                page.keyboard.press("Escape")
        check(not panel.is_visible(), f"unload panel stayed open ({case})")
        check(commands() == expected, f"wrong unload payload or stale command ({case})")
        target.update(original)

    # Keep the selected tab between two eligible tabs with the same URL.
    active = tabs[3]
    moves = {"moveLeft", "moveRight"}
    for tab in tabs[4:]:
        tab.update(sleeping=True)
    tabs[4].update(sleeping=False, busy=True)
    tabs[5].update(sleeping=False, url="")
    tabs[6].update(sleeping=False, url="about:blank")
    tabs[7].update(sleeping=False, url="https://user@tab.invalid/")
    tabs[2].update(sleeping=True)
    state(active)
    context(active, moves, blocked="no eligible background tabs")
    tabs[2].update(sleeping=False)
    tabs[-1].update(sleeping=False, url=tabs[2]["url"])
    confirm_group = panel.locator("#confirmUnloadBackground")
    count_label = panel.locator("#unloadBackgroundCount")
    toast = page.locator("#toast")

    def group_message(targets):
        return dict(cmd="unloadBackground", id=active["id"],
                    targets=[dict(id=t["id"], url=t["url"]) for t in targets])

    def ask_group(size, keyboard=False):
        state(active)
        context(active, moves, "unloadBackground", keyboard=keyboard)
        check(not commands(), "group dispatched before confirmation")
        check(panel.evaluate(MENU)["fits"], "clipped group unload confirmation")
        check(count_label.inner_text() == str(size), "wrong number of eligible tabs")
        check(cancel.evaluate("el => el === document.activeElement"), "group Cancel focus")

    for case in ("cancel", "escape", "confirm"):
        ask_group(2, keyboard=case == "escape")
        dialog = panel.get_by_role("alertdialog", name="Unload background tabs?")
        check(dialog.is_visible(), "missing accessible unload dialog")
        check(dialog.get_attribute("aria-describedby") == "unloadSummary unloadWarning", "group description")
        expected = []
        if case == "confirm":
            state(active)  # Same contents with fresh objects must still match.
            confirm_group.click()
            expected = [group_message([tabs[2], tabs[-1]])]
        else:
            if case == "escape":
                page.keyboard.press("Escape")
            else:
                cancel.click()
            check(strip.locator(selector(active)).evaluate("el => el === document.activeElement"),
                  f"group {case} focus")
        check(commands() == expected and not panel.is_visible(), f"group {case} result")

    # Reject the entire request on a stale snapshot, including a newly eligible page.
    for change in ("select", "navigate", "pin", "busy", "sleep", "add", "reorder", "replace"):
        ask_group(2)
        before = [t.copy() for t in tabs]
        if change == "reorder":
            tabs[2], tabs[-1] = tabs[-1], tabs[2]
        elif change == "add":
            tabs[4]["busy"] = False
        elif change == "replace":
            tabs[-1]["id"] = 77777
        elif change != "select":
            tabs[2].update({"navigate": dict(url="https://changed.invalid/"), "pin": dict(pinned=True),
                            "busy": dict(busy=True), "sleep": dict(sleeping=True)}[change])
        state(tabs[0] if change == "select" else active)
        confirm_group.click()
        check(not commands() and not panel.is_visible(), f"stale group dispatched after {change}")
        check(toast.is_visible() and toast.inner_text() == "Tabs changed. No tabs were unloaded.",
              f"missing stale warning after {change}")
        tabs[:] = before
        active = tabs[3]

    # Localized warnings and buttons must fit without scrolling at 480 x 360.
    tabs[-1]["sleeping"] = True
    for code in ("es", "ru", "en"):
        labels = json.loads((ROOT / "locales" / f"{code}.json").read_text(encoding="utf-8")) if code != "en" else {}
        page.evaluate("m => deliver(m)", dict(kind="locale", locale=code, labels=labels))
        ask_group(1)
        check(confirm_group.inner_text() == labels.get("Unload tabs", "Unload tabs"), f"{code} group label")
        cancel.click()
        check(not commands(), f"{code} group cancel")

    # The bridge accepts at most 32,767 encoded bytes, including the envelope.
    batch = tabs[4:9]
    tabs[2]["sleeping"] = True
    for tab in batch:
        tab.update(busy=False, sleeping=False, url="https://tab.invalid/" + "\u00e9" * 3200)
    encoded = json.dumps(group_message(batch), ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    batch[-1]["url"] += "x" * (32767 - len(encoded))
    ask_group(len(batch))
    confirm_group.click()
    check(commands() == [group_message(batch)], "valid maximum-size group rejected")
    batch[-1]["url"] += "x"
    state(active)
    context(active, moves, "unloadBackground")
    check(not commands() and not panel.is_visible() and toast.is_visible() and
          toast.inner_text() == "Too many tab addresses. Unload tabs one at a time.", "oversized group")
    return failures


def main():
    source = shell(None).replace("<script>", "<script>" + BRIDGE, 1)
    failed = 0
    with sync_playwright() as p:
        for engine,hosts in [(p.chromium,("windows",)),(p.webkit,("linux","macos"))]:
            browser = engine.launch(headless=True)
            try:
                for host in hosts:
                    for count in (40,64):
                        errors = []
                        context=browser.new_context(offline=True, service_workers="block", viewport={"width":780,"height":520})
                        context.route("**/*",lambda route:route.abort())
                        page=context.new_page()
                        page.set_default_timeout(6000)
                        page.on("pageerror",lambda e:errors.append(str(e)))
                        page.on("request",lambda _:errors.append("unexpected request"))
                        try:
                            page.evaluate("h => window.engine=h",host)
                            page.set_content(source.replace('const platform = "windows";', f'const platform = "{host}";'))
                            assert page.evaluate("document.documentElement.dataset.platform") == host
                            errors.extend(exercise(page,count,host))
                        except Exception as exc:
                            errors.append(str(exc).splitlines()[0])
                        finally:
                            context.close()
                        print(engine.name,browser.version,host,count,"FAIL" if errors else "PASS",errors,flush=True)
                        failed+=bool(errors)
            finally:
                browser.close()
    raise SystemExit(int(failed>0))


if __name__ == "__main__":
    main()
