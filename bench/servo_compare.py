"""Fresh Windows profiles. Use the exact same local workload and validation in all three browsers."""
from argparse import ArgumentParser
from hashlib import sha256
from itertools import permutations
import json
import os
from pathlib import Path
from statistics import median

import compare
import windows_memory


def plan(rounds):
    if rounds < 6 or rounds % 6:
        raise ValueError("Use a multiple of six rounds to balance all orders")
    orders = list(permutations(("luma", "servo", "chrome")))
    return [orders[i % 6] for i in range(rounds)]


def summarize(samples, rounds):
    result = {}
    for i, order in enumerate(plan(rounds)):
        group = samples[i * 3:i * 3 + 3]
        if [(r["round"], r["browser"]) for r in group] != [(i + 1, key) for key in order]:
            raise ValueError("Incomplete or reordered measurements")
    if len(samples) != rounds * 3:
        raise ValueError("Unexpected sample count")
    for key in ("luma", "servo", "chrome"):
        rows = [r for r in samples if r["browser"] == key]
        result[key] = {metric: round(median(r[metric] for r in rows), 2)
                       for metric in (*compare.METRICS, "private_ram_mib")}
    return result


def main():
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--servo", type=Path, required=True)
    cli.add_argument("--luma", type=Path, required=True)
    chrome = Path(os.environ.get("ProgramFiles", "")) / "Google/Chrome/Application/chrome.exe"
    cli.add_argument("--chrome", type=Path, default=chrome)
    cli.add_argument("--output", type=Path, required=True)
    cli.add_argument("--rounds", type=int, default=6)
    args = cli.parse_args()
    paths = {key: getattr(args, key).resolve(strict=True) for key in ("luma", "servo", "chrome")}
    reader = windows_memory.reader()
    if not reader:
        cli.error("This comparison requires Windows with private working set counters")
    if args.output.exists():
        cli.error("Choose a new output file")
    plan(args.rounds)
    def digests():
        return {k: sha256(v.read_bytes()).hexdigest() for k, v in paths.items()}
    report = dict(workload_sha256=sha256(compare.PAGE).hexdigest(), binaries=digests(),
                  method="Fresh profiles, loopback, one warm-up per browser. Process start to verified page layout, "
                         "then a four-million-step integer loop and 1,500 rows. Private working set across the tree "
                         "0.5 seconds after layout work. No paint timing or startup window. The Servo port runs "
                         "in one process and has fewer browser features. Chrome is headless.",
                  warmup=[], samples=[])
    for number, order in enumerate([("luma", "servo", "chrome"), *plan(args.rounds)]):
        for browser in order:
            row = compare.run(browser, paths[browser], resident=reader)
            target = report["samples" if number else "warmup"]
            target.append(dict(browser=browser, round=number, **row))
            print(number or "warmup", browser, row["page_ms"], row["private_ram_mib"], flush=True)
    if report["binaries"] != digests():
        raise ValueError("A binary changed during measurement")
    report["medians"] = summarize(report["samples"], args.rounds)
    print(json.dumps(report["medians"], indent=2))
    args.output.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf8")


if __name__ == "__main__":
    main()
