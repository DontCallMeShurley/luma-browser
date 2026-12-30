"""Compare both memory settings in one isolated Luma build on Windows."""
import argparse
import hashlib
import json
import os
from pathlib import Path
from statistics import median

from memory import METHOD, METRICS, OFFSETS, run, stage_medians

SWITCHES = [index for i in range(7) for index in (i, 7)]
SWITCH_METHOD = (
    "After the eight-tab readings, select each hidden tab in turn, returning to the last tab "
    "in between. Each page checks its 1,500 rows and layout on visibilitychange. The shell clock "
    "starts before sending select and stops when the selected page's updated title reaches the "
    "shell. This includes the bridge but excludes visible paint. All 14 changes must finish "
    "without navigation or unloading. The ordinary manual unload test runs afterwards."
)


def compare(exe, pairs):
    data = dict(sha256=hashlib.sha256(exe.read_bytes()).hexdigest(), pairs=pairs, warmup_pairs=1,
                offsets_ms=OFFSETS, rows_per_tab=1500, order=SWITCHES, method=METHOD,
                switch_method=SWITCH_METHOD, warmup=[], samples=[], summary={})
    for pair in range(pairs + 1):
        for low in ((False, True) if pair % 2 else (True, False)):
            variant = "reduced" if low else "normal"
            sample = run("luma", exe, reduce_background=low, switch_test=True)
            values = {metric: stage_medians(sample, metric)["eight"] for metric in METRICS}
            values["return_ms"] = median(sample["switch_ms"])
            data["samples" if pair else "warmup"].append(
                dict(pair=pair, variant=variant, **values, **sample))
            print(pair or "warm-up", variant, values, flush=True)
    for variant in ("normal", "reduced"):
        data["summary"][variant] = {}
        for metric in (*METRICS, "return_ms"):
            rows = [s[metric] for s in data["samples"] if s["variant"] == variant]
            data["summary"][variant][metric] = dict(median=median(rows), min=min(rows), max=max(rows))
    return data


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--luma", type=Path, required=True)
    cli.add_argument("--pairs", type=int, default=6)
    cli.add_argument("--output", type=Path, required=True)
    args = cli.parse_args()
    if os.name != "nt" or args.pairs < 2 or args.pairs % 2 or not args.luma.is_file():
        cli.error("Use Windows, a Luma executable and an even number of measured pairs")
    report = compare(args.luma.resolve(), args.pairs)
    print(report["summary"])
    args.output.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
