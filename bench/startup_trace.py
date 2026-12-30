"""Explore hidden Windows launches. Print aggregate timings only, in milliseconds.

Host time starts just before Popen. The first request is timestamped at GET dispatch
after parsing headers. Page ends at the layout report. Startup also gates Luma on
shell layout. Luma's internal timestamps start at Rust main and can overlap.
"""
import argparse
from contextlib import ExitStack
import json
import os
from pathlib import Path
from statistics import median

import compare


def sample(name, exe, profile):
    row = compare.run(name, exe, profile)
    first, tail = row["first_get_ms"], row["first_get_to_page_ms"]
    result = dict(host_since_launch_ms=dict(first_get=first, page_layout=first + tail, startup=row["startup_ms"]),
                  host_intervals_ms=dict(first_get_to_page=tail))
    if phases := row.get("phases_ms"):
        result["since_rust_main_ms"] = phases
        result["native_intervals_ms"] = {
            f"{a}_to_{b}": phases[b] - phases[a]
            for track in compare.PHASE_TRACKS for a, b in zip(track, track[1:])
        }
    return result


def summarize(rows):
    def stats(values):
        return dict(median=round(median(values), 3), min=round(min(values), 3), max=round(max(values), 3))

    return {group: {key: stats([row[group][key] for row in rows]) for key in fields}
            for group, fields in rows[0].items()}


def trace(browsers, pairs, reuse_profiles):
    samples = {name: [] for name in browsers}
    with ExitStack() as stack:
        profiles = {n: compare.ReusedProfile(n, stack) for n in browsers} if reuse_profiles else {}
        for pair in range(pairs + 1):
            for name in (browsers if pair % 2 else reversed(browsers)):
                row = sample(name, browsers[name], profiles.get(name))
                if name == "luma":
                    if not pair:
                        has_phases = "since_rust_main_ms" in row
                    elif ("since_rust_main_ms" in row) != has_phases:
                        raise ValueError("Inconsistent native phases")
                if pair:
                    samples[name].append(row)
    return dict(pairs=pairs, warmup_pairs=1, reuse_profiles=reuse_profiles,
                summary={name: summarize(rows) for name, rows in samples.items()})


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--luma", type=Path, required=True)
    cli.add_argument("--chrome", type=Path, default=Path(os.environ.get("ProgramFiles", "")) /
                     "Google/Chrome/Application/chrome.exe")
    cli.add_argument("--pairs", type=int, default=3, help="Measured pairs after one excluded warm-up pair")
    cli.add_argument("--reuse-profiles", action="store_true", help="Restart with initialized temporary profiles")
    args = cli.parse_args()
    browsers = {"luma": args.luma.resolve(), "chrome": args.chrome.resolve()}
    if os.name != "nt" or args.pairs < 1 or not all(path.is_file() for path in browsers.values()):
        cli.error("Provide both executables and a positive pair count on Windows")
    try:
        report = trace(browsers, args.pairs, args.reuse_profiles)
    except Exception as error:
        # Subprocess and filesystem errors can contain launch arguments or paths.
        raise SystemExit(f"Launch trace failed ({type(error).__name__})") from None
    print(json.dumps(report, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
