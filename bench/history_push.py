"""Compare Luma 0.22 history snapshots and workspace visit messages in offline shells."""
import argparse
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
from statistics import median
import subprocess

import psutil
from playwright.sync_api import sync_playwright

from bookmarks import ROOT, shell
from tabs import BRIDGE


BASELINE = "a3e34145015eaebf9a426f2825fe2be9e5eef80c"
VIEWPORT = {"width": 1280, "height": 900}
VISITS = 160
METHOD = (
    "One fresh offline page per batch. history_ms delivers only history messages. "
    "visit_ms also delivers the two-tab state at each completion, before history on "
    "Windows and after it on Linux. Both time JSON decoding, mocked bridge delivery "
    "and a synchronous shell layout read per visit in one task. Bytes are UTF-8 JSON "
    "batch totals. Every fourth visit repeats a URL from three steps earlier. "
    "A zero can reflect coarse page timers. All samples after pair zero count."
)
FIXTURE = """async ({host, candidate, combined, count, diagnostic}) => {
  const check = (ok, reason) => { if (!ok) throw Error(reason); };
  const commands = () => sent.splice(0).filter(m => m.cmd !== "panel");
  const idle = () => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
  const link = (id, serial = id) => ({title: "Visit " + serial + " — guide",
    url: "https://page-" + id % 20 + ".invalid/read/" + id, time: 1700000000 + serial});
  const stars = Array.from({length: 5000}, (_, i) => ({title: "Saved " + i,
    url: "https://saved.invalid/" + i, time: 1600000000 + i, folders: ["Folder " + i % 25]}));
  const recent = new Map(Array.from({length: 400}, (_, i) => [link(i).url, link(i)]));
  const snapshot = () => [...recent.values()].reverse();
  const initial = snapshot();
  const tab = (id, {title, url}) => ({id, title, url, busy:false, sleeping:false,
    pinned:false, mute:false, icon:""});
  const tabs = (revision, row, home = false) => ({kind:"state", revision,
    tabs:[tab(7, row), tab(9, {title:"New tab", url:""})], active:home ? 9 : 7,
    home, back:!home, forward:false, max:false, full:false, recovery:0, zoom:100, reopen:false});
  const push = (historyRevision, visit) => ({kind:"historyPush", historyRevision, visit});
  const full = (historyRevision, history) => ({kind:"historyUpdated", historyRevision, history});
  const sendPacket = m => deliver(JSON.parse(JSON.stringify(m)));
  check(JSON.stringify(commands()) === '[{"cmd":"ready"}]', "Missing ready handshake");
  sendPacket({kind:"locale", locale:"en", labels:{}});
  sendPacket({kind:"library", revision:1, historyRevision:1, data:{history:initial, stars,
    pins:[link(1)], theme:"system", engine:"Google", show_bar:true, show_pins:true,
    save_passwords:false, startup:"new", accent:"", languages:[], locale:"en", site_zoom:{}}});
  sendPacket(tabs(1, initial[0], true));
  sendPacket(tabs(2, initial[0]));

  // Use an independent insertion-ordered reference and prepare both formats before timing.
  const packets = [];
  for (let i = 0; i < count; i++) {
    const row = link(400 + i - (i % 4 === 3 ? 3 : 0), 400 + i);
    recent.delete(row.url);
    recent.set(row.url, row);
    if (recent.size > 400) recent.delete(recent.keys().next().value);
    const snapshotPacket = JSON.stringify(full(i + 2, snapshot()));
    const pushPacket = JSON.stringify(push(i + 2, row));
    const update = candidate ? pushPacket : snapshotPacket;
    const statePacket = JSON.stringify(tabs(i + 3, row));
    packets.push(!combined ? [update] : host === "windows" ? [statePacket, update] : [update, statePacket]);
  }
  const expected = snapshot(), rev = count + 1;
  await document.fonts.ready;
  await idle();
  const bar = $("#barlinks"), button = bar.querySelector("button"), pin = $("#pins .pin");
  check(!document.hidden && document.documentElement.dataset.platform === host && historyRevision === 1 &&
        !commands().length && button?.offsetWidth && pin && pop.hidden && addr.offsetWidth, "Unready shell");
  let width = 0;
  const start = performance.now();
  for (const step of packets) {
    for (const packet of step) deliver(JSON.parse(packet));
    width += addr.offsetWidth + bar.offsetWidth + tablist.offsetWidth;
  }
  const ms = performance.now() - start;
  const verify = (n, rows) => check(historyRevision === n &&
    JSON.stringify(db.history) === JSON.stringify(rows), "Wrong history or revision " + n);
  verify(rev, expected);
  const currentRow = combined ? expected[0] : initial[0];
  const selected = $("#tabs [aria-selected=true]");
  check(Number.isFinite(ms) && ms >= 0 && width > 0 && pop.hidden && !commands().length &&
        JSON.stringify(state) === JSON.stringify(tabs(combined ? count + 2 : 2, currentRow)) &&
        addr.value === currentRow.url && selected?.dataset.tab === "7" && selected.offsetWidth &&
        selected.title.includes(currentRow.title), "Wrong tab state or address");
  await idle();
  check(libraryRevision === 1 && button === bar.querySelector("button") &&
        pin === $("#pins .pin") && db.stars.length === stars.length, "Bookmarks changed");
  addr.focus();
  addr.value = "Visit";
  addr.dispatchEvent(new Event("input", {bubbles:true}));
  const suggestions = rows => check(!pop.hidden && document.activeElement === addr && addr.value === "Visit" &&
    JSON.stringify($$("#panel [data-go]").map(x => x.dataset.go)) ===
    JSON.stringify(["Visit", ...rows.slice(0, 6).map(r => r.url)]), "Stale history suggestions");
  suggestions(expected);

  if (candidate && diagnostic) {
    const missing = link(801), later = link(802);
    sendPacket(push(rev + 2, later));
    verify(rev, expected);
    suggestions(expected);
    check(JSON.stringify(commands()) === '[{"cmd":"syncHistory"}]', "Missed update did not request history");
    const recovered = [later, missing, ...expected.slice(0, 398)];
    sendPacket(full(rev + 2, recovered));
    verify(rev + 2, recovered);
    suggestions(recovered);
    for (const stale of [push(rev + 1, missing), push(rev + 2, later), full(rev, expected)]) {
      const before = db.history;
      sendPacket(stale);
      verify(rev + 2, recovered);
      check(db.history === before && !commands().length, "Reapplied a duplicate or stale update");
    }
    const repeat = link(801, 803);
    sendPacket(push(rev + 3, repeat));
    const resumed = [repeat, later, ...expected.slice(0, 398)];
    verify(rev + 3, resumed);
    suggestions(resumed);

    // Imported snapshots can contain the same URL more than once. Path case matters.
    const upper = {...missing, url:missing.url.replace("/read/", "/Read/")};
    const imported = [missing, upper, ...resumed.slice(0, 398)];
    sendPacket(full(rev + 4, imported));
    const newest = link(801, 804);
    sendPacket(push(rev + 5, newest));
    const unique = [newest, upper, ...resumed.slice(1, 398)];
    verify(rev + 5, unique);
    suggestions(unique);
    check(!commands().length, "Valid import requested a resync");
    let revision = rev + 5;
    for (const bad of [{title:0}, {url:[]}, {url:""}, {time:null}, {time:"1"}]) {
      sendPacket(push(revision + 1, {...later, ...bad}));
      verify(revision, unique);
      check(JSON.stringify(commands()) === '[{"cmd":"syncHistory"}]', "Accepted malformed visit");
      sendPacket(full(++revision, unique));
      verify(revision, unique);
    }
  }
  check(!commands().length, "Unexpected host command");
  const encoder = new TextEncoder();
  return {ms, bytes: packets.flat().reduce((n, p) => n + encoder.encode(p).length, 0)};
}"""


def sample(browser, html, host, candidate, combined, diagnostic):
    errors = []
    context = browser.new_context(viewport=VIEWPORT, locale="en-US", device_scale_factor=1,
                                  offline=True, service_workers="block", accept_downloads=False)
    try:
        context.route("**/*", lambda route: route.abort())
        page = context.new_page()
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        page.on("request", lambda _: errors.append("Unexpected network request"))
        page.set_content(html, wait_until="load")
        result = page.evaluate(FIXTURE, dict(host=host, candidate=candidate, combined=combined,
                                             count=VISITS, diagnostic=diagnostic))
        if errors:
            raise RuntimeError(errors)
        return result
    finally:
        context.close()


def compare(browser, host, pages, pairs):
    warmup, samples, sizes, summary = [], [], {}, {}
    for pair in range(pairs + 1):
        for variant in (pages if pair % 2 else reversed(pages)):
            row = dict(pair=pair, variant=variant)
            for name in ("history", "visit"):
                result = sample(browser, pages[variant], host, variant == "candidate", name == "visit", pair == 0)
                row[name + "_ms"] = result["ms"]
                size = sizes.setdefault(variant, {}).setdefault(name + "_bytes", result["bytes"])
                if size <= 0 or size != result["bytes"]:
                    raise ValueError("Inconsistent packet sizes")
            (samples if pair else warmup).append(row)
            if pairs:
                print(host, row, flush=True)
    state_bytes = {b["visit_bytes"] - b["history_bytes"] for b in sizes.values()}
    if len(state_bytes) != 1 or min(state_bytes) <= 0:
        raise ValueError("State packet sizes differ")
    if pairs:
        for variant in pages:
            summary[variant] = {}
            for metric in ("history_ms", "visit_ms"):
                values = [s[metric] for s in samples if s["variant"] == variant]
                summary[variant][metric] = dict(median=median(values), min=min(values), max=max(values))
        print(host, summary, flush=True)
    return dict(version=browser.version, host=host, warmup=warmup, samples=samples, summary=summary,
                bytes=sizes, html_sha256={k: hashlib.sha256(v.encode()).hexdigest() for k, v in pages.items()})


def main():
    cli = argparse.ArgumentParser(description=__doc__, epilog=METHOD)
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--pairs", type=int, default=6, help="Even number of measured pairs")
    mode.add_argument("--check", action="store_true", help="Only validate the excluded warm-up pair")
    cli.add_argument("--output", type=Path)
    args = cli.parse_args()
    if args.pairs < 2 or args.pairs % 2 or (args.check and args.output):
        cli.error("Use --check alone or an even --pairs count of at least 2")
    if os.name == "nt":
        psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    os.environ["GIT_NO_LAZY_FETCH"] = "1"
    source = {"baseline": shell(BASELINE), "candidate": shell(None)}
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True,
                                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).strip()
    report = dict(revision=revision, baseline=BASELINE, candidate="workspace", viewport=VIEWPORT, pairs=args.pairs,
                  playwright=importlib.metadata.version("playwright"), warmup_pairs=1, engines={},
                  metric=METHOD, excludes="Native serialization, IPC, persistence, page loads and paint",
                  visits_per_batch=VISITS, bookmarks=5000, history=400, show_bar=True,
                  fixture_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    flags = ["--disable-background-networking", "--disable-component-update", "--disable-sync",
             "--no-proxy-server", "--host-resolver-rules=MAP * ~NOTFOUND"]
    with sync_playwright() as p:
        for engine, host in ((p.chromium, "windows"), (p.webkit, "linux")):
            bridge = f'<script>window.engine = "{host}";' + BRIDGE + "</script><script>"
            pages = {k: v.replace('const platform = "windows";', f'const platform = "{host}";')
                     .replace("<script>", bridge, 1) for k, v in source.items()}
            browser = engine.launch(headless=True, args=flags if engine == p.chromium else [])
            try:
                report["engines"][engine.name] = compare(browser, host, pages, 0 if args.check else args.pairs)
                print(engine.name, host, "passed", flush=True)
            finally:
                browser.close()
    if args.output:
        args.output.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
