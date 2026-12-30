"""Compare 24 warm tab selections in the offline Luma 0.17.0 shell and the workspace."""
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
from tabs import BRIDGE


BASELINE = "5aa796200a90ebf41871daa25dbf220d797a3248"
VIEWPORT = {"width": 1280, "height": 900}
# Zero-based positions, using the same adjacent, pinned, middle and end switches.
POSITIONS = {
    64: [3, 4, 63, 62, 31, 32, 1, 0, 45, 44, 5, 6, 61, 60, 2, 3, 33, 34, 0, 1, 63, 31, 32, 2],
    5000: [3, 4, 4999, 4998, 2499, 2500, 1, 0, 3500, 3499, 5, 6,
           4997, 4996, 2, 3, 2501, 2502, 0, 1, 4999, 2499, 2500, 2],
}
SCENARIOS = {
    str(n): dict(tabs=n, pinned=2, sleeping=0, muted_indices=[1, n // 2 - 1],
                 initial_index=2, selection_indices=indices)
    for n, indices in POSITIONS.items()
}
METRIC = (
    "One batch of 24 synthetic switches after an initial full state. All tab records represent "
    "loaded pages. Each step includes JSON.parse, synchronous shell dispatch, selection and "
    "toolbar readback, and forced layout. Bytes are the UTF-8 sum of the 24 compact JSON "
    "messages. The baseline sends full states. The candidate sends revisioned selections."
)
EXCLUDES = (
    "Shell startup, initial full state, packet preparation, native serialization and IPC, "
    "browser page activation, network, persistence, asynchronous events, paint and validation."
)

FIXTURE = """async ({host, work, candidate, diagnostic}) => {
  const check = (ok, why) => { if (!ok) throw Error(why); };
  const idle = () => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
  const sendPacket = text => window.deliver(JSON.parse(text));
  const commands = () => window.sent.splice(0).filter(m => m.cmd !== "panel");
  const tabs = Array.from({length: work.tabs}, (_, i) => ({
    id: 61003 - 7 * i, title: 'Page <' + i + '> & "notes"', url: "https://tab.invalid/page/" + i,
    busy: false, sleeping: false, pinned: i < work.pinned, mute: work.muted_indices.includes(i), icon: ""
  }));
  const controls = i => ({active: tabs[i].id, home: false, back: i % 2 === 0, forward: i % 3 === 0,
    max: false, full: false, recovery: 0, zoom: [100, 125, 150][i % 3], reopen: false});
  const full = (i, revision) => ({kind: "state", revision, tabs, ...controls(i)});
  const selection = (i, revision) => ({kind: "selection", revision, ...controls(i)});
  // Undefined revision is omitted by JSON.stringify in the 0.17.0 packets.
  const initial = JSON.stringify(full(work.initial_index, candidate ? 1 : undefined));
  const packets = work.selection_indices.map(i => JSON.stringify(candidate ? selection(i, 1) : full(i)));
  const encoder = new TextEncoder();
  const bytes = packets.reduce((n, text) => n + encoder.encode(text).length, 0);

  check(commands().map(m => m.cmd).join() === "ready", "Expected one ready command");
  window.deliver({kind: "locale", locale: "en", labels: {}});
  window.deliver({kind: "library", revision: 1, data: {history: [], stars: [], pins: [],
    theme: "system", engine: "Google", show_bar: false, show_pins: true, startup: "new",
    save_passwords: false, accent: "", languages: [], locale: "en", site_zoom: {}}});
  sendPacket(initial);
  await document.fonts.ready;
  await idle();
  const strip = document.getElementById("tabs"), address = document.getElementById("address");
  const back = document.getElementById("back"), forward = document.getElementById("forward");
  const panel = document.getElementById("panel"), initialRows = state.tabs;
  check(!document.hidden && document.documentElement.dataset.platform === host && panel.hidden &&
        strip.scrollWidth > strip.clientWidth && strip.clientWidth && address.offsetWidth, "Unready shell");

  // Take the same small snapshot after each dispatch. Do not retain parsed full packets.
  function frame() {
    const selected = strip.querySelectorAll('[role="tab"][aria-selected="true"]'), el = selected[0];
    return {count: selected.length, id: +el?.dataset.tab, title: el?.title, url: address.value,
      active: state.active, zoom: state.zoom, back: !back.disabled, forward: !forward.disabled,
      rendered: strip.childElementCount, area: strip.getBoundingClientRect(), box: el?.getBoundingClientRect()};
  }
  function verify(f, i) {
    const t = tabs[i], expected = controls(i), box = f.box, area = f.area;
    check(f.count === 1 && f.id === t.id && f.active === t.id && f.url === t.url &&
          f.title.includes(t.title), "Wrong selection, title or address at " + i);
    check(f.zoom === expected.zoom && f.back === expected.back && f.forward === expected.forward,
          "Stale toolbar at " + i);
    check(work.tabs > 128 ? f.rendered <= 128 : f.rendered === work.tabs, "Invalid rendered count");
    check(box.width > 0 && box.height > 0 && box.left >= Math.max(0, area.left) - 0.6 &&
          box.right <= Math.min(innerWidth, area.right) + 0.6 && box.top >= Math.max(0, area.top) - 0.6 &&
          box.bottom <= Math.min(innerHeight, area.bottom) + 0.6, "Clipped selected tab at " + i);
  }
  function inspect(i) {
    const f = frame();
    verify(f, i);
    check(state.kind === "state" && state.tabs.length === tabs.length && panel.hidden &&
          Object.entries(controls(i)).every(([key, value]) => state[key] === value), "Wrong shell state");
    let previous = -1, lastVisible = -1, edge = f.area.left, visible = 0;
    for (const node of strip.querySelectorAll("[data-tab]")) {
      const pos = +node.getAttribute("aria-posinset") - 1, t = tabs[pos];
      check(t && pos > previous && +node.dataset.tab === t.id && node.title.includes(t.title) &&
            +node.getAttribute("aria-setsize") === tabs.length && node.tabIndex === (pos === i ? 0 : -1) &&
            node.getAttribute("aria-selected") === String(pos === i) &&
            node.classList.contains("pinned") === t.pinned && !node.classList.contains("sleeping") &&
            (t.pinned || node.querySelector("span")?.textContent === t.title), "Stale strip row " + pos);
      previous = pos;
      const r = node.getBoundingClientRect();
      if (r.right <= f.area.left + 1 || r.left >= f.area.right - 1) continue;
      check((visible ? pos === lastVisible + 1 && Math.abs(r.left - edge) <= 1 : r.left <= edge + 1) &&
            r.height > 0, "Strip gap");
      lastVisible = pos;
      const x = (Math.max(r.left, f.area.left) + Math.min(r.right, f.area.right)) / 2;
      if (pos === i) check(node.contains(document.elementFromPoint(x, r.top + r.height / 2)),
                           "Obstructed selection " + pos);
      edge = r.right;
      visible++;
    }
    check(visible > 1 && edge >= f.area.right - 12, "Missing visible tabs");
  }

  inspect(work.initial_index);
  const frames = new Array(packets.length);
  const start = performance.now();
  for (let j = 0; j < packets.length; j++) {
    sendPacket(packets[j]);
    frames[j] = frame();
  }
  const batch_ms = performance.now() - start;
  frames.forEach((f, j) => verify(f, work.selection_indices[j]));
  await idle();
  inspect(work.selection_indices.at(-1));
  check(Number.isFinite(batch_ms) && batch_ms > 0 && !commands().length, "Timing or dispatch error");
  check(JSON.stringify(state.tabs) === JSON.stringify(tabs) && (!candidate || state.tabs === initialRows),
        "Tab summaries changed on selection");

  // Replay after the excluded warm-up for full strip checks at every position.
  if (diagnostic) {
    for (let j = 0; j < packets.length; j++) {
      sendPacket(packets[j]);
      inspect(work.selection_indices[j]);
    }
    check(!commands().length, "Unexpected host commands during replay");
    if (candidate) {
      // Each resync returns an authoritative full state with a fresh revision.
      let revision = 1;
      function sync() {
        tabs[2].title = "Updated title " + ++revision;
        sendPacket(JSON.stringify(full(2, revision)));
        inspect(2);
        check(!commands().length, "Full state was rejected");
      }
      sync();
      for (const problem of ["stale", "unknown", "home"]) {
        const bad = selection(3, revision);
        if (problem === "stale") bad.revision--;
        if (problem === "unknown") bad.active = 90001;
        if (problem === "home") bad.home = true;
        const before = JSON.stringify(state);
        sendPacket(JSON.stringify(bad));
        const replies = commands();
        check(JSON.stringify(state) === before && replies.length === 1 &&
              JSON.stringify(replies[0]) === '{"cmd":"syncTabs"}', "Bad resync for " + problem);
        inspect(2);
        sync();
      }
      sendPacket(JSON.stringify(selection(3, revision)));
      inspect(3);
      check(!commands().length, "Valid selection failed after sync");
    }
  }
  return {batch_ms, bytes, initial_bytes: encoder.encode(initial).length,
          peak_rendered: Math.max(...frames.map(f => f.rendered))};
}"""



def sample(browser, host, html, work, candidate, diagnostic):
    errors = []
    context = browser.new_context(viewport=VIEWPORT, locale="en-US", color_scheme="light",
                                  device_scale_factor=1, offline=True, service_workers="block",
                                  accept_downloads=False)
    try:
        context.route("**/*", lambda route: route.abort())
        page = context.new_page()
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        page.on("request", lambda _: errors.append("Unexpected network request"))
        page.evaluate("host => window.engine = host", host)
        page.set_content(html.replace("<script>", "<script>" + BRIDGE, 1), wait_until="load")
        result = page.evaluate(FIXTURE, dict(host=host, work=work, candidate=candidate, diagnostic=diagnostic))
        if errors:
            raise RuntimeError(errors)
        return result
    finally:
        context.close()


def compare(browser, host, pages, work, pairs):
    warmup, samples = [], []
    for pair in range(pairs + 1):
        for variant in (pages if pair % 2 else reversed(pages)):
            values = sample(browser, host, pages[variant], work, variant == "candidate", pair == 0)
            (samples if pair else warmup).append(dict(pair=pair, variant=variant, **values))
            if pairs:
                print(pair or "warm-up", variant, values, flush=True)
    summary = {}
    for variant in pages:
        rows = [s for s in warmup + samples if s["variant"] == variant]
        for key in ("bytes", "initial_bytes"):
            if rows[0][key] <= 0 or len({s[key] for s in rows}) != 1:
                raise RuntimeError(f"Inconsistent {key} for {variant}")
        if pairs:
            summary[variant] = {}
            for metric in ("batch_ms", "bytes"):
                values = [s[metric] for s in rows if s["pair"]]
                summary[variant][metric] = dict(median=median(values), min=min(values), max=max(values))
    if pairs:
        print(summary, flush=True)
    return dict(warmup=warmup, samples=samples, summary=summary)


def main():
    cli = argparse.ArgumentParser(description=__doc__, epilog=METRIC)
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--pairs", type=int, default=6, help="Even number of measured pairs per scenario")
    mode.add_argument("--check", action="store_true", help="Check both versions without reporting timings")
    cli.add_argument("--output", type=Path, help="Write the method, payload sizes, samples and summaries")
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
                  metric=METRIC, excludes=EXCLUDES, scenarios=SCENARIOS, switches_per_batch=24,
                  fixture_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    flags = ["--disable-background-networking", "--disable-component-update", "--disable-sync",
             "--no-proxy-server", "--host-resolver-rules=MAP * ~NOTFOUND"]
    with sync_playwright() as p:
        for engine, host in ((p.chromium, "windows"), (p.webkit, "linux")):
            pages = {k: v.replace('const platform = "windows";', f'const platform = "{host}";')
                     for k, v in source.items()}
            hashes = {k: hashlib.sha256(v.encode()).hexdigest() for k, v in pages.items()}
            browser = engine.launch(headless=True, args=flags if engine == p.chromium else [])
            try:
                scenarios = {}
                for name, work in SCENARIOS.items():
                    print(engine.name, browser.version, host, name, flush=True)
                    scenarios[name] = compare(browser, host, pages, work, 0 if args.check else args.pairs)
                report["engines"][engine.name] = dict(
                    version=browser.version, host=host, html_sha256=hashes, scenarios=scenarios)
            finally:
                browser.close()
    if args.output:
        args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
