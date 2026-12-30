"""Diagnostic only. Compare the same Luma build with and without a development flag."""
import argparse
import hashlib
import json
import os
from pathlib import Path

import navigation
import traversal


def experiment(exe, pairs):
    report = dict(sha256=hashlib.sha256(exe.read_bytes()).hexdigest(), pairs=pairs,
                  pages=traversal.PAGES, development_flag="BackForwardCache",
                  settle_ms=navigation.SETTLE_MS, marker_grace_ms=navigation.GRACE_MS,
                  warmup=[], samples=[], failures=[], summary={})
    for pair in range(pairs + 1):
        for trial in ((False, True) if pair % 2 else (True, False)):
            label = "experimental" if trial else "default"
            row = dict(pair=pair, browser=label)
            traversal.run("luma", exe, row, cache_trial=trial)
            report["samples" if pair else "warmup"].append(row)
            print(pair or "warm-up", label, row["restores"], row["median_ms"], flush=True)
    for label in ("default", "experimental"):
        report["summary"][label] = traversal.summarize(report["samples"], label)
    return report


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--luma", type=Path, required=True)
    cli.add_argument("--pairs", type=int, default=6)
    cli.add_argument("--output", type=Path, required=True)
    args = cli.parse_args()
    if os.name != "nt" or not args.luma.is_file() or args.pairs < 2 or args.pairs % 2:
        cli.error("Provide a Windows Luma binary and an even number of measured pairs")
    data = experiment(args.luma.resolve(), args.pairs)
    args.output.write_text(json.dumps(data, indent=2, allow_nan=False) + "\n", encoding="utf-8")
