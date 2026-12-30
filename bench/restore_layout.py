"""Compare an offline restored page and the first subsequent Home layout in Luma."""
import argparse
import hashlib
import importlib.metadata
import json
import math
import os
from pathlib import Path
from statistics import median

import psutil
from playwright.sync_api import sync_playwright

from bookmarks import shell
from first_layout import VIEWPORT, instrument, workload

BASELINE = "ed701a9b024aa5c2d8b2ba4485499047bfa37037"
METRICS = ("restore_ms", "first_home_ms")
METHOD = (
    "Page clock from the start of the ordinary shell script through synchronous layout with "
    "a restored page. Separately, after load and idle, from delivery of the first new-tab "
    "messages through forced Home layout. Both include JSON decoding. Image counts are DOM nodes."
)
EXCLUDES = (
    "Engine and native startup, earlier HTML setup, real IPC, site loading, asynchronous image "
    "decoding, paint, Playwright round trips and correctness checks. Timer resolution can yield zero."
)


def packets():
    initial, _ = workload(False)
    language, library, state, address = map(json.loads, initial)
    library["data"]["startup"] = "continue"
    page = dict(state["tabs"][0], id=2, title="Restored page", url="https://restore.invalid/")
    restored = dict(state, revision=1, active=2, home=False, back=True, tabs=[page])
    home = dict(state, revision=2, active=3, tabs=[page, dict(state["tabs"][0], id=3)])

    def encode(*messages):
        return [json.dumps(m, ensure_ascii=False, separators=(",", ":")) for m in messages]

    return encode(language, library, restored), encode({"kind": "dismiss"}, home, address)


MEASURE = """async ({candidate, home, host}) => {
  const check = (ok, reason) => { if (!ok) throw Error(reason); };
  const qa = window.layoutQA, first = qa.first;
  const [, {data}, restored] = window.layoutPackets.map(s => JSON.parse(s));
  const images = () => document.querySelectorAll("#home img").length;
  await document.fonts.ready;
  await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
  const restore_images = images();
  check(!document.hidden && document.documentElement.dataset.platform === host &&
        first.hidden && first.selected === String(restored.active) &&
        first.address === restored.tabs[0].url && first.title === restored.tabs[0].title &&
        qa.sizes[0] && qa.sizes[1] && !qa.sizes[2] && !qa.sizes[3] && !$("#back").disabled,
        "Restored tab not ready");
  check(first.pins.length === (candidate ? 0 : data.pins.length) &&
        restore_images === (candidate ? 0 : data.pins.length + 1) &&
        (!candidate || (!$("#pins").firstChild && !$("#logo").firstChild)),
        "Unexpected hidden Home content");
  const start = performance.now();
  for (const packet of home) window.deliver(JSON.parse(packet));
  const sizes = ["#logo", "#pins", "#query", "#tabs", "#address"].map(s => $(s).offsetWidth);
  const first_home_ms = performance.now() - start;
  const visible = qa.snapshot(), home_images = images();
  check(sizes.every(Boolean) && !visible.hidden && visible.selected === "3" &&
        visible.focus === "address" && visible.address === "" && home_images === data.pins.length + 1 &&
        visible.pins.length === data.pins.length && visible.pins.every(([url, title], i) =>
           url === data.pins[i].url && title === data.pins[i].title), "First Home layout incomplete");
  await $("#logo img").decode();
  $("#pins [data-go]").click();
  const commands = window.sent.filter(m => !["ready", "panel"].includes(m.cmd));
  check(commands.length === 1 && commands[0].cmd === "go" && commands[0].url === data.pins[0].url,
        "Wrong shortcut action");
  return {restore_ms: qa.ms, first_home_ms, restore_images, home_images};
}"""

# A fresh document gets the Home tab before its library. Check delayed changes separately
# so no fixture setup, localization or shortcut toggling contributes to either timing.
CHECK_ORDER = """({initial, home}) => {
  const check = (ok, reason) => { if (!ok) throw Error(reason); };
  const [language, library, restored] = initial.map(s => JSON.parse(s));
  const [, visible] = home.map(s => JSON.parse(s));
  const publish = () => window.deliver(structuredClone(library));
  const empty = () => !$("#pins").firstChild;
  check(empty() && !$("#logo").firstChild, "Placeholder shortcuts before library");
  window.deliver(language);
  library.data.show_pins = false;
  publish();
  const logo = $("#logo img");
  check(logo && $("#pins").hidden && empty(), "Disabled shortcuts built");
  window.deliver(restored);
  library.data.engine = "DuckDuckGo";
  library.data.show_pins = true;
  library.data.pins = [library.data.pins[3], {title: "A < B", url: "https://pin.invalid/"}];
  publish();
  window.deliver({kind:"locale", locale:"es", labels:{Maps:"Mapas"}});
  check(empty() && $("#logo img") === logo, "Hidden Home was rebuilt");
  window.deliver(visible);
  const matches = () => $("#logo").textContent === "DuckDuckGo" && !$("#pins").hidden &&
    JSON.stringify(window.layoutQA.snapshot().pins) ===
    JSON.stringify([["https://www.google.com/maps", "Mapas"], ["https://pin.invalid/", "A < B"]]);
  check(matches(), "Changes while away were lost");
  window.deliver(restored);
  window.deliver(language);
  window.deliver(visible);
  check(window.layoutQA.snapshot().pins[0][1] === "Maps", "Stale language on return");
  library.data.show_pins = false;
  publish();
  check(empty() && $("#pins").hidden, "Disabling retained shortcuts");
  library.data.show_pins = true;
  publish();
  check(!$("#pins").hidden && $("#pins [data-go]")?.offsetWidth, "Re-enabling failed");
}"""


def sample(browser, host, html, candidate, initial, home, check_order):
    errors = []
    context = browser.new_context(viewport=VIEWPORT, locale="en-US", color_scheme="light", offline=True,
                                  device_scale_factor=1, service_workers="block", accept_downloads=False)
    try:
        context.route("**/*", lambda route: route.abort())

        def load(messages):
            page = context.new_page()
            page.on("pageerror", lambda exc: errors.append(str(exc)))
            page.on("request", lambda _: errors.append("Unexpected network request"))
            page.evaluate("p => { window.engine = p.host; window.layoutPackets = p.messages; }",
                          dict(host=host, messages=messages))
            page.set_content(instrument(html, False), wait_until="load")
            return page

        page = load(initial)
        result = page.evaluate(MEASURE, dict(host=host, candidate=candidate, home=home))
        if check_order:
            page.close()
            load([home[1]]).evaluate(CHECK_ORDER, dict(initial=initial, home=home))
        if errors or any(not math.isfinite(result[m]) or result[m] < 0 for m in METRICS):
            raise RuntimeError(errors or result)
        return result
    finally:
        context.close()


def compare(browser, host, pages, initial, home, pairs):
    warmup, samples, summary = [], [], {}
    for pair in range(pairs + 1):
        for variant in (pages if pair % 2 else reversed(pages)):
            candidate = variant == "candidate"
            values = sample(browser, host, pages[variant], candidate, initial, home, candidate and pair == 0)
            (samples if pair else warmup).append(dict(pair=pair, variant=variant, **values))
            if pairs:
                print(pair or "warm-up", variant, values, flush=True)
    if pairs:
        for variant in pages:
            summary[variant] = {}
            for metric in METRICS:
                times = [s[metric] for s in samples if s["variant"] == variant]
                summary[variant][metric] = dict(median=median(times), min=min(times), max=max(times))
        print(summary, flush=True)
    return dict(warmup=warmup, samples=samples, summary=summary)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--pairs", type=int, default=6)
    mode.add_argument("--check", action="store_true")
    cli.add_argument("--output", type=Path)
    args = cli.parse_args()
    if args.check and args.output:
        cli.error("--check does not write results")
    if args.pairs < 2 or args.pairs % 2:
        cli.error("Use an even number of measured pairs of at least 2")
    if os.name == "nt":
        psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    os.environ["GIT_NO_LAZY_FETCH"] = "1"
    initial, home = packets()
    source = {"baseline": shell(BASELINE), "candidate": shell(None)}
    report = dict(baseline=BASELINE, candidate="workspace", viewport=VIEWPORT, pairs=args.pairs,
                  playwright=importlib.metadata.version("playwright"), warmup_pairs=1, engines={},
                  metric=METHOD, excludes=EXCLUDES,
                  payload_sha256=hashlib.sha256("\n".join(initial + home).encode()).hexdigest(),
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
                results = compare(browser, host, pages, initial, home, 0 if args.check else args.pairs)
                report["engines"][engine.name] = dict(
                    version=browser.version, host=host, **results,
                    html_sha256={k: hashlib.sha256(v.encode()).hexdigest() for k, v in pages.items()})
            finally:
                browser.close()
    if args.output:
        args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
