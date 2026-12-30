"""Offline Luma tab strip checks. Run at the repository root. Python 3.11+, Playwright."""
import re
from bookmarks import shell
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

    def sent(cmd, item):
        actions = page.evaluate("() => sent.splice(0).filter(m => !['panel','ready'].includes(m.cmd))")
        check([(m["cmd"], m.get("id")) for m in actions] == [(cmd, item["id"])], f"{cmd} target {item['id']}")

    def select(target, label):
        # Pick from tab search to test automatic strip scrolling independently of Playwright.
        page.locator("#tabmenu").click()
        page.locator(f'#rows [data-select="{target["id"]}"]').click()
        sent("select",target)
        tab = state(target)
        verify(tab, label)
        return tab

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
