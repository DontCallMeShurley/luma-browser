"""Compare a 1,000-tab shell layout and six visible updates in Luma 0.12.0 and the workspace."""
import argparse
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
from statistics import median

import psutil
from playwright.sync_api import sync_playwright

from bookmarks import shell


BASELINE = "4859f3897ee813900d35bd0e40c5f6ee7603a60d"
VIEWPORT = {"width": 1280, "height": 900}
TABS = 1000
UPDATES = [
    dict(title='Chapter 1: "Reading" & notes'),
    dict(busy=False),
    dict(mute=True),
    dict(mute=False),
    dict(url="https://library.invalid/chapter/1?mode=print", busy=True),
    dict(title="Chapter 1 (print)", busy=False),
]
METRIC = (
    "Initial full state, then a separate batch of six full states changing the first tab. "
    "Times include JSON decode, synchronous shell dispatch, forced geometry and fixed-size "
    "readback after every message. All other tabs sleep. Visible counts include partial tabs."
)
EXCLUDES = (
    "Shell startup, packet preparation, native processing and IPC, page loading, network, "
    "paint, scrolling and whole-strip validation."
)

FIXTURE = """async ({host, count, updates, candidate}) => {
  const check = (ok, why) => { if (!ok) throw Error(why); };
  const idle = () => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
  // Match the native state and tab summaries in src/tab_state.rs. Every message
  // contains the full array, even when just the active tab changes.
  const tabs = Array.from({length: count}, (_, i) => ({
    id: 5001 + i, title: 'Chapter ' + (i + 1) + ' <notes> & "reading"',
    url: "https://library.invalid/chapter/" + (i + 1) + "?mode=read",
    busy: i === 0, sleeping: i !== 0, pinned: false, mute: false, icon: ""
  }));
  const packet = () => JSON.stringify({kind: "state", tabs, active: tabs[0].id, home: false,
    back: true, forward: false, max: false, full: false, recovery: 0, zoom: 100, reopen: false});
  const initial = packet(), expected = [tabs[0]];
  const packets = updates.map(change => {
    tabs[0] = {...tabs[0], ...change};
    expected.push(tabs[0]);
    return packet();
  });
  // Both shells start with the same complete native New Tab snapshot. The
  // current shell waits for the host instead of pre-rendering a placeholder.
  receive({kind: "locale", locale: "en", labels: {}});
  receive({kind: "library", revision: 1, data: {stars: [], pins: [], history: [], engine: "Google",
    theme: "system", show_bar: false, show_pins: true, startup: "new", locale: "en", site_zoom: {}}});
  receive({kind: "state", tabs: [{id: 1, title: "New tab", url: "", icon: "", pinned: false,
    mute: false, busy: false, sleeping: false}], active: 1, home: true, back: false, forward: false,
    max: false, full: false, recovery: 0, zoom: 100, reopen: false});
  await document.fonts.ready;
  await idle();
  const strip = document.querySelector("#tabs"), address = document.querySelector("#address");
  const reload = document.querySelector("#reload");
  check(!document.hidden && document.documentElement.dataset.platform === host &&
        document.querySelector("#panel").hidden && strip.clientWidth && address.offsetWidth,
        "Unready shell");

  // Read the same two in-view tabs in each version. Never walk the full list on the clock.
  function frame() {
    const tab = strip.querySelector("[data-tab]");
    const next = strip.querySelector('[data-tab="5002"]');
    return {
      id: +tab.dataset.tab, title: tab.querySelector("span").textContent,
      selected: tab.getAttribute("aria-selected"), url: address.value,
      reload: reload.dataset.action, busy: !!tab.querySelector(".spin"),
      mute: [...tab.querySelectorAll(":scope > svg path")].some(path => path.getAttribute("d") === ico.mute),
      box: tab.getBoundingClientRect(), area: strip.getBoundingClientRect(),
      neighbor: next.getBoundingClientRect(), secondTitle: next.querySelector("span").textContent,
      sleeping: next.classList.contains("sleeping")
    };
  }
  function verify(f, index) {
    const t = expected[index], a = f.area;
    check(f.id === t.id && f.selected === "true" && f.title === t.title && f.url === t.url &&
          f.reload === (t.busy ? "stop" : "reload") && f.busy === t.busy && f.mute === t.mute,
          "Stale active state at message " + index);
    check(f.sleeping && f.secondTitle === tabs[1].title && f.neighbor.left >= f.box.right - 0.6,
          "Wrong neighboring tab at message " + index);
    for (const r of [f.box, f.neighbor]) {
      check(r.width > 0 && r.height > 0 && r.left >= Math.max(0, a.left) - 0.6 &&
            r.right <= Math.min(innerWidth, a.right) + 0.6 && r.top >= Math.max(0, a.top) - 0.6 &&
            r.bottom <= Math.min(innerHeight, a.bottom) + 0.6, "Clipped tab at message " + index);
    }
  }
  function inspect(first) {
    const nodes = strip.querySelectorAll("[data-tab]"), area = strip.getBoundingClientRect();
    check(state.tabs.length === count && strip.scrollWidth > strip.clientWidth &&
          (candidate ? nodes.length < count : nodes.length === count), "Wrong strip size");
    check(strip.querySelectorAll('[role="tab"][aria-selected="true"]').length === 1,
          "Expected one selected tab");
    let visible = 0, right = area.left;
    for (const node of nodes) {
      const r = node.getBoundingClientRect();
      if (r.left >= area.right - 0.6) break;
      const t = visible === 0 ? first : tabs[visible];
      const label = node.querySelector("span");
      check(Math.abs(r.left - right) <= 1 && r.width > 0 && r.height > 0 &&
            +node.dataset.tab === t.id && node.title.includes(t.title) &&
            node.getAttribute("aria-label").includes(t.title) && label.textContent === t.title &&
            label.offsetWidth > 0 && node.classList.contains("sleeping") === t.sleeping &&
            node.tabIndex === (visible === 0 ? 0 : -1), "Incorrect visible tab " + visible);
      const x = (r.left + Math.min(r.right, area.right)) / 2;
      check(node.contains(document.elementFromPoint(x, r.top + r.height / 2)),
            "Obstructed visible tab " + visible);
      visible++;
      right = r.right;
    }
    check(visible >= 2 && right >= area.right - 1, "Gap in visible strip");
    return {rendered_tabs: nodes.length, visible_tabs: visible};
  }

  const start = performance.now();
  receive(JSON.parse(initial));
  const first = frame();
  const initial_ms = performance.now() - start;
  verify(first, 0);
  await idle();
  const counts = inspect(expected[0]);

  const frames = new Array(packets.length);
  const begin = performance.now();
  for (let i = 0; i < packets.length; i++) {
    receive(JSON.parse(packets[i]));
    frames[i] = frame();
  }
  const updates_ms = performance.now() - begin;
  frames.forEach((f, i) => verify(f, i + 1));
  await idle();
  verify(frame(), packets.length);
  const last = inspect(expected.at(-1));
  check(last.visible_tabs === counts.visible_tabs && document.querySelector("#panel").hidden,
        "Changed visible count or unexpected panel");
  check([initial_ms, updates_ms].every(x => Number.isFinite(x) && x > 0), "Invalid timing");
  const bytes = s => new TextEncoder().encode(s).length;
  return {initial_ms, updates_ms, initial_bytes: bytes(initial),
          updates_bytes: packets.reduce((n, s) => n + bytes(s), 0), ...counts};
}"""


def sample(browser, html, host, variant):
    errors = []
    context = browser.new_context(viewport=VIEWPORT, locale="en-US", device_scale_factor=1,
                                  service_workers="block", accept_downloads=False, offline=True)
    try:
        context.route("**/*", lambda route: route.abort())
        page = context.new_page()
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.on("request", lambda _: errors.append("Unexpected network request"))
        page.set_content(html, wait_until="load")
        result = page.evaluate(FIXTURE, dict(host=host, count=TABS, updates=UPDATES,
                                            candidate=variant == "candidate"))
        if errors:
            raise RuntimeError(errors)
        return result
    finally:
        context.close()


def compare(browser, pages, host, pairs):
    warmup, samples = [], []
    for pair in range(pairs + 1):
        for variant in (pages if pair % 2 else reversed(pages)):
            value = sample(browser, pages[variant], host, variant)
            (samples if pair else warmup).append(dict(pair=pair, variant=variant, **value))
            if pairs:
                print(host, pair or "warm-up", variant, value, flush=True)
            else:
                print(host, variant, "checked", value["visible_tabs"], "visible tabs", flush=True)
    for key in ("initial_bytes", "updates_bytes", "visible_tabs"):
        if len({s[key] for s in warmup + samples}) != 1:
            raise RuntimeError(f"Inconsistent {key} across versions or runs")
    if not pairs:
        return None
    summary = {}
    for variant in pages:
        summary[variant] = {}
        for metric in ("initial_ms", "updates_ms"):
            values = [s[metric] for s in samples if s["variant"] == variant]
            summary[variant][metric] = dict(median=median(values), min=min(values), max=max(values))
    print(host, summary, flush=True)
    hashes = {k: hashlib.sha256(v.encode()).hexdigest() for k, v in pages.items()}
    return dict(version=browser.version, host=host, html_sha256=hashes,
                warmup=warmup, samples=samples, summary=summary)


def main():
    cli = argparse.ArgumentParser(description=__doc__, epilog=METRIC)
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--pairs", type=int, default=6, help="Even number of measured pairs per engine")
    mode.add_argument("--check", action="store_true", help="Check each variant once without reporting timings")
    cli.add_argument("--output", type=Path, help="Save the method, samples and summaries as JSON")
    args = cli.parse_args()
    if args.check and args.output:
        cli.error("--check does not write results")
    if args.pairs < 2 or args.pairs % 2:
        cli.error("Use an even number of measured pairs of at least 2")
    if os.name == "nt":
        psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    os.environ["GIT_NO_LAZY_FETCH"] = "1"
    source = {"baseline": shell(BASELINE), "candidate": shell(None)}
    report = dict(baseline=BASELINE, candidate="workspace", viewport=VIEWPORT, pairs=args.pairs,
                  playwright=importlib.metadata.version("playwright"), warmup_pairs=1, engines={},
                  metric=METRIC, excludes=EXCLUDES, tabs=TABS, initial_active_index=0,
                  sleeping=TABS - 1, updates=UPDATES, updates_per_batch=len(UPDATES),
                  fixture_sha256=hashlib.sha256(FIXTURE.encode()).hexdigest())
    flags = ["--disable-background-networking", "--disable-component-update", "--disable-sync",
             "--no-proxy-server", "--host-resolver-rules=MAP * ~NOTFOUND"]
    with sync_playwright() as p:
        for engine, host in ((p.chromium, "windows"), (p.webkit, "linux")):
            pages = {k: v.replace('const platform = "windows";', f'const platform = "{host}";')
                     for k, v in source.items()}
            browser = engine.launch(headless=True, args=flags if engine == p.chromium else [])
            try:
                report["engines"][engine.name] = compare(browser, pages, host, 0 if args.check else args.pairs)
            finally:
                browser.close()
    if args.output:
        args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
