"""Offline history paging, site grouping and deletion checks for all three Luma targets."""
from datetime import datetime, timezone
import json
import os
import re
from urllib.parse import urlsplit

import psutil
from playwright.sync_api import expect, sync_playwright

from bookmark_folder import document, offline
from bookmarks import ROOT, shell
from downloads import commands, deliver


def groups(visits):
    result = {}
    for visit in visits:
        result.setdefault(urlsplit(visit["url"]).hostname, []).append(visit)
    return result


def exercise(page):
    page.set_viewport_size({"width": 560, "height": 520})
    # History closes on resize. Let the initial resize event reach the shell first.
    page.evaluate("() => new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done)))")
    today = page.evaluate("new Date(2026, 2, 9).getTime() / 1000")
    page.clock.set_fixed_time(datetime.fromtimestamp(today + 43200, timezone.utc))
    apex, www, child = "alpha.invalid", "www.alpha.invalid", "news.alpha.invalid"
    hostile = 'Needle <b data-injected="1">Notes & "maps"</b>'
    visits = []
    for i in range(400):
        host = [apex, www, f"host-{i}.invalid"][i % 3]
        host = {0: "ALPHA.invalid:8443", 2: child, 5: "x" * 52 + ".invalid"}.get(i, host)
        if i % 3 == 2 and 250 <= i < 300:
            host = "late.invalid"
        title = hostile if i == 1 else ("Other" if i % 11 == 0 else "Needle") + f" {i}"
        visits.append(dict(title=title, url=f"https://{host}/{i}?a=1&b=2", time=today + 255 - i))

    def library(history, revision):
        data = dict(history=history, stars=[], pins=[], engine="Google", theme="system")
        deliver(page, dict(kind="library", data=data, historyRevision=revision))

    def prepend(host, revision):
        visits.insert(0, dict(title="New needle", url=f"https://{host}/{revision}", time=today + 300 + revision))
        visits.pop()
        deliver(page, dict(kind="historyUpdated", history=visits, historyRevision=revision))

    panel = page.locator("#panel")
    search, site, dates = (panel.locator("#" + key) for key in ("filter", "historyHost", "historyRange"))
    toggle, more = panel.locator("#groupHistory"), panel.locator("#moreHistory")
    order = panel.locator("#historyOrder")
    summaries = panel.locator("#rows details > summary[data-history-host]")
    rows = panel.locator("#rows [data-go]")
    remove, confirm = panel.locator("#deleteMatches"), panel.locator("#confirmMatches")

    def detail(name):
        return panel.locator("#rows details").filter(has=page.locator(f'summary[data-history-host="{name}"]'))

    def links(locator, expected):
        expect(locator).to_have_count(len(expected))
        actual = locator.evaluate_all("links => links.map(el => el.dataset.go)")
        assert actual == [v["url"] for v in expected], actual
        expect(page.locator("[data-injected]")).to_have_count(0)

    def check_groups(matches, limit=32, by_pages=False):
        expected = groups(matches)
        ranked = sorted(expected, key=lambda name: -len(expected[name])) if by_pages else list(expected)
        expect(summaries).to_have_count(min(len(expected), limit))
        actual = summaries.evaluate_all("rs => rs.map(r => [r.dataset.historyHost, r.textContent])")
        assert [host for host, _ in actual] == ranked[:limit], actual
        for host, text in actual:
            assert host in text and re.findall(r"\d+", text.replace(host, "")) == [str(len(expected[host]))], text
        assert panel.evaluate("""el => {
          const r = el.getBoundingClientRect();
          return r.left >= 0 && r.right <= innerWidth && r.top >= 0 && r.bottom <= innerHeight &&
                 el.scrollWidth <= el.clientWidth + 1;
        }"""), "Clipped history panel"

    library(visits, 20)
    deliver(page, dict(kind="state", active=1, home=True, zoom=100, tabs=[dict(id=1, title="New tab", url="")]),
            dict(kind="action", cmd="history"))
    expect(search).to_be_focused()
    expect(toggle).to_have_attribute("aria-pressed", "false")
    expect(toggle).to_have_text("Group by site")
    expect(order).to_be_hidden()
    expect(more).to_have_text("Show more visits")
    links(rows, visits[:32])
    expect(rows.nth(1)).to_contain_text(hostile)
    search.press("ArrowDown")
    expect(rows.first).to_be_focused()
    rows.first.press("ArrowUp")
    expect(search).to_be_focused()
    more.press("Enter")
    links(rows, visits[:64])
    expect(rows.nth(32)).to_be_focused()
    show_all = panel.locator("#allHistory")
    expect(show_all).to_have_text("Show all visits")
    show_all.press("Enter")
    links(rows, visits)
    expect(rows.nth(64)).to_be_focused()
    expect(more).to_be_hidden()
    expect(show_all).to_be_hidden()

    toggle.press("Space")
    expect(toggle).to_have_attribute("aria-pressed", "true")
    expect(order).to_have_accessible_name("Sort sites")
    expect(order).to_have_value("recent")
    expect(more).to_have_text("Show more sites")
    check_groups(visits)
    expect(panel.locator("#rows details[open]")).to_have_count(0)
    expect(remove).to_have_count(0)
    last_site = summaries.nth(31).get_attribute("data-history-host")
    summaries.nth(31).press("Enter")
    expect(detail(last_site).locator("[data-go]")).to_have_count(1)
    search.focus()
    extra = dict(title="Extra", url="https://edge.invalid/", time=today)
    deliver(page, dict(kind="historyUpdated", history=[extra, *visits[:-1]], historyRevision=21))
    expect(summaries.nth(32)).to_have_attribute("data-history-host", last_site)
    expect(detail(last_site)).to_have_js_property("open", True)
    expect(search).to_be_focused()
    deliver(page, dict(kind="historyUpdated", history=visits, historyRevision=22))
    # Counts cover the whole list. A site first seen near the end can rank third.
    order.select_option(label="Most pages")
    check_groups(visits, by_pages=True)
    expect(summaries.nth(2)).to_have_attribute("data-history-host", "late.invalid")
    search.press("ArrowDown")
    expect(summaries.first).to_be_focused()
    summaries.first.press("ArrowRight")
    first = detail(apex).locator("[data-go]")
    links(first, groups(visits)[apex][:32])
    summaries.first.press("ArrowDown")
    expect(first.first).to_be_focused()
    first.first.press("ArrowLeft")
    expect(summaries.first).to_be_focused()
    summaries.first.press("ArrowLeft")
    summaries.first.press("ArrowDown")
    expect(summaries.nth(1)).to_be_focused()
    summaries.nth(31).press("ArrowDown")
    check_groups(visits, 64, by_pages=True)
    expect(summaries.nth(32)).to_be_focused()
    assert not commands(page)
    toggle.click()
    expect(order).to_be_hidden()
    links(rows, visits[:32])
    toggle.click()
    expect(order).to_have_value("pages")
    order.select_option("recent")
    more.press("Enter")
    check_groups(visits, 64)
    expect(summaries.nth(32)).to_be_focused()
    expect(show_all).to_have_text("Show all sites")
    show_all.press("Enter")
    check_groups(visits, len(groups(visits)))
    expect(summaries.nth(64)).to_be_focused()
    expect(more).to_be_hidden()
    expect(show_all).to_be_hidden()
    first, second = detail(apex), detail(www)
    first.locator("summary").press("Enter")
    links(first.locator("[data-go]"), groups(visits)[apex][:32])
    second.locator("summary").click()
    links(second.locator("[data-go]"), groups(visits)[www][:32])
    expect(second.locator("[data-go]").first).to_contain_text(hostile)
    site_more = first.locator(".moreHistorySite")
    expect(site_more).to_have_text("Show more visits")
    site_more.press("Enter")
    links(first.locator("[data-go]"), groups(visits)[apex][:64])
    expect(first.locator("[data-go]").nth(32)).to_be_focused()
    links(second.locator("[data-go]"), groups(visits)[www][:32])

    # A new host moves the open groups. Focus must follow the URL, not its old ordinal.
    selected = first.locator("[data-go]").nth(4)
    selected.focus()
    url = selected.get_attribute("data-go")
    prepend("recent.invalid", 23)
    expect(summaries.first).to_have_attribute("data-history-host", "recent.invalid")
    for group in (first, second):
        expect(group).to_have_js_property("open", True)
    expect(first.locator(f'[data-go="{url}"]')).to_be_focused()
    assert not commands(page)

    site.select_option(child)
    dates.select_option("1")
    search.fill("  NeEdLe  ")
    matching = lambda: [i for i, v in enumerate(visits)
                        if today <= v["time"] < today + 86400 and "needle" in v["title"].lower()]
    check_groups([v for v in groups(visits)[child] if "needle" in v["title"].lower()])
    expect(more).to_be_hidden()
    expect(remove).to_have_text("Delete matches (1)")
    remove.evaluate("el => window.staleDelete = el")
    site.select_option("")
    page.evaluate("window.staleDelete.click()")
    expect(confirm).to_have_count(0)
    expect(remove).to_have_text(f"Delete matches ({len(matching())})")
    remove.focus()
    deliver(page, dict(kind="historyUpdated", history=visits, historyRevision=24))
    expect(search).to_be_focused()
    search.focus()
    search.evaluate("el => el.setSelectionRange(2, 6, 'backward')")
    prepend("new.invalid", 25)
    expect(search).to_be_focused()
    assert search.evaluate("el => [el.selectionStart, el.selectionEnd, el.selectionDirection]") == [2, 6, "backward"]
    expect(dates).to_have_value("1")
    check_groups([visits[i] for i in matching()])
    expect(remove).to_have_text(f"Delete matches ({len(matching())})")
    expect(panel.locator("[data-action=clear]")).to_have_text("Clear all history")

    # Confirmations cannot survive new history, including a click queued on the old button.
    remove.press("Enter")
    expect(panel.locator("#keepMatches")).to_be_focused()
    panel.locator("#keepMatches").press("Enter")
    expect(remove).to_be_focused()
    remove.click()
    confirm.evaluate("el => window.staleConfirm = el")
    prepend("later.invalid", 26)
    expect(confirm).to_have_count(0)
    expect(search).to_be_focused()
    page.evaluate("window.staleConfirm.click()")
    assert not commands(page)
    indices = matching()
    matched = [visits[i] for i in indices]
    assert len(groups(matched)) > 64 and len(groups(matched)[apex]) > 64
    check_groups(matched)
    order.select_option("pages")
    check_groups(matched, by_pages=True)
    search.fill("needle 15")
    check_groups([v for v in matched if "needle 15" in v["title"].lower()], by_pages=True)
    search.fill("needle")
    check_groups(matched, by_pages=True)
    expect(remove).to_have_text(f"Delete matches ({len(indices)})")
    remove.click()
    confirm.press("Enter")
    assert commands(page) == [dict(cmd="removeHistoryMatches", historyRevision=26, indices=indices)]
    remaining = [v for i, v in enumerate(visits) if i not in indices]
    deliver(page, dict(kind="historyUpdated", history=remaining, historyRevision=27))
    expect(panel.locator("#rows")).to_have_text("No matches")
    expect(remove).to_have_count(0)
    expect(more).to_be_hidden()
    page.keyboard.press("Escape")
    expect(panel).to_be_hidden()
    assert not commands(page)

    # The most recent visit breaks a tie while history is at the 400-entry cap.
    # The expanded site's focused visit must follow it to the second position.
    visits = visits[1:] + [dict(title="Old", url="https://old.invalid/", time=today - 400)]
    library(visits, 28)
    deliver(page, dict(kind="action", cmd="history"))
    toggle.click()
    order.select_option("pages")
    search.fill("invalid")
    expect(summaries.first).to_have_attribute("data-history-host", apex)
    summaries.first.press("Enter")
    focused = detail(apex).locator("[data-go]").first
    focused.focus()
    url = focused.get_attribute("data-go")
    focused.evaluate("row => window.originalVisit = row")
    detail(www).evaluate("el => window.changedSite = el")
    detail("late.invalid").evaluate("el => window.closedSite = el")
    new = dict(title="Latest", url=f"https://{www}/new", time=today + 500)
    deliver(page, dict(kind="historyPush", visit=new, historyRevision=29))
    check_groups([new, *visits[:-1]], by_pages=True)
    expect(summaries.first).to_have_attribute("data-history-host", www)
    expect(focused).to_be_focused()
    expect(focused).to_have_attribute("data-go", url)
    assert focused.evaluate("row => row === window.originalVisit && !window.changedSite.isConnected")
    assert detail("late.invalid").evaluate("el => el === window.closedSite")
    # Both later expansion and the second page use the same visits after the indices move.
    detail(apex).locator(".moreHistorySite").press("Enter")
    links(detail(apex).locator("[data-go]"), groups(visits)[apex][:64])
    detail("late.invalid").locator("summary").press("Enter")
    links(detail("late.invalid").locator("[data-go]"), groups(visits)["late.invalid"])
    detail(www).locator("summary").press("Enter")
    links(detail(www).locator("[data-go]"), [new, *groups(visits)[www][:31]])
    search.fill("latest")
    check_groups([new], by_pages=True)
    page.keyboard.press("Escape")
    page.evaluate("() => { delete window.originalVisit; delete window.changedSite; delete window.closedSite; }")
    assert not commands(page)

    # One item past a full page exercises both terminal buttons and translated labels.
    tail = groups(visits)[www][:33]
    library(tail, 30)
    for code in ("es", "ru"):
        labels = json.loads((ROOT / f"locales/{code}.json").read_text(encoding="utf-8"))
        deliver(page, dict(kind="locale", locale=code, labels=labels), dict(kind="action", cmd="history"))
        expect(toggle).to_have_text(labels["Group by site"])
        if toggle.get_attribute("aria-pressed") == "true":
            toggle.click()
        expect(more).to_have_text(labels["Show more visits"])
        more.click()
        links(rows, tail)
        expect(more).to_be_hidden()
        toggle.click()
        expect(order).to_have_value("recent")
        expect(order).to_have_accessible_name(labels["Sort sites"])
        expect(order.locator("option")).to_have_text([labels["Newest first"], labels["Most pages"]])
        check_groups(tail)
        summaries.first.press("Enter")
        button = detail(www).locator(".moreHistorySite")
        expect(button).to_have_text(labels["Show more visits"])
        button.click()
        links(rows, tail)
        expect(button).to_be_hidden()
        expect(rows.last).to_be_focused()
        rows.last.press("Enter")
        expect(panel).to_be_hidden()
        assert commands(page) == [dict(cmd="go", url=tail[-1]["url"])]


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
                    print(engine.name, browser.version, host, "grouped history passed", flush=True)
            finally:
                browser.close()


if __name__ == "__main__":
    main()
