"""Offline regression checks for a 5,000-tab Luma strip. Run from the repository root."""
import os

import psutil
from playwright.sync_api import sync_playwright

from bookmarks import shell
from downloads import commands
from tabs import BRIDGE, GEOMETRY


# Keep the fixture in the page so replaying a native state message doesn't move
# thousands of records across Playwright's transport. Updates replace records.
FIXTURE = """host => {
  const strip = document.querySelector("#tabs"), point = __GEOMETRY__;
  const check = (ok, reason) => { if (!ok) throw Error(reason); };
  check(document.documentElement.dataset.platform === host, "Wrong platform");
  const tabs = Array.from({length: 5000}, (_, i) => ({
    id: 61003 - 7 * i, title: 'Page <' + i + '> & "title"', url: 'https://tab.invalid/' + i,
    pinned: i < 2, busy: false, sleeping: false, mute: false, icon: ""
  }));
  let active, peak = 0;
  const settle = () => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
  const at = i => strip.querySelector('[data-tab="' + tabs[i].id + '"]');
  async function publish() {
    deliver({kind: "state", tabs: tabs.slice(), active, home: false, zoom: 100});
    await settle();
  }
  function verify(label, hit, focus) {
    const assert = (ok, reason) => check(ok, label + " / " + reason);
    const rows = Array.from(strip.querySelectorAll("[data-tab]"));
    const wide = tabs.length > 128;
    if (wide) peak = Math.max(peak, rows.length);
    assert(rows.length > 0 && rows.length <= 128, "live tab count " + rows.length);
    if (!wide) assert(rows.length === tabs.length, "small strip still virtualized");
    const positions = new Map(tabs.map((t, i) => [t.id, i]));
    const box = strip.getBoundingClientRect(), visible = [];
    let previous = -1;
    for (const row of rows) {
      const i = positions.get(+row.dataset.tab), t = tabs[i];
      assert(t && i > previous, "unexpected, duplicate or reordered tab " + row.dataset.tab);
      previous = i;
      assert(row.getAttribute("role") === "tab", "missing tab role");
      assert(row.getAttribute("aria-selected") === String(t.id === active), "wrong selection " + i);
      assert(row.tabIndex === (t.id === active ? 0 : -1), "wrong tab stop " + i);
      if (wide || row.hasAttribute("aria-setsize") || row.hasAttribute("aria-posinset")) {
        assert(+row.getAttribute("aria-setsize") === tabs.length &&
               +row.getAttribute("aria-posinset") === i + 1, "wrong set position " + i);
      }
      assert(row.title.includes(t.title) && row.getAttribute("aria-label")?.includes(t.title), "stale title " + i);
      assert(row.classList.contains("pinned") === t.pinned &&
             !!row.querySelector("[data-close]") === !t.pinned, "wrong pin state " + i);
      const r = row.getBoundingClientRect();
      if (r.right > box.left + 1 && r.left < box.right - 1) visible.push({i, r});
    }
    assert(strip.querySelectorAll('[role=tab][aria-selected=true]').length === 1, "missing selection");
    assert(visible.length > 1 && visible[0].r.left <= box.left + 1 &&
           visible.at(-1).r.right >= box.right - 12, "blank viewport edge");
    for (let j = 1; j < visible.length; j++)
      assert(visible[j].i === visible[j - 1].i + 1 &&
             Math.abs(visible[j].r.left - visible[j - 1].r.right) <= 1, "viewport gap or overlap");
    if (focus != null) {
      const expected = focus === "address" ? document.querySelector("#address") : at(focus);
      assert(expected && document.activeElement === expected, "lost focus " + focus);
    }
    // Check actual painted coordinates before any Playwright locator can auto-scroll.
    const p = point(at(hit));
    assert(p?.ok, "tab " + hit + " clipped or obstructed");
    return {id: tabs[hit].id, x: p.x, y: p.y};
  }
  async function state(index, label, focus) {
    active = tabs[index].id;
    await publish();
    return verify(label, index, focus);
  }
  async function edge(end, focus) {
    const hit = end ? tabs.length - 1 : 0;
    const label = end ? "manual end" : "manual start";
    strip.scrollLeft = end ? strip.scrollWidth : 0;
    await settle();
    verify(label, hit, focus);
    const before = strip.scrollLeft;
    for (const i of [tabs.findIndex(t => t.id === active), hit]) {
      tabs[i] = {...tabs[i], title: "Updated " + tabs[i].title};
      await publish();
      verify(label + " title " + i, hit, focus);
      check(Math.abs(strip.scrollLeft - before) <= 1, label + " jumped on title update " + i);
    }
  }
  window.qa = {
    state, edge, verify, peak: () => peak,
    after: async (label, hit, focus) => { await settle(); return verify(label, hit, focus); },
    pin: async i => {
      const [target] = tabs.splice(i, 1);
      tabs.splice(2, 0, {...target, pinned: true});
      await publish();
      strip.scrollLeft = 0;
      await settle();
      verify("pin a background tab", 2);
    },
    left: async i => {
      [tabs[i-1], tabs[i]] = [tabs[i], tabs[i-1]];
      await publish();
      verify("background move", i-1, i-1);
    },
    shrink: () => {
      tabs.length = 64;
      return state(63, "shrink to 64", "address");
    }
  };
}""".replace("__GEOMETRY__", GEOMETRY)


def exercise(page, host):
    page.evaluate(FIXTURE, host)

    def sent(cmd, target):
        actual = commands(page)
        expected = [dict(cmd=cmd, id=target["id"])]
        if actual != expected:
            raise AssertionError(f"Expected {expected}, got {actual}")

    def key(name, index):
        page.keyboard.press(name)
        return page.evaluate("([name,i]) => qa.after(name, i, i)", [name, index])

    # The toolbar becomes focusable when the first native tab state arrives.
    page.evaluate("qa.state(0, 'initial')")
    page.locator("#address").focus()
    page.evaluate("qa.state(2500, 'middle', 'address')")
    page.locator("#tabs [aria-selected=true]").focus()
    page.evaluate("qa.state(4999, 'select last', 4999)")
    page.evaluate("qa.edge(false, 4999)")
    target = page.evaluate("qa.verify('context target', 4)")
    page.mouse.click(target["x"], target["y"], button="right")
    page.locator("#tabContext [data-action=togglePinned]").click()
    sent("togglePinned", target)
    page.evaluate("qa.pin(4)")

    page.evaluate("qa.state(2, 'select pinned')")
    page.locator("#tabs [aria-selected=true]").focus()
    key("Home", 0)
    key("ArrowRight", 1)
    page.evaluate("qa.edge(true, 1)")
    key("End", 4999)
    target = key("ArrowLeft", 4998)
    page.keyboard.press("Enter")
    sent("select", target)
    page.evaluate("qa.state(4998, 'keyboard selection', 4998)")

    target = key("ArrowLeft", 4997)
    page.keyboard.press("Shift+F10")
    page.locator("#tabContext [data-action=moveLeft]").click()
    sent("moveLeft", target)
    page.evaluate("qa.left(4997)")
    # Walk beyond a viewport without changing the selected tab.
    for _ in range(14):
        page.keyboard.press("ArrowLeft")
    page.evaluate("qa.after('keyboard scroll', 4982, 4982)")
    page.evaluate("qa.state(4999, 'selection follows focus', 4999)")
    for width in (1080, 560):
        page.set_viewport_size(dict(width=width, height=520))
        page.evaluate("w => qa.after('resize ' + w, 4999, 4999)", width)
    page.locator("#address").focus()
    page.evaluate("qa.shrink()")
    page.evaluate("qa.state(0, 'first after shrink', 'address')")
    remaining = commands(page)
    if remaining:
        raise AssertionError(f"Unexpected actions {remaining}")
    return page.evaluate("qa.peak()")


def main():
    if os.name == "nt":
        psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    elif hasattr(os, "nice"):
        os.nice(5)
    source = shell(None).replace("<script>", "<script>" + BRIDGE, 1)
    failed = False
    with sync_playwright() as p:
        for engine, hosts in [(p.chromium, ("windows",)), (p.webkit, ("linux", "macos"))]:
            browser = engine.launch(headless=True)
            try:
                for host in hosts:
                    errors = []
                    context = browser.new_context(offline=True, service_workers="block", accept_downloads=False,
                                                  viewport=dict(width=780, height=520), locale="en-US")
                    try:
                        context.route("**/*", lambda route: route.abort())
                        page = context.new_page()
                        page.set_default_timeout(5000)
                        page.on("pageerror", lambda exc: errors.append(str(exc)))
                        page.on("request", lambda _: errors.append("Unexpected network request"))
                        page.evaluate("h => window.engine = h", host)
                        page.set_content(source.replace('const platform = "windows";', f'const platform = "{host}";'))
                        peak = exercise(page, host)
                    except Exception as exc:
                        errors.append(str(exc))
                    finally:
                        context.close()
                    result = errors if errors else f"PASS, peak observed {peak} live tabs out of 5000"
                    print(engine.name, browser.version, host, result, flush=True)
                    failed |= bool(errors)
            finally:
                browser.close()
    raise SystemExit(int(failed))


if __name__ == "__main__":
    main()
