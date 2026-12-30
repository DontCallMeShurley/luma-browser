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


PASTE_METHOD = (
    "Seven synthetic address pastes followed immediately by Enter per hidden launch on a "
    "fresh profile. Same Windows EXE with preparation off (cold) and on (warm). Neither "
    "uses the clipboard. Time runs from Enter until the expected loopback title arrives "
    "and loading ends. This excludes the paste event, startup and paint. Prepared counts "
    "controllers ready at Enter. Pending counts requests reused while still being created. "
    "All seven attempts count. Alternate order and exclude warm-up pair zero."
)


HOME_PASTE_METHOD = (
    "Open a new tab as with Ctrl+T. Once Home is ready, wait a nominal 120 ms, then "
    "simulate an address paste and immediately press Enter. Cold disables preparation. "
    "Warm starts preparing one blank controller when Home opens. Navigation replenishes "
    "the spare normally. Both variants discard any spare before each timed new-tab command. "
    "Neither uses the system clipboard or page prefetching. lead_ms records the "
    "actual wait before paste. new_tab_to_ready_ms covers the new-tab command through "
    "the expected loopback title and end of loading, including that wait. enter_to_ready_ms "
    "starts at Enter. Both exclude visible paint. Each hidden Windows launch uses the "
    "same EXE and a fresh profile. Count all seven attempts, including pending controllers "
    "and misses. Alternate order and exclude warm-up pair zero."
)


def compare(exe, pairs, *, paste=False, home=False):
    if pairs < 2 or pairs % 2:
        raise ValueError("Use a positive even number of measured pairs")
    if home and not paste:
        raise ValueError("The Home lead requires paste mode")
    prefix = "paste-home-" if home else "paste-" if paste else ""
    digest = hashlib.sha256(exe.read_bytes()).hexdigest()
    warmup, samples = [], []
    for pair in range(pairs + 1):
        for variant in (VARIANTS if pair % 2 else reversed(VARIANTS)):
            row = run("luma", exe, typing=prefix + variant)
            medians = dict(enter_to_ready_ms=median(row["typing_ms"]), draft_ms=median(row["draft_ms"]))
            if home:
                medians.update(lead_ms=median(row["lead_ms"]), new_tab_to_ready_ms=median(row["opening_ms"]))
            medians.update({stage + "_private_bytes": value for stage, value in stage_medians(row).items()})
            if not paste:
                medians["draft_private_bytes"] = row["first_draft"]["private_bytes"]
                medians["draft_growth_bytes"] = medians["draft_private_bytes"] - medians["one_private_bytes"]
            prepared, pending = sum(row["prepared"]), sum(row["pending"])
            (samples if pair else warmup).append(
                dict(pair=pair, variant=variant, medians=medians, prepared_count=prepared, pending_count=pending, **row))
            print(pair or "warm-up", variant, medians, "prepared", prepared, "pending", pending, flush=True)
    if hashlib.sha256(exe.read_bytes()).hexdigest() != digest:
        raise RuntimeError("Luma changed during the comparison")

    summary = {}
    for variant in VARIANTS:
        runs = [row for row in samples if row["variant"] == variant]
        values = dict(prepared_count=sum(row["prepared_count"] for row in runs),
                      pending_count=sum(row["pending_count"] for row in runs), submissions=7 * pairs)
        for metric in runs[0]["medians"]:
            times = [row["medians"][metric] for row in runs]
            values[metric] = dict(median=median(times), min=min(times), max=max(times))
        summary[variant] = values
    report = dict(method=PASTE_METHOD if paste else METHOD, sha256=digest, pairs=pairs, warmup_pairs=1,
                  offsets_ms=OFFSETS, rows_per_tab=1500, draft_target_ms=0 if paste else 300,
                  warmup=warmup, samples=samples, summary=summary)
    if home:
        report.update(method=HOME_PASTE_METHOD, lead_target_ms=120)
    return report


def main():
    cli = argparse.ArgumentParser(description=__doc__, epilog=METHOD)
    cli.add_argument("--luma", type=Path, required=True)
    cli.add_argument("--pairs", type=int, default=6)
    cli.add_argument("--output", type=Path, required=True)
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--paste", action="store_true", help=PASTE_METHOD)
    mode.add_argument("--home-paste", action="store_true", help=HOME_PASTE_METHOD)
    args = cli.parse_args()
    if os.name != "nt" or not args.luma.is_file() or args.pairs < 2 or args.pairs % 2:
        cli.error("Use Windows, a Luma executable and an even number of measured pairs")
    if args.output.exists() and args.output.samefile(args.luma):
        cli.error("The report must have its own output path")
    report = compare(args.luma.resolve(), args.pairs, paste=args.paste or args.home_paste, home=args.home_paste)
    args.output.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(report["summary"])


if __name__ == "__main__":
    main()
