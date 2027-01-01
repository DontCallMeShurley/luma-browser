"""Compare first new-tab layout in Luma 0.13.0 and the workspace, offline."""
import argparse
import hashlib
import importlib.metadata
import json
import math
import os
import re
from pathlib import Path
from statistics import median

import psutil
from playwright.sync_api import sync_playwright

from bookmarks import ROOT, shell
from tabs import BRIDGE


BASELINE = "885aa195a2314290f5a9ea900e760bf09a67f49e"
VIEWPORT = {"width": 1280, "height": 900}
METRIC = (
    "Page clock from immediately before the original inline shell script through synchronous "
    "layout after the address action. Includes the ready handshake and decoding four prebuilt "
    "JSON messages in order. Message delivery is immediate in the same task."
)
EXCLUDES = (
    "Browser startup, earlier document setup, native profile loading and serialization, "
    "real IPC and scheduling, paint, Playwright round trips, interaction checks and call counts."
)


def workload(populated):
    # The built-in shortcuts and defaults mirror Library::default(). URLs are
    # inert button data. All interaction checks use the mocked native bridge.
    sites = [
        ("YouTube", "https://www.youtube.com/"), ("VK", "https://vk.com/"),
        ("GitHub", "https://github.com/"), ("Maps", "https://www.google.com/maps"),
        ("ChatGPT", "https://chatgpt.com/"), ("Wikipedia", "https://en.wikipedia.org/"),
    ]
    labels = {}
    if populated:
        sites += [('Study <one> & "notes"', "https://study.invalid/"), ("Maps", "https://atlas.invalid/")]
        labels = json.loads((ROOT / "locales/es.json").read_text(encoding="utf-8"))
    locale = "es" if populated else "en"
    pins = [dict(title=t, url=u, time=1700000000 + i) for i, (t, u) in enumerate(sites)]
    stars = [dict(title=f"Reading {i} & notes", url=f"https://saved-{i % 30}.invalid/page/{i}",
                  time=1700000000 - i) for i in range(5000 if populated else 0)]
    history = [dict(title=f"Visit {i}", url=f"https://visit-{i % 20}.invalid/{i}",
                    time=1700000000 - i) for i in range(400 if populated else 0)]
    library = dict(history=history, stars=stars, pins=pins, theme="dark" if populated else "system",
                   engine="Google", show_bar=populated, show_pins=True, save_passwords=False,
                   startup="new", accent="#506ead" if populated else "", languages=[], locale=locale, site_zoom={})
    tab = dict(id=1, title=labels.get("New tab", "New tab"), url="", busy=False, sleeping=False,
               pinned=False, mute=False, icon="")
    messages = [
        dict(kind="locale", locale=locale, labels=labels),
        dict(kind="library", revision=1, data=library),
        dict(kind="state", tabs=[tab], active=1, home=True, back=False, forward=False, max=False,
             full=False, recovery=0, zoom=100, reopen=False),
        dict(kind="action", cmd="address"),
    ]
    packets = [json.dumps(m, ensure_ascii=False, separators=(",", ":")) for m in messages]
    sizes = {m["kind"]: len(packet.encode()) for m, packet in zip(messages, packets, strict=True)}
    metadata = dict(bookmarks=len(stars), history=len(history), pins=len(pins), locale=locale,
                    theme=library["theme"], show_bar=populated, revision=1, packet_count=len(packets),
                    packet_bytes=sizes, total_bytes=sum(sizes.values()),
                    payload_sha256=hashlib.sha256("\n".join(packets).encode()).hexdigest())
    return packets, metadata


# The host, packet strings and validation helpers exist before the clock starts.
# A snapshot immediately after the end timestamp catches deferred work that
# would otherwise be hidden by page.set_content() waiting for load.
PREPARE = BRIDGE + """
window.layoutQA = {
  calls: {library: 0, refresh: 0},
  snapshot() {
    const get = id => document.getElementById(id);
    const tab = document.querySelector('#tabs [aria-selected="true"]');
    return {
      focus: document.activeElement.id, lang: document.documentElement.lang,
      theme: document.documentElement.dataset.theme, address: get('address').value,
      placeholder: get('address').placeholder, query: get('query').placeholder,
      selected: tab?.dataset.tab, title: tab?.title, label: tab?.getAttribute('aria-label'),
      text: tab?.querySelector('span')?.textContent, hidden: get('home').hidden,
      pins: [...document.querySelectorAll('#pins [data-go]')].map(el =>
        [el.dataset.go, el.lastElementChild.textContent]),
      bar: !get('bookmarkbar').hidden,
      visible: [...document.querySelectorAll('#barlinks button:not([hidden])')].map(el =>
        [el.dataset.go, el.title])
    };
  }
};
"""
DELIVER = """
if (window.sent.length !== 1 || window.sent[0].cmd !== "ready")
  throw Error("Expected one ready message before the host replies");
for (const packet of window.layoutPackets) window.deliver(JSON.parse(packet));
window.layoutQA.sizes = ["address", "tabs", "pins", "query", "bookmarkbar"].map(
  id => document.getElementById(id).offsetWidth);
"""
CAPTURE = """
window.layoutQA.first = window.layoutQA.snapshot();
window.layoutQA.firstCalls = {...window.layoutQA.calls};
"""


def instrument(html, diagnostic, *, check_initial=False):
    if html.count("<script>") != 1 or html.count("</script>") != 1:
        raise ValueError("Expected one inline shell script")
    before, _, rest = html.partition("<script>")
    script, _, after = rest.partition("</script>")
    start = "window.layoutQA.start = performance.now();"
    stop = "window.layoutQA.ms = performance.now() - window.layoutQA.start;"
    deliver = DELIVER
    if check_initial and diagnostic:
        # Inspect the candidate between host messages, outside the timed runs.
        deliver = DELIVER.replace("window.deliver(JSON.parse(packet));", """{
  const packetData = JSON.parse(packet);
  if (packetData.kind === "state") {
    for (const id of ["head", "home"]) {
      if (document.getElementById(id).getClientRects().length)
        throw Error("Placeholder UI appeared before the initial tab state");
    }
  }
  window.deliver(packetData);
}""")
    if diagnostic:
        # Never add counters to either timed variant.
        start = stop = ""
        for name in ("library", "refresh"):
            # Production refresh can take an optional selection flag.
            declaration = rf"^function {name}\([^()\n]*\) \{{"
            script, count = re.subn(declaration, rf"\g<0> window.layoutQA.calls.{name}++;",
                                    script, flags=re.MULTILINE)
            if count != 1:
                raise ValueError(f"Cannot count calls to {name}")
    return (before + "<script>" + PREPARE + start + "</script><script>" +
            script + "\n" + deliver + stop + CAPTURE + "</script>" + after)


VERIFY = """async host => {
  const check = (ok, reason) => { if (!ok) throw Error(reason); };
  const get = id => document.getElementById(id);
  const [language, libraryPacket, initial] = window.layoutPackets.map(s => JSON.parse(s));
  const data = libraryPacket.data, qa = window.layoutQA, first = qa.first;
  const translate = text => language.labels[text] ?? text;
  const placeholder = translate("Search {engine} or type a URL").replace("{engine}", data.engine);
  check(first && !document.hidden && document.documentElement.dataset.platform === host, "Missing startup");
  check(qa.sizes.slice(0, 4).every(n => n > 0) && !!qa.sizes[4] === data.show_bar, "Missing geometry");
  check(first.lang === language.locale && first.theme === (data.theme === "system" ? "light" : data.theme) &&
        first.focus === "address" && first.address === "" && first.placeholder === placeholder &&
        first.query === placeholder && !first.hidden, "Wrong theme, localization or address focus");
  const tab = initial.tabs[0];
  check(+first.selected === tab.id && first.title === tab.title && first.text === tab.title &&
        first.label === tab.title && get("tabs").querySelectorAll("[data-tab]").length === 1,
        "Missing new-tab title or selection");
  check(first.pins.length === data.pins.length && first.pins.every(([url, title], i) => {
    const p = data.pins[i];
    return url === p.url && title === (i < 6 ? translate(p.title) : p.title);
  }), "Incorrect shortcut order or titles");
  check(db.stars.length === data.stars.length && db.history.length === data.history.length &&
        libraryRevision === 1 && first.bar === data.show_bar, "Incomplete library");
  const n = first.visible.length;
  check(!!n === data.show_bar && first.visible.every(([url, title], i) =>
        data.stars[i].url === url && data.stars[i].title === title), "Wrong bookmark prefix");
  await document.fonts.ready;
  await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
  check(JSON.stringify(first) === JSON.stringify(qa.snapshot()), "Initial state changed after layout");
  check(get("panel").hidden && get("star").hidden && get("back").disabled && get("forward").disabled,
        "Wrong toolbar state");
  if (data.show_bar) {
    const area = get("barlinks").getBoundingClientRect();
    const buttons = [...get("barlinks").querySelectorAll("button:not([hidden])")];
    check(buttons.every(el => {
      const b = el.getBoundingClientRect();
      return b.width > 0 && b.height > 0 && b.left >= area.left - 0.6 && b.right <= area.right + 0.6;
    }), "Clipped bookmark");
    get("overflow").click();
    check(document.querySelector("#folderRows [data-go]")?.dataset.go === data.stars[n].url,
          "Wrong first overflow result");
  }
  get("tabmenu").click();
  check(document.activeElement === get("filter") &&
        document.querySelector("#rows [data-select]")?.textContent === tab.title, "Tab search unavailable");
  document.querySelector("#pins [data-go]").click();
  const commands = window.sent.filter(m => m.cmd !== "panel" && m.cmd !== "ready");
  check(commands.length === 1 && commands[0].cmd === "go" && commands[0].url === data.pins[0].url,
        "Wrong shortcut command");
  return {layout_ms: qa.ms, visible_bookmarks: n, calls: qa.firstCalls};
}"""


def sample(browser, host, html, packets, diagnostic=False, *, check_initial=False):
    errors = []
    context = browser.new_context(viewport=VIEWPORT, locale="en-US", color_scheme="light",
                                  device_scale_factor=1, offline=True, service_workers="block",
                                  accept_downloads=False)
    try:
        context.route("**/*", lambda route: route.abort())
        page = context.new_page()
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        page.on("request", lambda _: errors.append("Unexpected network request"))
        page.evaluate("p => { window.engine = p.host; window.layoutPackets = p.packets; }",
                      dict(host=host, packets=packets))
        page.set_content(instrument(html, diagnostic, check_initial=check_initial), wait_until="load")
        result = page.evaluate(VERIFY, host)
        if errors:
            raise RuntimeError(errors)
        calls = result.pop("calls")
        if diagnostic:
            if not all(n > 0 for n in calls.values()):
                raise RuntimeError("Missing startup calls")
            return calls
        if not math.isfinite(result["layout_ms"]) or result["layout_ms"] <= 0:
            raise RuntimeError("Invalid layout time")
        return result
    finally:
        context.close()


def compare(browser, host, pages, packets, pairs):
    warmup, samples = [], []
    for pair in range(pairs + 1):
        for variant in (pages if pair % 2 else reversed(pages)):
            values = sample(browser, host, pages[variant], packets)
            (samples if pair else warmup).append(dict(pair=pair, variant=variant, **values))
            if pairs:
                print(pair or "warm-up", variant, values, flush=True)
    if len({s["visible_bookmarks"] for s in warmup + samples}) != 1:
        raise RuntimeError("Inconsistent visible bookmark counts")
    calls = {k: sample(browser, host, html, packets, diagnostic=True, check_initial=k == "candidate")
             for k, html in pages.items()}
    print("Untimed startup calls", calls, flush=True)
    if calls != {"baseline": {"library": 3, "refresh": 4}, "candidate": {"library": 1, "refresh": 1}}:
        raise RuntimeError("Unexpected startup render counts")
    summary = {}
    if pairs:
        for variant in pages:
            times = [s["layout_ms"] for s in samples if s["variant"] == variant]
            summary[variant] = dict(layout_ms=dict(median=median(times), min=min(times), max=max(times)))
        print(summary, flush=True)
    return dict(warmup=warmup, samples=samples, calls=calls, summary=summary)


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
    cases = {name: workload(name == "populated") for name in ("default", "populated")}
    report = dict(baseline=BASELINE, candidate="workspace", viewport=VIEWPORT, pairs=args.pairs,
                  playwright=importlib.metadata.version("playwright"), warmup_pairs=1, engines={},
                  metric=METRIC, excludes=EXCLUDES, scenarios={k: meta for k, (_, meta) in cases.items()},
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
                for name, (packets, _) in cases.items():
                    print(engine.name, browser.version, host, name, flush=True)
                    scenarios[name] = compare(browser, host, pages, packets, 0 if args.check else args.pairs)
                report["engines"][engine.name] = dict(
                    version=browser.version, host=host, html_sha256=hashes, scenarios=scenarios)
            finally:
                browser.close()
    if args.output:
        args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
