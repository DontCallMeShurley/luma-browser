"""Compare warm tab switches in one offline Luma shell with nine groups expanded or collapsed."""
import argparse
import hashlib
from importlib.metadata import version
import json
import os
from pathlib import Path
from statistics import median
import subprocess

import psutil
from playwright.sync_api import sync_playwright

from bookmark_folder import VIEWPORT, document, offline
from bookmarks import ROOT, shell


GROUPS, GROUP_SIZE = 10, 100
SELECTIONS = [1, 2, 3, 4, 25, 26, 27, 50, 49, 48, 85, 86, 99, 98, 97, 74, 75, 54, 53, 52, 29, 13, 1, 0]
METHOD = (
    "One batch of 24 warm selections in the first group of 100 tabs. All 1,000 synthetic tabs "
    "remain loaded in both variants. The same shell starts with ten expanded groups or with "
    "the other nine collapsed to their first member. Each fresh context receives identical "
    "selection packets in one task. selection_ms includes JSON decoding, synchronous shell "
    "dispatch, tab and toolbar readback and forced layout after every switch."
)
EXCLUDES = (
    "Startup, grouping and collapse, initial layout, packet preparation, native work and IPC, "
    "web page activation, network, asynchronous events, paint and verification."
)

FIXTURE = """async ({groups, size, selections, collapsed, measure}) => {
  const check = (ok, reason) => { if (!ok) throw Error(reason); };
  const idle = () => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
  const tabs = Array.from({length: groups * size}, (_, i) => ({
    id:61003 - 7*i, title:'Notes <' + i + '> & references', url:"https://docs.invalid/articles/" + i,
    busy:false, pinned:false, sleeping:false, mute:false, icon:""
  }));
  const controls = i => ({revision:1, active:tabs[i].id, home:false, back:i % 2 === 0,
    forward:i % 3 === 0, zoom:[100,125,150][i % 3], max:false, full:false, recovery:0, reopen:false});
  const initial = JSON.stringify({kind:"state", tabs, ...controls(0)});
  const packets = selections.map(i => JSON.stringify({kind:"selection", ...controls(i)}));
  const sendPacket = text => deliver(JSON.parse(text));
  check(sent.filter(m => m.cmd !== "panel").map(m => m.cmd).join() === "ready", "Expected one ready");
  deliver({kind:"locale", locale:"en", labels:{}});
  deliver({kind:"library", revision:1, historyRevision:1, data:{stars:[], pins:[], history:[],
    theme:"system", engine:"Google", show_bar:false, show_pins:true, startup:"new",
    save_passwords:false, accent:"", languages:[], locale:"en", site_zoom:{}}});
  sendPacket(initial);
  const colors = ["blue", "teal", "amber", "rose", "purple"];
  for (let g = 0; g < groups; g++) {
    const group = {id:nextGroupId++, name:"Project " + (g+1), color:colors[g%colors.length], members:new Set()};
    tabGroups.set(group.id, group);
    for (let i = g*size; i < (g+1)*size; i++) assignTabGroup(tabs[i].id, group);
  }
  refresh();
  if (collapsed) for (let g = 1; g < groups; g++) toggleGroup(tabs[g*size].id);
  const visible = tabs.filter((_, i) => !collapsed || i < size || i % size === 0);
  const bar = document.getElementById("tabs"), address = document.getElementById("address");
  const back = document.getElementById("back"), forward = document.getElementById("forward");
  const activeGroup = groupedTabs.get(tabs[0].id);
  // Neither layout should start with focus or scrolling left over from group setup.
  document.activeElement?.blur();
  bar.scrollLeft = 0;
  function frame(prior) {
    const el = tabNodes.get(state.active);
    return {id:+el.dataset.tab, active:state.active, selected:el.getAttribute("aria-selected"),
      previousSelected:prior?.isConnected && prior.getAttribute("aria-selected") === "true",
      title:el.title, group:+el.dataset.group, count:strip.count, collapsed:collapsedGroups.size,
      url:address.value, zoom:state.zoom,
      back:!back.disabled, forward:!forward.disabled, box:el.getBoundingClientRect()};
  }
  function verify(f, i, area) {
    const t = tabs[i], expected = controls(i), r = f.box;
    check(i < size && f.id === t.id && f.active === t.id && f.selected === "true" &&
          f.title.includes(t.title) && f.group === activeGroup.id && f.url === t.url &&
          !f.previousSelected && f.collapsed === (collapsed ? groups-1 : 0) &&
          f.count === visible.length, "Wrong group or selected tab " + i);
    check(f.zoom === expected.zoom && f.back === expected.back && f.forward === expected.forward,
          "Stale toolbar at " + i);
    check(r.width > 0 && r.height > 0 && r.left >= area.left - 0.6 && r.right <= area.right + 0.6 &&
          r.top >= area.top - 0.6 && r.bottom <= area.bottom + 0.6, "Clipped tab " + i);
  }
  function inspect(i) {
    const area = bar.getBoundingClientRect(), f = frame();
    check(!document.hidden && document.getElementById("panel").hidden && area.left >= 0 &&
          area.right <= innerWidth && area.top >= 0 && area.bottom <= innerHeight &&
          bar.scrollWidth > bar.clientWidth, "Inactive or clipped shell");
    verify(f, i, area);
    const selected = bar.querySelectorAll('[role="tab"][aria-selected="true"]');
    check(selected.length === 1 && selected[0].contains(document.elementFromPoint(
          f.box.left + f.box.width/2, f.box.top + f.box.height/2)), "Selection is obscured");
    check(tabGroups.size === groups && groupedTabs.size === tabs.length &&
          collapsedGroups.size === (collapsed ? groups-1 : 0) &&
          JSON.stringify(state.tabs) === JSON.stringify(tabs) &&
          visible.every((t, j) => strip.tabs[j]?.id === t.id), "Changed tabs or projection");
    for (const node of bar.querySelectorAll('[role="tab"]')) {
      const id = +node.dataset.tab, group = groupedTabs.get(id);
      const toggle = node.querySelector("[data-group-toggle]");
      check(visible[+node.getAttribute("aria-posinset") - 1]?.id === id &&
            +node.getAttribute("aria-setsize") === visible.length &&
            +toggle?.dataset.groupToggle === group.id && +toggle.textContent === size &&
            toggle.getAttribute("aria-expanded") === String(!collapsedGroups.has(group.id)),
            "Stale group button or position at " + id);
    }
    for (let g = 0; g < groups; g++) {
      const members = tabs.slice(g*size, (g+1)*size), group = groupedTabs.get(members[0].id);
      check(group.members.size === size && members.every(t => group.members.has(t.id)) &&
            collapsedGroups.get(group.id) === (collapsed && g > 0 ? members[0].id : undefined),
            "Changed group " + g);
    }
    return area;
  }
  await document.fonts.ready;
  await idle();
  const area = inspect(0);
  check(!bar.contains(document.activeElement) && bar.scrollLeft === 0, "Different starting viewport");
  const frames = new Array(packets.length);
  const start = measure ? performance.now() : 0;
  for (let j = 0; j < packets.length; j++) {
    const prior = tabNodes.get(state.active);
    sendPacket(packets[j]);
    frames[j] = frame(prior);
  }
  const elapsed = measure ? performance.now() - start : 0;
  frames.forEach((f, j) => verify(f, selections[j], area));
  await idle();
  inspect(selections.at(-1));
  return {selection_ms:elapsed, projected_tabs:visible.length, strip_width_px:bar.scrollWidth,
          packet_bytes:new TextEncoder().encode(packets.join("")).length};
}"""


def compare(browser, html, host, pairs):
    warmup, samples, summary = [], [], {}
    variants = ("expanded", "collapsed")
    for pair in range(pairs + 1):
        for variant in (variants if pair % 2 else reversed(variants)):
            with offline(browser, html, host) as page:
                row = page.evaluate(FIXTURE, dict(groups=GROUPS, size=GROUP_SIZE, selections=SELECTIONS,
                                                  collapsed=variant == "collapsed", measure=bool(pairs)))
            if pairs and row["selection_ms"] <= 0:
                raise RuntimeError(f"Invalid timing {row}")
            (samples if pair else warmup).append(dict(pair=pair, variant=variant, **row))
    if len({r["packet_bytes"] for r in warmup + samples}) != 1:
        raise RuntimeError("Unequal selection packets")
    if pairs:
        for variant in variants:
            values = [r["selection_ms"] for r in samples if r["variant"] == variant]
            summary[variant] = dict(selection_ms=dict(median=median(values), min=min(values), max=max(values)))
        print(host, summary, flush=True)
    return dict(warmup=warmup, samples=samples, summary=summary)


def main():
    cli = argparse.ArgumentParser(description=__doc__, epilog=METHOD)
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--pairs", type=int, default=6)
    mode.add_argument("--check", action="store_true", help="Check both layouts without timing")
    cli.add_argument("--output", type=Path)
    args = cli.parse_args()
    if args.pairs < 2 or args.pairs % 2 or (args.check and args.output):
        cli.error("Use --check alone or an even --pairs count of at least 2")
    if os.name == "nt":
        psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True,
                                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).strip()
    source = shell(None)
    report = dict(revision=revision, viewport=VIEWPORT, pairs=args.pairs, warmup_pairs=1,
                  tabs=GROUPS * GROUP_SIZE, groups=GROUPS, group_size=GROUP_SIZE, initial_index=0,
                  selection_indices=SELECTIONS, switches_per_batch=len(SELECTIONS), metric=METHOD,
                  excludes=EXCLUDES, playwright=version("playwright"), engines={},
                  fixture_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    flags = ["--disable-background-networking", "--disable-component-update", "--disable-sync",
             "--no-proxy-server", "--host-resolver-rules=MAP * ~NOTFOUND"]
    with sync_playwright() as p:
        for engine, host in ((p.chromium, "windows"), (p.webkit, "linux")):
            html = document(source, host)
            browser = engine.launch(headless=True, args=flags if engine == p.chromium else [])
            try:
                result = compare(browser, html, host, 0 if args.check else args.pairs)
                report["engines"][engine.name] = dict(host=host, version=browser.version, **result,
                    html_sha256=hashlib.sha256(html.encode()).hexdigest())
                print(engine.name, browser.version, host, "passed", flush=True)
            finally:
                browser.close()
    if args.output:
        args.output.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
