"""Compare offline visit handling in 2d4dd23 and the working tree, with the bookmark bar enabled."""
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

BASELINE = "2d4dd23fd5bc0f919cbb4eccb7fb46000d48f7b2"
VIEWPORT = {"width": 1280, "height": 900}
VISITS = 16
FIXTURE = """async ({delta, visits, host, validate}) => {
  const check = (ok, reason) => { if (!ok) throw Error(reason); };
  const idle = () => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
  const visit = i => ({title: "Visit " + i, url: "https://visit.invalid/" + i, time: 1700000000 + i});
  const stars = Array.from({length: 5000}, (_, i) => ({
    title: "Saved " + i, url: "https://saved.invalid/" + i, time: 1600000000 + i,
    folders: ["Folder " + (i % 25)]
  }));
  const libraryData = history => ({stars, pins: [stars[0]], history, engine: "Google", theme: "system",
    show_bar: true, show_pins: true, startup: "new", locale: "en", site_zoom: {}});
  const full = history => ({kind: "library", data: libraryData(history)});
  const change = history => delta ? {kind: "historyUpdated", history} : full(history);
  const stateFor = link => ({kind: "state", active: 7, home: false, back: true, forward: false, zoom: 125,
    tabs: [{id: 7, title: link.title, url: link.url}, {id: 9, title: "Blank", url: ""}]});
  let recent = Array.from({length: 400}, (_, i) => visit(399 - i));
  receive(full(recent));
  // Visit Home once before measuring visits so the cached shortcuts are present in both versions.
  receive({...stateFor(recent[0]), active: 9, home: true, back: false});
  receive(stateFor(recent[0]));
  // Prepare the wire data before timing. Only decode, dispatch and forced layout are timed.
  const packets = Array.from({length: visits}, (_, i) => {
    recent = [visit(400 + i), ...recent.slice(0, 399)];
    return [JSON.stringify(change(recent)), JSON.stringify(stateFor(recent[0]))];
  });
  await document.fonts.ready;
  await idle();
  const button = $("#barlinks button"), pin = $("#pins .pin");
  check(!document.hidden && document.documentElement.dataset.platform === host &&
        pop.hidden && button?.offsetWidth && pin && addr.offsetWidth, "Unready shell");
  let width = 0;
  const start = performance.now();
  for (const [update, state] of packets) {
    receive(JSON.parse(update));
    receive(JSON.parse(state));
    width += addr.offsetWidth + $("#barlinks").offsetWidth;
  }
  const batch_ms = performance.now() - start;
  await idle();
  check(width > 0 && pop.hidden && button === $("#barlinks button") && pin === $("#pins .pin"),
        "Unstable shell or toolbar");
  check(JSON.stringify(db.history) === JSON.stringify(recent) && addr.value === recent[0].url &&
        state.zoom === 125 && $("#tabs [aria-selected=true]")?.dataset.tab === "7", "Wrong visit state");
  if (delta) check(db.stars === stars && db.pins[0] === stars[0], "Replaced bookmarks");
  const bytes = packets.flat().reduce((n, packet) => n + new TextEncoder().encode(packet).length, 0);
  if (validate && delta) {
    const type = (field, value) => {
      field.focus();
      field.value = value;
      field.dispatchEvent(new Event("input", {bubbles: true}));
      field.setSelectionRange(1, 3);
    };
    const selected = (field, value) => document.activeElement === field && field.value === value &&
      field.selectionStart === 1 && field.selectionEnd === 3;
    const apply = history => {
      const hooks = {library, renderBar, refresh};
      try {
        for (const name in hooks) window[name] = () => { throw Error("Unexpected " + name); };
        receive(change(history));
      } finally {
        Object.assign(window, hooks);
      }
      receive(stateFor(history[0]));
    };
    type(addr, "Visit");
    for (let i = 0; i < 2; i++) addr.dispatchEvent(new KeyboardEvent("keydown", {key: "ArrowDown"}));
    // A refreshed popup can reuse this button for a different destination.
    const choice = $("#panel .chosen")?.dataset.go;
    check(choice === recent[0].url, "Wrong initial history selection");
    apply([visit(500), ...recent.slice(0, 399)]);
    check(choice === $("#panel .chosen")?.dataset.go && selected(addr, "Visit"),
          "Edited address disturbed");
    check($$("#panel [data-go]")[1]?.dataset.go === visit(500).url, "Missing new history suggestion");
    type(addr, "Visit 500");
    check($$("#panel [data-go]")[1]?.dataset.go === visit(500).url, "Stale suggestions");
    hide();
    receive({...stateFor(visit(500)), active: 9, tabs: [{id: 7, ...visit(500)}, {id: 9, ...stars[0]}]});
    check(addr.value === stars[0].url && $("#star").classList.contains("saved"),
          "Changed active tab did not replace the address and bookmark state");

    action("stars");
    const filter = $("#filter");
    type(filter, "Saved");
    $("#moreBookmarks").click();
    filter.focus({preventScroll: true});
    filter.setSelectionRange(1, 3);
    const last = $("#rows").lastElementChild, scroll = pop.scrollTop;
    apply([visit(501), visit(500)]);
    check(selected(filter, "Saved") && $("#rows").childElementCount === 160 &&
          last === $("#rows").lastElementChild && pop.scrollTop === scroll, "Bookmarks reset");

    hide();
    receive(full([]));
    action("profile");
    apply([visit(502)]);
    check($("#panel [data-action=history] kbd").textContent === "1", "Stale profile count");
    hide();
    receive(full([]));
    action("history");
    const search = $("#filter");
    type(search, "Visit");
    check(!$("#panel [data-action=clear]")?.offsetHeight, "Empty history can be cleared");
    const history = Array.from({length: 30}, (_, i) => visit(600 - i));
    apply(history);
    check(selected(search, "Visit") && $("#rows").childElementCount === 30 &&
          $("#panel [data-action=clear]")?.offsetHeight, "First visits while history is open");
    const remove = $$("#rows [data-remove]")[8];
    pop.scrollTop = 120;
    remove.focus({preventScroll: true});
    const top = pop.scrollTop;
    apply([visit(601), ...history]);
    check(top > 0 && pop.scrollTop === top && document.activeElement.dataset.target === remove.dataset.target &&
          $("#rows [data-go]").dataset.go === visit(601).url, "History focus or ordering lost");
    type(search, "Visit 601");
    check($("#rows").childElementCount === 1 && $("#rows [data-go]")?.dataset.go === visit(601).url,
          "History search uses stale records");
    receive({kind: "library", data: {...libraryData([]), stars: [], pins: [], show_bar: false}});
    check(!$("#rows [data-go]") && $("#bookmarkbar").hidden && !db.stars.length &&
          !db.history.length && !db.pins.length, "Full library replacement failed");
  }
  return {batch_ms, bytes};
}"""


def sample(browser, html, host, delta, validate):
    errors = []
    context = browser.new_context(viewport=VIEWPORT, locale="en-US", device_scale_factor=1,
                                  service_workers="block", accept_downloads=False, offline=True)
    try:
        context.route("**/*", lambda route: route.abort())
        page = context.new_page()
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.on("request", lambda _: errors.append("Unexpected network request"))
        page.set_content(html, wait_until="load")
        result = page.evaluate(FIXTURE, dict(delta=delta, visits=VISITS, host=host, validate=validate))
        if errors:
            raise RuntimeError(errors)
        return result
    finally:
        context.close()


def compare(browser, pages, host, pairs):
    samples = []
    for pair in range(pairs + 1):
        for variant in (pages if pair % 2 else reversed(pages)):
            values = sample(browser, pages[variant], host, variant == "candidate", pair == 0)
            print(host, pair or "warm-up", variant, values, flush=True)
            if pair:
                samples.append(dict(pair=pair, variant=variant, **values))
    summary = {}
    for variant in pages:
        values = [r["batch_ms"] for r in samples if r["variant"] == variant]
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
    source = {"baseline": shell(BASELINE), "candidate": shell(None)}
    report = dict(baseline=BASELINE, candidate="workspace", viewport=VIEWPORT, pairs=args.pairs,
                  playwright=importlib.metadata.version("playwright"), warmup_pairs=1, engines={},
                  metric="Per batch: JSON decode, dispatch and forced layout of visit + state events",
                  excludes="Native serialization, IPC, persistence, network and paint",
                  visits_per_batch=VISITS, bookmarks=5000, history=400, show_bar=True)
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
