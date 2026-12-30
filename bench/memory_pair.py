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
    "The foreground verification response starts after all eight pages report layout and "
    "ends after the three process readings. Select each hidden tab in turn, returning to the last tab "
    "in between. Each page checks its 1,500 rows and layout on visibilitychange. The shell clock "
    "starts before sending select and stops when the selected page's updated title reaches the "
    "shell. This includes the bridge but excludes visible paint. All 14 changes must finish "
    "without navigation or unloading. The ordinary manual unload test runs afterwards."
)


def compare(exe, pairs, *, idle=False):
    alternate = "paused" if idle else "reduced"
    data = dict(sha256=hashlib.sha256(exe.read_bytes()).hexdigest(), pairs=pairs, warmup_pairs=1,
                offsets_ms=OFFSETS, rows_per_tab=1500, order=SWITCHES, method=METHOD,
                switch_method=SWITCH_METHOD, warmup=[], samples=[], summary={})
    metrics = (*METRICS, "return_ms")
    if idle:
        metrics += ("wake_ms",)
        data["switch_method"] += (
            " Both variants verify all eight pages before the checkpoint. The paused variant "
            "forces an immediate idle sweep instead of waiting five minutes and requires seven "
            "paused tabs and one awake. In both variants wake_ms is the median of the seven "
            "outward selections (even indices in switch_ms). return_ms covers all 14 selections."
        )
    for pair in range(pairs + 1):
        for enabled in ((False, True) if pair % 2 else (True, False)):
            variant = alternate if enabled else "normal"
            options = {"idle": enabled} if idle else {"reduce_background": enabled}
            sample = run("luma", exe, switch_test=True, **options)
            values = {metric: stage_medians(sample, metric)["eight"] for metric in METRICS}
            values["return_ms"] = median(sample["switch_ms"])
            if idle:
                values["wake_ms"] = median(sample["switch_ms"][::2])
            data["samples" if pair else "warmup"].append(
                dict(pair=pair, variant=variant, **values, **sample))
            print(pair or "warm-up", variant, values, flush=True)
    for variant in ("normal", alternate):
        data["summary"][variant] = {}
        for metric in metrics:
            rows = [s[metric] for s in data["samples"] if s["variant"] == variant]
            data["summary"][variant][metric] = dict(median=median(rows), min=min(rows), max=max(rows))
    return data


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--luma", type=Path, required=True)
    cli.add_argument("--pairs", type=int, default=6)
    cli.add_argument("--idle", action="store_true", help="Compare normal tabs with an immediate idle pause")
    cli.add_argument("--output", type=Path, required=True)
    args = cli.parse_args()
    if os.name != "nt" or args.pairs < 2 or args.pairs % 2 or not args.luma.is_file():
        cli.error("Use Windows, a Luma executable and an even number of measured pairs")
    report = compare(args.luma.resolve(), args.pairs, idle=args.idle)
    print(report["summary"])
    args.output.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
