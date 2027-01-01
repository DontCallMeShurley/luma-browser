"""Compare Chrome and both Windows Luma tab preparation settings in all six orders."""
from argparse import ArgumentParser
from contextlib import nullcontext
from hashlib import sha256
from itertools import permutations
import json
import os
from pathlib import Path
from statistics import median

import memory
import next_view

BROWSERS = ("default", "prepared", "chrome")
METRICS = ("one_to_eight_ms", "one_mib", "eight_mib")


def measure(name, exe, *, spare_renderer=False, desktop=None):
    prepared = name == "prepared"
    row = memory.run("chrome" if name == "chrome" else "luma", exe, prepared=prepared,
                     spare_renderer=prepared and spare_renderer, desktop=desktop)
    # The final checkpoint only proves the last tab was selected. Require
    # each intermediate page to be visible at layout in both browsers.
    if row["tab_trace"]["visibility"] != ["visible"] * 7:
        raise ValueError(f"{name} opened a background page during the foreground trial")
    ram = memory.stage_medians(row, "private_working_set_bytes")
    result = {stage + "_mib": round(ram[stage] / 2**20, 2) for stage in ("one", "eight")}
    result["one_to_eight_ms"] = row["one_to_eight_ms"]
    if name != "chrome":
        result["controller_ms"] = next_view.metrics(row, prepared, resident=True)["controller_ms"]
    return dict(browser=name, metrics=result, data=row)


def summarize(samples):
    if [(s["round"], s["browser"]) for s in samples] != [
            (i, b) for i, order in enumerate(permutations(BROWSERS), 1) for b in order]:
        raise ValueError("Incomplete or unbalanced browser order")
    return {b: {metric: round(median(s["metrics"][metric] for s in samples if s["browser"] == b), 2)
                for metric in METRICS} for b in BROWSERS}


def main():
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--luma", type=Path, required=True)
    chrome = Path(os.environ.get("ProgramFiles", "")) / "Google/Chrome/Application/chrome.exe"
    cli.add_argument("--chrome", type=Path, default=chrome)
    cli.add_argument("--output", type=Path, required=True)
    cli.add_argument("--spare-renderer", action="store_true",
                     help="Also request WebView2's experimental spare renderer in the prepared arm")
    cli.add_argument("--windowed", action="store_true", help="Verify both frames on a separate Windows desktop (pywin32)")
    args = cli.parse_args()
    if args.output.exists() or not memory.windows_memory.reader():
        cli.error("Choose a new file and enable Windows private working set counters")
    paths = {name: source.resolve(strict=True) for name, source in (("luma", args.luma), ("chrome", args.chrome))}

    def hashes():
        return {k: sha256(v.read_bytes()).hexdigest() for k, v in paths.items()}

    report = dict(method=memory.SAMPLING + memory.EX2 + memory.WORKLOAD + memory.PAGE_CLOCKS +
                  " One warm-up each, then all six orders. Both Luma runs use one executable. "
                  "Only prepared turns on Keep a new tab ready. Preparation can begin before timing." +
                  (" Prepared also requests a spare renderer at launch (experimental)." if args.spare_renderer else ""),
                  spare_renderer=args.spare_renderer,
                  sha256=hashes(), workload=sha256(memory.PAGE.encode()).hexdigest(), warmup=[], samples=[])
    desktop = nullcontext()
    if args.windowed:
        from windowed import Desktop
        desktop = Desktop()
        report["method"] += " Both window frames must be visible on an isolated Windows desktop at one and eight tabs. Both browsers get --disable-backgrounding-occluded-windows."
    with desktop as screen:
        for index, order in enumerate([BROWSERS, *permutations(BROWSERS)]):
            for name in order:
                row = measure(name, paths["chrome" if name == "chrome" else "luma"],
                              spare_renderer=args.spare_renderer, desktop=screen)
                report["samples" if index else "warmup"].append(dict(round=index, **row))
                print(index or "warmup", name, row["metrics"], flush=True)
    if hashes() != report["sha256"]:
        raise ValueError("Executable changed during the run")
    report["medians"] = summarize(report["samples"])
    print(report["medians"])
    args.output.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
