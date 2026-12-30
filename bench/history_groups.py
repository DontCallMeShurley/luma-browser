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

    def check_groups(matches, limit=32):
        expected = groups(matches)
        expect(summaries).to_have_count(min(len(expected), limit))
        actual = summaries.evaluate_all("rs => rs.map(r => [r.dataset.historyHost, r.textContent])")
        assert [host for host, _ in actual] == list(expected)[:limit], actual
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
    expect(more).to_have_text("Show more visits")
    links(rows, visits[:32])
    expect(rows.nth(1)).to_contain_text(hostile)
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
    toggle.click()
    toggle.click()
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

    # One item past a full page exercises both terminal buttons and translated labels.
    tail = groups(visits)[www][:33]
    library(tail, 28)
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
