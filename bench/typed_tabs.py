"""Compare cold and prepared new-tab navigation in the same isolated Windows Luma build."""
import argparse
import hashlib
import json
import os
from pathlib import Path
from statistics import median

from memory import OFFSETS, run, stage_medians


VARIANTS = ("cold", "warm")
METHOD = (
    "Each hidden launch uses a fresh temporary profile and eight loopback pages. After the "
    "first page, the shell enters an address in each new tab with a nominal 300 ms draft. "
    "Cold disables controller preparation. Warm allows preparation during the draft. "
    "typing_ms runs from Enter to the expected page title and no busy state in the shell. "
    "It excludes the draft delay, startup and visible paint. All seven observations count, "
    "including warm attempts without a ready controller. Private bytes sum process-tree "
    "private commit at one tab, eight tabs, and after unloading seven background tabs. "
    "The runner samples private bytes about 140 ms after observing the first draft marker, "
    "before the server observes the next page request. Growth includes the blank tab and suggestions. "
    "Summaries exclude pair zero. They use one value per launch and count all prepared submissions."
)


def compare(exe, pairs):
    if pairs < 2 or pairs % 2:
        raise ValueError("Use a positive even number of measured pairs")
    digest = hashlib.sha256(exe.read_bytes()).hexdigest()
    warmup, samples = [], []
    for pair in range(pairs + 1):
        for variant in (VARIANTS if pair % 2 else reversed(VARIANTS)):
            row = run("luma", exe, typing=variant)
            medians = dict(enter_to_ready_ms=median(row["typing_ms"]), draft_ms=median(row["draft_ms"]))
            medians.update({stage + "_private_bytes": value for stage, value in stage_medians(row).items()})
            medians["draft_private_bytes"] = row["first_draft"]["private_bytes"]
            medians["draft_growth_bytes"] = medians["draft_private_bytes"] - medians["one_private_bytes"]
            prepared = sum(row["prepared"])
            (samples if pair else warmup).append(
                dict(pair=pair, variant=variant, medians=medians, prepared_count=prepared, **row))
            print(pair or "warm-up", variant, medians, "prepared", prepared, flush=True)
    if hashlib.sha256(exe.read_bytes()).hexdigest() != digest:
        raise RuntimeError("Luma changed during the comparison")

    summary = {}
    for variant in VARIANTS:
        runs = [row for row in samples if row["variant"] == variant]
        values = dict(prepared_count=sum(row["prepared_count"] for row in runs), submissions=7 * pairs)
        for metric in runs[0]["medians"]:
            times = [row["medians"][metric] for row in runs]
            values[metric] = dict(median=median(times), min=min(times), max=max(times))
        summary[variant] = values
    return dict(method=METHOD, sha256=digest, pairs=pairs, warmup_pairs=1, offsets_ms=OFFSETS,
                rows_per_tab=1500, draft_target_ms=300, warmup=warmup, samples=samples, summary=summary)


def main():
    cli = argparse.ArgumentParser(description=__doc__, epilog=METHOD)
    cli.add_argument("--luma", type=Path, required=True)
    cli.add_argument("--pairs", type=int, default=6)
    cli.add_argument("--output", type=Path, required=True)
    args = cli.parse_args()
    if os.name != "nt" or not args.luma.is_file() or args.pairs < 2 or args.pairs % 2:
        cli.error("Use Windows, a Luma executable and an even number of measured pairs")
    if args.output.exists() and args.output.samefile(args.luma):
        cli.error("The report must have its own output path")
    report = compare(args.luma.resolve(), args.pairs)
    args.output.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(report["summary"])


if __name__ == "__main__":
    main()
