"""Compare two Windows Luma builds in alternating pairs of hidden process launches."""
import argparse
from contextlib import ExitStack
import hashlib
import json
import math
import os
from pathlib import Path
from statistics import median

import compare


VARIANTS = ("baseline", "candidate")
PHASES = {key for track in compare.PHASE_TRACKS for key in track}
INTERVALS = {
    "shell_nav_to_ready_ms": ("shell_nav", "shell_ready"),
    "shell_nav_to_layout_ms": ("shell_nav", "shell_layout"),
    "shell_ready_to_layout_ms": ("shell_ready", "shell_layout"),
    "page_nav_to_complete_ms": ("page_nav", "page_complete"),
}
METRICS = ("startup_ms", "page_ms", "startup_minus_page_ms", *INTERVALS)
METHOD = (
    "The primary measure is startup_ms from process launch until both the loopback page "
    "and the local shell confirm layout. page_ms ends at the page report. Their difference "
    "includes marker detection. Internal phases start at Rust main and can overlap. "
    "Each build uses a separate temporary profile initialized by its warm-up unless fresh "
    "profiles are requested for every launch. Pair 0 is excluded. Wins list measured pair "
    "numbers by lower time with exact ties separate. Hidden launches do not measure paint."
)


def hashes(builds):
    result = {}
    for name in VARIANTS:
        with builds[name].open("rb") as stream:
            result[name] = hashlib.file_digest(stream, "sha256").hexdigest()
    return result


def sample(exe, profile):
    raw = compare.run("luma", exe, profile)
    # compare.read_phases validates the native clock tracks. Its fresh mode permits
    # older executables without phase markers, but a paired result requires both.
    phases = raw.get("phases_ms")
    if not isinstance(phases, dict) or phases.keys() != PHASES:
        raise ValueError("Both builds must report every launch phase")
    row = {key: raw[key] for key in compare.METRICS}
    if not all(type(v) in (float, int) and math.isfinite(v) and v > 0 for v in row.values()):
        raise ValueError("Invalid launch measurements")
    if row["startup_ms"] < row["page_ms"]:
        raise ValueError("Startup reported before page readiness")
    row["page_fcp_from_navigation_ms"] = raw.get("page_fcp_from_navigation_ms")
    row["phases_ms"] = phases
    row["startup_minus_page_ms"] = round(row["startup_ms"] - row["page_ms"], 1)
    for metric, (start, end) in INTERVALS.items():
        row[metric] = round(phases[end] - phases[start], 6)
    return row


def measure(builds, pairs, fresh=False):
    if pairs < 1:
        raise ValueError("Provide a positive number of measured pairs")
    digests = hashes(builds)
    warmup, samples = [], []
    wins = {metric: dict(baseline=[], candidate=[], tie=[]) for metric in METRICS}
    with ExitStack() as stack:
        profiles = {} if fresh else {v: compare.ReusedProfile("luma", stack) for v in VARIANTS}
        for pair in range(pairs + 1):
            rows = {}
            for name in (VARIANTS if pair % 2 else reversed(VARIANTS)):
                row = sample(builds[name], profiles.get(name))
                rows[name] = row
                (samples if pair else warmup).append(dict(pair=pair, variant=name, **row))
                print(pair or "warm-up", name, row["startup_ms"], "ms", flush=True)
            if pair:
                for metric in METRICS:
                    a, b = (rows[v][metric] for v in VARIANTS)
                    winner = "tie" if a == b else "baseline" if a < b else "candidate"
                    wins[metric][winner].append(pair)
    if hashes(builds) != digests:
        raise RuntimeError("A build changed during the comparison")

    summary = {v: {} for v in VARIANTS}
    for name in VARIANTS:
        for metric in METRICS:
            values = [s[metric] for s in samples if s["variant"] == name]
            summary[name][metric] = dict(median=median(values), min=min(values), max=max(values))
    return dict(method=METHOD, mode="fresh" if fresh else "relaunch", pairs=pairs, warmup_pairs=1,
                binary_sha256=digests, warmup=warmup, samples=samples, summary=summary, wins=wins)


def main():
    parser = argparse.ArgumentParser(description=__doc__, epilog=METHOD)
    for name in VARIANTS:
        parser.add_argument("--" + name, type=Path, required=True, help="Windows Luma executable")
    parser.add_argument("--pairs", type=int, default=6, help="Measured pairs after one warm-up pair")
    parser.add_argument("--fresh", action="store_true", help="Use a new temporary profile for every launch")
    parser.add_argument("--output", type=Path, required=True, help="Write all samples and summaries as JSON")
    args = parser.parse_args()
    if os.name != "nt":
        parser.error("Windows is required")
    builds = {v: getattr(args, v).resolve() for v in VARIANTS}
    if args.pairs < 1 or not all(path.is_file() for path in builds.values()):
        parser.error("Provide both executables and a positive number of measured pairs")
    if args.output.resolve() in builds.values():
        parser.error("The report must have its own output path")
    report = measure(builds, args.pairs, args.fresh)
    args.output.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    for name in VARIANTS:
        print(name, report["summary"][name])
    print("Startup wins", report["wins"]["startup_ms"])


if __name__ == "__main__":
    main()
