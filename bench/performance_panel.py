"""Exercise the Performance panel with synthetic tabs in offline desktop shells."""
import json
import os

from playwright.sync_api import expect, sync_playwright
import psutil

from bookmark_folder import document, offline
from bookmarks import ROOT, shell
from downloads import commands, deliver
from marked_tabs import fixture
from memory_settings import CAPABILITY, library
from settings_search import settle


def exercise(page, host):
    find, press = page.locator, page.keyboard.press
    menu, entry = find("#menu"), find("#panel [data-action=performance]")
    panel = find("#performancePanel")
    close = panel.locator("h3 [data-action=hide]")
    settings = panel.locator("[data-action=settings]")
    unload = panel.locator("[data-action=unloadBackground]")
    memory = panel.locator("[data-switch=toggleMemory]")
    idle = panel.locator("[data-switch=pauseIdleTabs]")
    ready = panel.locator("[data-switch=prepareNextView]")
    spare = panel.locator("[data-switch=spareRenderer]")
    confirm = find("#confirmUnloadBackground")
    tabs = fixture(7)
    pinned, current, busy, sleeper, home, other, last = tabs
    pinned["pinned"] = busy["busy"] = sleeper["sleeping"] = True
    home.update(title="New tab", url="")
    active, revision = current, 0

    def publish(kind="state", **fields):
        nonlocal revision
        if kind != "selection":
            revision += 1
        if kind == "state":
            fields["tabs"] = tabs
        deliver(page, dict(kind=kind, revision=revision, active=active["id"], home=False, zoom=100,
                           back=True, forward=False, recovery=0, reopen=False, max=False, full=False, **fields))

    def counts():
        expect(panel.locator("#performanceTotal")).to_have_text(str(len(tabs)))
        expect(panel.locator("#performanceSleeping")).to_have_text(str(sum(t["sleeping"] for t in tabs)))
        assert not commands(page)

    def open_panel(label="Performance"):
        menu.press("Enter")
        expect(entry).to_have_attribute("aria-haspopup", "dialog")
        expect(entry).to_have_accessible_name(label)
        entry.press("Enter")
        expect(panel).to_have_role("dialog")
        expect(panel).to_have_accessible_name(label)
        expect(close).to_be_focused()
        counts()

    def ask_unload():
        expect(unload).to_have_attribute("data-onid", str(active["id"]))
        unload.press("Enter")
        expect(find("#unloadBackgroundCount")).to_have_text("2")
        expect(find('[role=alertdialog] [data-action=hide]')).to_be_focused()
        assert not commands(page)

    # Saved preferences and a truthy string cannot advertise native capabilities.
    deliver(page, library(1, pause_idle_tabs=True), dict(CAPABILITY, available="true"),
            dict(kind="idleControl", available="true"))
    publish()
    settle(page)
    open_panel()
    expect(memory).to_have_count(0)
    expect(idle).to_have_count(0)
    press("Shift+Tab")
    expect(settings).to_be_focused()
    press("Tab")
    expect(close).to_be_focused()
    press("Escape")
    expect(menu).to_be_focused()

    deliver(page, CAPABILITY, dict(kind="idleControl", available=True))
    open_panel()
    if host == "windows":
        expect(idle).to_be_checked()
        expect(memory).not_to_be_checked()
        expect(ready).not_to_be_checked()
        memory.press("Space")
        assert commands(page) == [dict(cmd="toggleMemory")]
        deliver(page, library(2, reduce_background_memory=True, prepare_next_view=True))
        expect(memory).to_be_checked()
        expect(idle).not_to_be_checked()
        expect(ready).to_be_checked()
        expect(panel.locator("[data-switch=prepareNewTabs]")).not_to_be_checked()
        expect(spare).not_to_be_checked()
        expect(spare).to_have_accessible_description(find("#spareRendererNote").inner_text())
        spare.press("Space")
        assert commands(page) == [dict(cmd="spareRenderer", enabled=True)]
        deliver(page, library(3, spare_renderer=True, reduce_background_memory=True))
        expect(spare).to_be_checked()
        expect(ready).not_to_be_checked()
        focused = spare
    else:
        expect(panel.locator("[data-switch]")).to_have_count(0)
        settings.focus()
        deliver(page, library(2, prepare_new_tabs=True))
        focused = settings
    expect(focused).to_be_focused()

    other["sleeping"] = True
    publish("tabUpdated", index=5, tab=other)
    counts()
    expect(unload).to_be_enabled()
    tabs.pop()
    publish("tabRemoved", index=6, id=last["id"], count=6)
    counts()
    expect(unload).to_be_disabled()
    expect(focused).to_be_focused()
    tabs.append(last)
    other["sleeping"] = False
    publish()
    active = last
    publish("selection")
    counts()
    expect(focused).to_be_focused()
    ask_unload()
    press("Enter")  # Cancel by default.
    expect(find(f'#tabs [data-tab="{active["id"]}"]')).to_be_focused()
    assert not commands(page)

    # A changed address invalidates the original request even at equal count.
    open_panel()
    ask_unload()
    other["url"] = "https://changed.invalid/"
    publish("tabUpdated", index=5, tab=other)
    confirm.press("Enter")
    expect(find("#toast")).to_have_text("Tabs changed. No tabs were unloaded.")
    assert not commands(page)
    open_panel()
    ask_unload()
    confirm.press("Enter")
    targets = [dict(id=t["id"], url=t["url"]) for t in (current, other)]
    assert commands(page) == [dict(cmd="unloadBackground", id=active["id"], targets=targets)]

    expect(find("#toast")).to_be_hidden()
    page.set_viewport_size(dict(width=480, height=320))
    settle(page)
    for language in ("es", "ru"):
        labels = json.loads((ROOT / "locales" / f"{language}.json").read_text(encoding="utf-8"))
        deliver(page, dict(kind="locale", locale=language, labels=labels))
        open_panel(labels["Performance"])
        assert panel.evaluate("""root => {
          const panel = root.closest("#panel"), box = panel.getBoundingClientRect();
          return box.left >= 0 && box.right <= innerWidth && box.top >= 0 && box.bottom <= innerHeight &&
            panel.scrollWidth <= panel.clientWidth + 1 && [...root.querySelectorAll("button,input")].every(el => {
              el.scrollIntoView({block:"center"});
              const r = el.getBoundingClientRect();
              return r.width && r.height && el.contains(document.elementFromPoint(r.x+r.width/2, r.y+r.height/2));
            });
        }"""), f"Clipped Performance controls in {language}"
        settings.press("Enter")
        expect(find("#settingsSearch")).to_be_focused()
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
                    with offline(browser, document(html, host), host) as page:
                        exercise(page, host)
                    print(engine.name, host, "performance panel PASS", flush=True)
            finally:
                browser.close()


if __name__ == "__main__":
    main()
