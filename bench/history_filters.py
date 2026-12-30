"""Offline visit updates and history filters. Run with Python 3.11+ and Playwright."""
from datetime import datetime

from playwright.sync_api import expect, sync_playwright

from bookmarks import shell
from downloads import commands, deliver
from history_delta import FIXTURE
from tabs import BRIDGE


def exercise(page, host):
    # Run just one synthetic visit and the navigation regression checks, with no timing report.
    page.evaluate(FIXTURE, dict(host=host, delta=True, visits=1, validate=True))
    deliver(page, dict(kind="action", cmd="hide"))
    commands(page)

    # New York changed from UTC-5 to UTC-4 on March 8. Both cutoffs cross that change.
    page.clock.set_fixed_time(datetime.fromisoformat("2026-03-09T13:00:00+00:00"))
    assert page.evaluate("new Date().getHours()") == 9

    def visit(hostname, timestamp, title="Target"):
        return dict(title=title, url=f"https://{hostname}/{timestamp}", time=timestamp)

    def epoch(date):
        return int(datetime.fromisoformat(date).timestamp())

    today = epoch("2026-03-09T04:00:00+00:00")
    week = epoch("2026-03-03T05:00:00+00:00")
    month = epoch("2026-02-08T05:00:00+00:00")
    apex, www, child = "alpha.invalid", "www.alpha.invalid", "news.alpha.invalid"
    future = visit(child, today + 86400)
    midnight = visit(apex, today)
    yesterday = visit(www, today - 1)
    first_week = visit("ALPHA.invalid:8443", week)
    before_week = visit(apex, week - 1)
    first_month = visit(child, month)
    old = visit(apex, month - 1)
    history = [future, midnight, yesterday, first_week, before_week, first_month, old]

    def snapshot():
        data = dict(stars=[], pins=[], history=history, engine="Google", theme="system")
        deliver(page, dict(kind="library", data=data))

    def rows(*expected):
        actual = page.locator("#rows [data-go]").evaluate_all("rs => rs.map(r => r.dataset.go)")
        assert actual == [item["url"] for item in expected], actual

    snapshot()
    deliver(page, dict(kind="action", cmd="history"))
    search = page.locator("#filter")
    site = page.get_by_role("combobox", name="Filter by site")
    dates = page.get_by_role("combobox", name="Filter by date")
    clear = page.locator("#panel [data-action=clear]")
    expect(clear).to_have_text("Clear history")
    assert site.evaluate("s => Array.from(s.options, o => o.value)") == ["", apex, child, www]
    rows(*history)
    dates.select_option("1")
    rows(midnight)
    expect(clear).to_have_text("Clear all history")
    dates.select_option("30")
    rows(midnight, yesterday, first_week, before_week, first_month)
    dates.select_option("7")
    rows(midnight, yesterday, first_week)
    site.select_option(apex)
    rows(midnight, first_week)
    search.fill("tArGeT")
    search.evaluate("s => s.setSelectionRange(1, 4, 'backward')")
    same = visit(apex, today + 60, "Other")
    new = visit("new.invalid", today + 120)
    history[:0] = [new, same]
    deliver(page, dict(kind="historyUpdated", history=history))
    rows(midnight, first_week)
    expect(site).to_have_value(apex)
    expect(dates).to_have_value("7")
    expect(search).to_be_focused()
    assert search.evaluate("s => [s.selectionStart, s.selectionEnd, s.selectionDirection]") == [1, 4, "backward"]
    assert site.evaluate("s => Array.from(s.options, o => o.value)") == ["", apex, "new.invalid", child, www]

    site.select_option(www)
    rows(yesterday)
    site.focus()
    history.insert(0, visit("another.invalid", today + 240))
    deliver(page, dict(kind="historyUpdated", history=history))
    expect(site).to_be_focused()
    rows(yesterday)
    page.locator("#rows [data-remove=forget]").click()
    assert commands(page) == [dict(cmd="forget", url=yesterday["url"], index=-1)]
    history.remove(yesterday)
    snapshot()
    expect(site).to_have_value(www)
    expect(dates).to_have_value("7")
    expect(search).to_have_value("tArGeT")
    rows()
    expect(page.locator("#rows")).to_have_text("No matches")
    site.select_option("")
    assert site.locator(f'option[value="{www}"]').count() == 0
    dates.select_option("")
    expect(clear).to_have_text("Clear all history")
    search.fill("")
    expect(clear).to_have_text("Clear history")
    rows(*history)
    site.select_option(apex)
    expect(clear).to_have_text("Clear all history")
    clear.click()
    expect(page.locator("#panel [data-action=clearHistory]")).to_be_visible()
    assert not commands(page), "History cleared before confirmation"
    page.locator("#panel [data-action=hide]").last.click()
    assert not commands(page), "Cancelling clear sent a command"

    # A confirmed deletion must refer only to the rows in the displayed snapshot.
    deliver(page, dict(kind="action", cmd="history"))
    deliver(page, dict(kind="historyUpdated", history=history, historyRevision=10))
    remove = page.locator("#deleteMatches")
    confirm = page.locator("#confirmMatches")
    cancel = page.locator("#keepMatches")
    expect(remove).to_have_count(0)
    search.fill(" ")
    rows(*history)
    expect(remove).to_have_count(0)
    expect(clear).to_have_text("Clear history")
    site.select_option(apex)
    dates.select_option("7")
    search.fill("  TaRgEt  ")
    rows(midnight, first_week)
    expect(remove).to_have_text("Delete matches (2)")
    remove.click()
    expect(cancel).to_be_focused()
    assert not commands(page)
    cancel.click()
    expect(remove).to_be_focused()
    assert not commands(page)
    remove.click()
    expect(confirm).to_be_visible()
    history.insert(0, visit(apex, today + 300))
    deliver(page, dict(kind="historyUpdated", history=history, historyRevision=11))
    expect(confirm).to_have_count(0)
    expect(remove).to_have_text("Delete matches (3)")
    expect(search).to_be_focused()
    assert not commands(page), "New visits must invalidate confirmation"
    remove.click()
    search.fill("no such title")
    expect(confirm).to_have_count(0)
    expect(remove).to_have_count(0)
    search.fill("target")
    rows(history[0], midnight, first_week)
    remove.click()
    confirm.click()
    indices = [0, history.index(midnight), history.index(first_week)]
    assert commands(page) == [dict(cmd="removeHistoryMatches", historyRevision=11, indices=indices)]
    expect(confirm).to_be_disabled()
    expect(cancel).to_be_disabled()
    # A click queued before the native reply cannot cancel a committed removal.
    cancel.dispatch_event("click")
    confirm.dispatch_event("click")
    expect(remove).to_have_count(0)
    assert not commands(page)
    history[:] = [row for i, row in enumerate(history) if i not in indices]
    deliver(page, dict(kind="historyUpdated", history=history, historyRevision=12))
    rows()
    expect(site).to_have_value(apex)
    expect(dates).to_have_value("7")
    expect(search).to_have_value("target")
    expect(remove).to_have_count(0)
    search.fill("")
    rows(same)
    assert not commands(page)


def main():
    source = shell(None).replace("<script>", "<script>" + BRIDGE, 1)
    with sync_playwright() as p:
        for engine, host in [(p.chromium, "windows"), (p.webkit, "linux"), (p.webkit, "macos")]:
            errors = []
            browser = engine.launch(headless=True)
            try:
                context = browser.new_context(offline=True, accept_downloads=False, service_workers="block",
                                              locale="en-US", timezone_id="America/New_York")
                context.route("**/*", lambda route: route.abort())
                page = context.new_page()
                page.set_default_timeout(5000)
                page.on("pageerror", lambda exc: errors.append(str(exc)))
                page.on("request", lambda _: errors.append("Unexpected network request"))
                page.evaluate("h => window.engine = h", host)
                page.set_content(source.replace('const platform = "windows";', f'const platform = "{host}";'))
                exercise(page, host)
                assert not errors, errors
                print(engine.name, browser.version, host, "PASS", flush=True)
            finally:
                browser.close()


if __name__ == "__main__":
    main()
