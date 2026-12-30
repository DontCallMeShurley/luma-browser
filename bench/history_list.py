"""Compare the offline History panel in Luma 0.20.0 and the workspace."""
import argparse
import hashlib
import importlib.metadata
import json
import math
import os
from pathlib import Path
from statistics import median
import subprocess

import psutil
from playwright.sync_api import sync_playwright

from bookmarks import ROOT, shell
from first_layout import VIEWPORT
from tabs import BRIDGE


BASELINE = "84a02aa1539e0e8bccd66992aa00d132a447517c"
VISITS, SITES, BATCH = 400, 20, 32
QUERY = "rEpOrT"
METRICS = ("open_ms", "full_ms", "search_ms", "search_full_ms")
METHOD = (
    "Open History in a fresh shell. The page clock covers the action through first forced "
    "layout and row-count readback. Full time starts at the same action and includes the immediate Show all "
    "click and forced layout. With all 400 visits displayed, time one search input the "
    "same way. The baseline shows all rows immediately. The candidate starts with 32. "
    "Search matches every third visit, including the first and last."
)
EXCLUDES = (
    "Shell startup, native IPC, storage, user scrolling and think time, asynchronous work, "
    "paint, Playwright round trips and post-layout checks. Timer resolution can yield zero."
)


def workload():
    history = [dict(title=("Report " if i % 3 == 0 else "") + f'Entry {i:03d} <notes> & "draft"',
                    url=f"https://site-{i % SITES:02d}.invalid/visit/{i}", time=1700000000 - i * 7200)
               for i in range(VISITS)]
    tab = dict(id=7, title=history[0]["title"], url=history[0]["url"], busy=False,
               sleeping=False, pinned=False, mute=False, icon="")
    data = dict(history=history, stars=[], pins=[], show_bar=False, show_pins=False,
                theme="system", engine="Google", startup="new", locale="en", site_zoom={})
    packets = [
        dict(kind="locale", locale="en", labels={}),
        dict(kind="library", revision=1, historyRevision=1, data=data),
        dict(kind="state", revision=1, tabs=[tab], active=7, home=False, back=True, forward=False,
             max=False, full=False, recovery=0, zoom=100, reopen=False),
    ]
    return [json.dumps(m, separators=(",", ":")) for m in packets]


MEASURE = """async ({host, candidate, packets, batch, query}) => {
  const check = (ok, why) => { if (!ok) throw Error(why); };
  const get = id => document.getElementById(id);
  const idle = () => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
  const visits = JSON.parse(packets[1]).data.history;
  const hits = visits.filter((_, i) => i % 3 === 0);
  const hostnames = visits.map(item => new URL(item.url).hostname);
  const sites = ["", ...new Set(hostnames)].sort();
  const action = cmd => window.deliver({kind:"action", cmd});
  const search = value => {
    const field = get("filter");
    field.value = value;
    field.dispatchEvent(new Event("input", {bubbles:true}));
  };
  const snapshot = () => {
    const rows = get("rows"), more = get("moreHistory");
    return {height:rows.offsetHeight, count:rows.childElementCount,
            more:!!(more && !more.disabled && more.offsetHeight),
            focused:document.activeElement === get("filter"),
            status:get("historyCount")?.textContent, matches:get("deleteMatches")?.textContent};
  };

  // The first and full clocks share one start. The baseline needs no reveal clicks.
  function timed(dispatch, total, filtered) {
    const clicks = candidate ? 1 : 0;
    const frames = new Array(clicks + 1);
    const start = performance.now();
    dispatch();
    frames[0] = snapshot();
    const initial = performance.now() - start;
    for (let i = 1; i <= clicks; i++) {
      const all = get("allHistory");
      check(all?.offsetHeight > 0 && !all.disabled, "Cannot reveal all visits");
      all.click();
      frames[i] = snapshot();
    }
    const full = clicks ? performance.now() - start : initial;
    check(frames[0].focused, "History search field lost focus");
    frames.forEach((frame, i) => {
      const count = candidate && i === 0 ? Math.min(batch, total) : total;
      check(frame.count === count && frame.height > 0 && frame.more === (count < total),
            "Incorrect History batch " + i);
      check(!candidate || frame.status === "Visits · " + count + " of " + total, "Wrong progress label");
      check(frame.matches === (filtered ? "Delete matches (" + total + ")" : undefined),
            "Match count did not include every result");
    });
    return {initial, full, clicks, count:frames[0].count};
  }

  function reach(row) {
    row.scrollIntoView({block:"center"});
    row.focus({preventScroll:true});
    const r = row.getBoundingClientRect();
    const hit = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
    check(document.activeElement === row && hit && row.contains(hit), "Unreachable History row");
  }
  async function verify(expected, value) {
    await idle();
    const panel = get("panel"), box = panel.getBoundingClientRect(), group = get("groupHistory");
    check(!panel.hidden && box.left >= 0 && box.top >= 0 && box.right <= innerWidth &&
          box.bottom <= innerHeight && get("filter").value === value, "Wrong panel or filter");
    check(!candidate || group?.getAttribute("aria-pressed") === "false", "History grouped by default");
    const site = get("historyHost"), range = get("historyRange");
    check(site.value === "" && range.value === "" &&
          JSON.stringify(Array.from(site.options, o => o.value)) === JSON.stringify(sites) &&
          Array.from(range.options, o => o.value).join() === ",1,7,30", "Incomplete History filters");
    const clear = panel.querySelector("[data-action=clear]");
    check(clear?.offsetHeight && clear.textContent.trim() === (value ? "Clear all history" : "Clear history"),
          "Missing clear action");
    const rows = Array.from(get("rows").querySelectorAll("[data-go]"));
    check(rows.length === expected.length && !snapshot().more, "Incomplete History list");
    for (let i = 0; i < rows.length; i++) {
      const row = rows[i], link = expected[i], small = row.querySelector("small");
      const remove = row.querySelector("[data-remove=forget]");
      const hostname = new URL(link.url).hostname;
      check(row.dataset.go === link.url && row.title === link.url && row.tabIndex === 0 &&
            row.getAttribute("role") === "button" && row.offsetHeight > 0 &&
            row.querySelector(".ellipsis")?.firstChild?.nodeValue === link.title &&
            small?.textContent.endsWith(hostname) && small.textContent.length > hostname.length &&
            remove?.dataset.target === link.url && !remove.disabled, "Wrong History row " + i);
    }
    reach(rows[0]);
    reach(rows.at(-1));
    return rows.length;
  }

  check(window.sent.filter(m => m.cmd === "ready").length === 1, "Missing ready handshake");
  for (const packet of packets) window.deliver(JSON.parse(packet));
  await document.fonts.ready;
  await idle();
  check(!document.hidden && document.documentElement.dataset.platform === host &&
        get("panel").hidden && !get("rows") && get("address").value === visits[0].url,
        "Unready History fixture");

  const opened = timed(() => action("history"), visits.length, false);
  const full_rows = await verify(visits, "");
  get("filter").focus();
  get("panel").scrollTop = 0;
  await idle();
  const searched = timed(() => search(query), hits.length, true);
  const search_full_rows = await verify(hits, query);

  // Search the oldest record directly from a newly opened, unexpanded panel.
  action("hide");
  check(get("panel").hidden && !get("rows"), "History did not close");
  action("history");
  check(snapshot().count === opened.count, "Wrong initial batch on reopen");
  const last = visits.at(-1), needle = "entry " + (visits.length - 1);
  search(needle);
  const last_found = await verify([last], needle) === 1;
  check(!window.sent.some(m => !["ready", "panel"].includes(m.cmd)), "Unexpected host command");
  return {open_ms:opened.initial, full_ms:opened.full, search_ms:searched.initial,
          search_full_ms:searched.full, open_rows:opened.count, full_rows, full_clicks:opened.clicks,
          search_rows:searched.count, search_full_rows, search_clicks:searched.clicks, last_found};
}"""



def sample(browser, host, html, candidate, packets):
    errors = []
    context = browser.new_context(viewport=VIEWPORT, locale="en-US", timezone_id="UTC",
                                  color_scheme="light", device_scale_factor=1, offline=True,
                                  service_workers="block", accept_downloads=False)
    try:
        context.route("**/*", lambda route: route.abort())
        page = context.new_page()
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        page.on("request", lambda _: errors.append("Unexpected network request"))
        page.evaluate("host => window.engine = host", host)
        page.set_content(html.replace("<script>", "<script>" + BRIDGE, 1), wait_until="load")
        result = page.evaluate(MEASURE, dict(host=host, candidate=candidate, packets=packets,
                                             batch=BATCH, query=QUERY))
        if errors or any(not math.isfinite(result[m]) or result[m] < 0 for m in METRICS):
            raise RuntimeError(errors or result)
        return result
    finally:
        context.close()


def compare(browser, host, pages, packets, pairs):
    warmup, samples, summary = [], [], {}
    for pair in range(pairs + 1):
        for variant in (pages if pair % 2 else reversed(pages)):
            values = sample(browser, host, pages[variant], variant == "candidate", packets)
            (samples if pair else warmup).append(dict(pair=pair, variant=variant, **values))
            if pairs:
                print(pair or "warm-up", variant, values, flush=True)
    if pairs:
        for variant in pages:
            summary[variant] = {}
            for metric in METRICS:
                values = [row[metric] for row in samples if row["variant"] == variant]
                summary[variant][metric] = dict(median=median(values), min=min(values), max=max(values))
        print(summary, flush=True)
    return dict(warmup=warmup, samples=samples, summary=summary)


def main():
    cli = argparse.ArgumentParser(description=__doc__, epilog=METHOD)
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--pairs", type=int, default=6, help="Even number of measured pairs per engine")
    mode.add_argument("--check", action="store_true", help="Check both shells without reporting timings")
    cli.add_argument("--output", type=Path, help="Write raw samples, method and summaries as JSON")
    args = cli.parse_args()
    if args.check and args.output:
        cli.error("--check does not write results")
    if args.pairs < 2 or args.pairs % 2:
        cli.error("Use an even number of measured pairs of at least 2")
    if os.name == "nt":
        psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    os.environ["GIT_NO_LAZY_FETCH"] = "1"
    packets = workload()
    source = {"baseline": shell(BASELINE), "candidate": shell(None)}
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True,
                                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).strip()
    report = dict(baseline=BASELINE, candidate="workspace", revision=revision,
                  visits=VISITS, sites=SITES, batch=BATCH, query=QUERY, search_hits=len(range(0, VISITS, 3)),
                  viewport=VIEWPORT, pairs=args.pairs, warmup_pairs=1, engines={},
                  playwright=importlib.metadata.version("playwright"), metric=METHOD, excludes=EXCLUDES,
                  payload_sha256=hashlib.sha256("\n".join(packets).encode()).hexdigest(),
                  fixture_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    flags = ["--disable-background-networking", "--disable-component-update", "--disable-sync",
             "--no-proxy-server", "--host-resolver-rules=MAP * ~NOTFOUND"]
    with sync_playwright() as p:
        for engine, host in ((p.chromium, "windows"), (p.webkit, "linux")):
            pages = {k: v.replace('const platform = "windows";', f'const platform = "{host}";')
                     for k, v in source.items()}
            browser = engine.launch(headless=True, args=flags if engine == p.chromium else [])
            try:
                print(engine.name, browser.version, host, flush=True)
                results = compare(browser, host, pages, packets, 0 if args.check else args.pairs)
                report["engines"][engine.name] = dict(
                    version=browser.version, host=host, **results,
                    html_sha256={k: hashlib.sha256(v.encode()).hexdigest() for k, v in pages.items()})
            finally:
                browser.close()
    if args.output:
        args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
