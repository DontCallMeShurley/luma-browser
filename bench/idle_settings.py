"""Offline checks for the opt-in Windows setting that pauses inactive tabs."""
import argparse
import json
import os

import psutil
from playwright.sync_api import expect, sync_playwright

from bookmark_folder import document, offline
from bookmarks import ROOT, shell
from downloads import commands, deliver
from home_control import SETTINGS, STATE
from memory_settings import CAPABILITY as MEMORY, library
from settings_search import reachable, settle


IDLE = dict(kind="idleControl", available=True)
TITLE = "Pause inactive tabs"


def exercise(page, host):
    find, press = page.locator, page.keyboard.press
    search, empty = find("#settingsSearch"), find("#settingsEmpty")
    switch = find('#idleSetting[data-setting="pauseIdleTabs"] input[data-switch="pauseIdleTabs"]')
    memory, prepare = find('[data-switch="toggleMemory"]'), find('[data-switch="prepareNewTabs"]')

    def unavailable():
        expect(find("#idleSetting, #idleNote, [data-switch=pauseIdleTabs]")).to_have_count(0)
        expect(search).to_have_value(TITLE)
        expect(empty).to_be_visible()
        assert not commands(page)

    def requested(enabled):
        packet, = commands(page)
        assert packet == dict(cmd="pauseIdleTabs", enabled=enabled) and packet["enabled"] is enabled
        # Only the next library snapshot may change the confirmed value.
        assert switch.is_checked() is not enabled
        assert page.evaluate("db.pause_idle_tabs === true") is not enabled

    def confirmed(*, paused=False, reduced=False, prepared=True):
        expect(switch).to_be_enabled()
        expect(memory).to_be_enabled()
        assert (switch.is_checked(), memory.is_checked(), prepare.is_checked()) == (paused, reduced, prepared)
        assert not commands(page)

    page.set_viewport_size(dict(width=480, height=320))
    settle(page)
    # Neither another capability, a saved opt-in nor a truthy string enables support.
    saved = dict(library(1, pause_idle_tabs=True), idleControl=True)
    deliver(page, MEMORY, dict(IDLE, available="true"), saved, STATE, SETTINGS)
    search.fill(TITLE)
    unavailable()
    deliver(page, IDLE)
    if host != "windows":
        unavailable()
        return
    expect(switch).to_be_checked()
    deliver(page, library(2, startup="new", prepare_new_tabs=True))
    confirmed()
    deliver(page, dict(MEMORY, available=False))
    expect(memory).to_have_count(0)
    expect(switch).not_to_be_checked()
    expect(switch).to_have_accessible_name(TITLE)
    expect(switch).to_have_attribute("aria-describedby", "idleNote")
    expect(find("#idleNote")).to_contain_text("5 minutes")
    note = find("#idleNote").inner_text()
    expect(switch).to_have_accessible_description(note)
    reachable(switch)
    reachable(find("#idleNote"))

    press("Escape")
    pages, home = find("#startupPages"), find("#homeUrl")
    draft = "https://draft.invalid/"
    find("#startup").select_option("pages")
    pages.fill(draft + "start")
    home.fill(draft + "home")
    search.fill(TITLE)
    press("Enter")
    expect(switch).to_be_focused()
    press("Space")
    requested(True)
    deliver(page, library(3, pause_idle_tabs=True, prepare_new_tabs=True))
    expect(switch).to_be_focused()
    expect(switch).to_be_checked()
    expect(prepare).to_be_checked()

    # Either memory policy can replace the other. The host confirms the
    # change in a single snapshot, which omits switches that are off.
    deliver(page, MEMORY)
    confirmed(paused=True)
    search.fill("Reduce background memory")
    memory.click()
    assert commands(page) == [dict(cmd="toggleMemory")]
    assert page.evaluate("db.pause_idle_tabs === true && db.reduce_background_memory !== true")
    deliver(page, library(4, reduce_background_memory=True, prepare_new_tabs=True))
    confirmed(reduced=True)
    search.fill(TITLE)
    switch.click()
    requested(True)
    confirmed(reduced=True)
    deliver(page, library(5, pause_idle_tabs=True, prepare_new_tabs=True))
    confirmed(paused=True)

    search.fill("Prepare new tabs while typing")
    prepare.click()
    assert commands(page) == [dict(cmd="prepareNewTabs", enabled=False)]
    deliver(page, library(6, pause_idle_tabs=True))
    confirmed(paused=True, prepared=False)
    search.fill(TITLE)
    switch.click()
    requested(False)
    deliver(page, library(7, pause_idle_tabs=False))
    confirmed(prepared=False)
    deliver(page, dict(IDLE, available=False))
    unavailable()
    deliver(page, IDLE, library(8, pause_idle_tabs="true"))
    expect(switch).not_to_be_checked()
    press("Escape")
    expect(pages).to_have_value(draft + "start")
    expect(home).to_have_value(draft + "home")
    for lang in ("es", "ru"):
        labels = json.loads((ROOT / "locales" / f"{lang}.json").read_text("utf-8"))
        deliver(page, dict(kind="locale", locale=lang, labels=labels))
        search.fill(labels[TITLE])
        expect(switch).to_have_accessible_name(labels[TITLE])
        expect(switch).to_have_accessible_description(labels[note])
        reachable(switch)
    assert not commands(page)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--browser", choices=("chromium", "webkit"))
    args = cli.parse_args()
    if os.name == "nt":
        psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    html = shell(None)
    flags = ["--disable-background-networking", "--disable-component-update", "--disable-sync",
             "--no-proxy-server", "--host-resolver-rules=MAP * ~NOTFOUND"]
    with sync_playwright() as p:
        for engine, hosts in ((p.chromium, ("windows",)), (p.webkit, ("linux", "macos"))):
            if args.browser and args.browser != engine.name:
                continue
            browser = engine.launch(headless=True, args=flags if engine == p.chromium else [])
            try:
                for host in hosts:
                    with offline(browser, document(html, host), host) as page:
                        exercise(page, host)
                    print(engine.name, host, "idle settings PASS", flush=True)
            finally:
                browser.close()


if __name__ == "__main__":
    main()
