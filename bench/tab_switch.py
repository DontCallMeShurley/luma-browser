"""Compare selection-only tab switches in the offline 0.10.0 shell and the workspace."""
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

BASELINE = "8c20699d5f53fd762acf1b36fa688d19837dfe85"
VIEWPORT = {"width": 1280, "height": 900}
# Zero-based positions. Mix adjacent switches with jumps across both scroll edges.
WORKLOAD = dict(tabs=64, pinned=2, muted_indices=[1, 31], initial_index=2,
                selection_indices=[3, 4, 63, 62, 31, 32, 1, 0, 45, 44, 5, 6,
                                   61, 60, 2, 3, 33, 34, 0, 1, 63, 31, 32, 2])

FIXTURE = """async ({work, host, candidate, warmup}) => {
  const check = (ok, why) => { if (!ok) throw Error(why); };
  const idle = () => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
  const tabs = Array.from({length: work.tabs}, (_, i) => ({
    id: 6000 - 7*i, title: 'Sample <' + i + '> & "title"', url: 'https://tab-' + i + '.invalid/',
    pinned: i < work.pinned, sleeping: false, busy: false, mute: work.muted_indices.includes(i), icon: ''
  }));
  const packet = i => JSON.stringify({kind: "state", tabs, active: tabs[i].id, home: false,
    back: true, forward: false, zoom: 100, reopen: false, recovery: 0, max: false});
  const initial = packet(work.initial_index), packets = work.selection_indices.map(packet);
  receive({kind: "library", data: {stars: [], pins: [], history: [], engine: "Google", theme: "system",
    show_bar: false, show_pins: true, startup: "new", locale: "en", site_zoom: {}}});
  receive(JSON.parse(initial));
  await document.fonts.ready;
  await idle();
  const strip = $("#tabs");
  check(!document.hidden && document.documentElement.dataset.platform === host && pop.hidden &&
        addr.offsetWidth && strip.scrollWidth > strip.clientWidth, "Unready or non-scrolling shell");

  // Snapshot values immediately so a later selection cannot mask a clipped or stale tab.
  function frame() {
    const selected = strip.querySelectorAll('[role="tab"][aria-selected="true"]');
    const tab = selected[0];
    return {count: selected.length, id: Number(tab?.dataset.tab), url: addr.value,
            box: tab?.getBoundingClientRect(), area: strip.getBoundingClientRect()};
  }
  function verify({count, id, url, box, area}, i) {
    check(count === 1 && id === tabs[i].id && url === tabs[i].url, "Wrong selection or address at " + i);
    check(box.width > 0 && box.height > 0 && box.left >= Math.max(0, area.left) - 0.6 &&
          box.right <= Math.min(innerWidth, area.right) + 0.6 && box.top >= Math.max(0, area.top) - 0.6 &&
          box.bottom <= Math.min(innerHeight, area.bottom) + 0.6, "Clipped tab at " + i);
  }
  verify(frame(), work.initial_index);
  const frames = new Array(packets.length);
  const start = performance.now();
  for (let j = 0; j < packets.length; j++) {
    receive(JSON.parse(packets[j]));
    frames[j] = frame();
  }
  const batch_ms = performance.now() - start;
  frames.forEach((f, j) => verify(f, work.selection_indices[j]));
  await idle();
  verify(frame(), work.selection_indices.at(-1));
  check(pop.hidden && Number.isFinite(batch_ms) && batch_ms >= 0, "Unexpected panel or timing");

  // A separate untimed pass checks repeated identical state as well as actual switches.
  // The shell can show more than one mute glyph when the favicon is also a fallback.
  if (warmup) {
    const nodes = [...strip.children];
    const mutePaths = node => [...node.querySelectorAll(":scope > svg path")]
        .filter(path => path.getAttribute("d") === ico.mute);
    const icons = nodes.map(mutePaths);
    function verifyStrip(stable) {
      check(strip.children.length === tabs.length, "Wrong tab count");
      tabs.forEach((tab, i) => {
        const node = strip.children[i], paths = mutePaths(node);
        check(Number(node.dataset.tab) === tab.id && node.title.includes(tab.title) &&
              node.classList.contains("pinned") === tab.pinned && (paths.length > 0) === tab.mute,
              "Changed tab order, title, pin or mute at " + i);
        if (candidate) check(node.tabIndex === (state.active === tab.id ? 0 : -1),
                             "Stale keyboard target at " + i);
        if (stable) check(node === nodes[i] && paths.length === icons[i].length &&
                          paths.every((path, j) => path === icons[i][j]), "Replaced tab or mute icon at " + i);
      });
    }
    receive(JSON.parse(packets.at(-1)));
    verify(frame(), work.selection_indices.at(-1));
    verifyStrip(true);
    for (let j = 0; j < packets.length; j++) {
      receive(JSON.parse(packets[j]));
      verify(frame(), work.selection_indices[j]);
      verifyStrip(candidate);
    }
  }
  const encoder = new TextEncoder();
  const bytes = packets.reduce((total, value) => total + encoder.encode(value).length, 0);
  return {batch_ms, bytes};
}"""


def sample(browser, html, host, candidate, warmup):
    errors = []
    context = browser.new_context(viewport=VIEWPORT, locale="en-US", device_scale_factor=1,
                                  service_workers="block", accept_downloads=False, offline=True)
    try:
        context.route("**/*", lambda route: route.abort())
        page = context.new_page()
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.on("request", lambda _: errors.append("Unexpected network request"))
        page.set_content(html, wait_until="load")
        result = page.evaluate(FIXTURE, dict(work=WORKLOAD, host=host, candidate=candidate, warmup=warmup))
        if errors:
            raise RuntimeError(errors)
        return result
    finally:
        context.close()


def compare(browser, pages, host, pairs):
    samples = []
    for pair in range(pairs + 1):
        for variant in (pages if pair % 2 else reversed(pages)):
            result = sample(browser, pages[variant], host, variant == "candidate", pair == 0)
            print(host, pair or "warm-up", variant, result, flush=True)
            if pair:
                samples.append(dict(pair=pair, variant=variant, **result))
    if len({row["bytes"] for row in samples}) != 1:
        raise RuntimeError("Unequal tab state payloads")
    summary = {}
    for variant in pages:
        values = [row["batch_ms"] for row in samples if row["variant"] == variant]
        summary[variant] = dict(median_ms=median(values), min_ms=min(values), max_ms=max(values))
    print(host, summary, flush=True)
    return dict(version=browser.version, host=host, samples=samples, summary=summary,
                html_sha256={k: hashlib.sha256(v.encode()).hexdigest() for k, v in pages.items()})


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--pairs", type=int, default=6)
    cli.add_argument("--output", type=Path)
    args = cli.parse_args()
    if args.pairs < 2 or args.pairs % 2:
        cli.error("Use an even number of measured pairs of at least 2")
    if os.name == "nt":
        psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    os.environ["GIT_NO_LAZY_FETCH"] = "1"
    source = {"baseline": shell(BASELINE), "candidate": shell(None)}
    report = dict(baseline=BASELINE, candidate="workspace", viewport=VIEWPORT, pairs=args.pairs,
                  playwright=importlib.metadata.version("playwright"), warmup_pairs=1, engines={},
                  metric="Per batch: JSON decode, shell dispatch, selection/address readback and forced layout",
                  excludes="Native serialization, IPC, page activation, persistence, network and paint",
                  switches_per_batch=len(WORKLOAD["selection_indices"]), **WORKLOAD)
    flags = ["--disable-background-networking", "--disable-component-update", "--disable-sync",
             "--no-proxy-server", "--host-resolver-rules=MAP * ~NOTFOUND"]
    with sync_playwright() as p:
        for engine, host in ((p.chromium, "windows"), (p.webkit, "linux")):
            pages = {k: v.replace('const platform = "windows";', f'const platform = "{host}";')
                     for k, v in source.items()}
            browser = engine.launch(headless=True, args=flags if engine == p.chromium else [])
            try:
                report["engines"][engine.name] = compare(browser, pages, host, args.pairs)
            finally:
                browser.close()
    if args.output:
        args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
