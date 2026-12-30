"""Compare two Windows Luma builds over eight same-tab loopback navigations."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import math
import os
from pathlib import Path
from statistics import median
import time

import navigation
from launch_pair import VARIANTS, hashes


POLL_MS = 1
TIMEOUT_MS = 5000
METRICS = ("both_ms", "layout_ms", "visit_ms", "navigation_ms")
LOWER = {"visit_ms": "visit_lower_ms", "both_ms": "both_lower_ms"}
METHOD = (
    "Each hidden process uses a fresh profile. The initial page is untimed. Python measures "
    "from just before releasing the preceding layout response until receipt of the next "
    "layout report and independently until observation of the new native visit marker. "
    "visit_lower_ms starts at zero and advances to the start of the last negative file check. "
    "visit_ms ends at the first positive check's completion. poll_ms is a requested wait "
    "and scheduling can widen this interval. both_lower_ms and both_ms take the per-click "
    "maximum of layout_ms and the corresponding visit bound. These include loopback dispatch "
    "and scheduling. Settling is excluded. navigation_ms is the browser click-to-layout clock. "
    "No paint timing. Summaries use one median per process, excluding pair zero. "
    "median_interval_ms aggregates each polling bound separately at reported precision. "
    "It excludes sampling uncertainty. Wins use observed times and are descriptive only."
)


def elapsed_ms(start, end):
    value = round((end - start) * 1000, 3)
    if not math.isfinite(value) or value <= 0:
        raise ValueError("Invalid navigation duration")
    return value


def observe(path, released, done):
    deadline = released + TIMEOUT_MS / 1000
    last_absent = released
    while not done.is_set():
        start = time.perf_counter()
        found = path.is_file()
        now = time.perf_counter()
        if not last_absent <= start <= now:
            raise ValueError("Invalid marker check timestamps")
        if now >= deadline:
            raise ValueError("Timed out observing the visit marker")
        if found:
            return round((last_absent - released) * 1000, 3), elapsed_ms(released, now)
        last_absent = start
        # Event.wait can round a short timeout to a full scheduler tick on Windows.
        # Sleep for one bounded interval and check cancellation again before I/O.
        time.sleep(min(POLL_MS / 1000, deadline - now))
    raise ValueError("Visit observation interrupted")


class Sequence(navigation.Sequence):
    def __init__(self, worker):
        super().__init__()
        self.worker = worker
        self.pending = None
        self.layout_ms = []
        self.visit_lower_ms = []
        self.visit_ms = []

    def layout(self, data, received):
        super().layout(data, received)
        if self.step:
            self.layout_ms.append(elapsed_ms(self.released, received))

    def settle(self):
        # The original protocol waits for this step's shell and visit confirmation
        # and rejects an existing marker for the next step before releasing it.
        super().settle()
        if self.pending is not None:
            lower, upper = self.pending.result()
            self.visit_lower_ms.append(lower)
            self.visit_ms.append(upper)
        if self.step <= 8:
            marker = self.profile / f"benchmark-visit-{self.step}"
            self.released = time.perf_counter()
            self.pending = self.worker.submit(observe, marker, self.released, self.done)


def sample(exe):
    row = {}
    with ThreadPoolExecutor(max_workers=1) as worker:
        worker.submit(time.perf_counter).result()  # Start the observer outside the first click.
        seq = Sequence(worker)
        try:
            navigation.launch("luma", exe, row, seq, navigation.Handler, "--benchmark-visits")
        finally:
            seq.done.set()
    if row.get("shutdown") != "browser" or len(seq.extra_waits) != 9:
        raise RuntimeError("Incomplete navigation launch")
    row.update(layout_ms=seq.layout_ms, visit_ms=seq.visit_ms, navigation_ms=seq.timings,
               visit_lower_ms=seq.visit_lower_ms,
               both_lower_ms=list(map(max, seq.layout_ms, seq.visit_lower_ms)),
               both_ms=list(map(max, seq.layout_ms, seq.visit_ms)), extra_wait_ms=seq.extra_waits)
    for metric in METRICS:
        if len(row[metric]) != 8 or not all(math.isfinite(v) and v > 0 for v in row[metric]):
            raise ValueError(f"Invalid {metric} observations")
    row["median_ms"] = {metric: median(row[metric]) for metric in METRICS}
    row["median_interval_ms"] = {}
    for metric, lower in LOWER.items():
        if len(row[lower]) != 8 or not all(0 <= a <= b for a, b in zip(row[lower], row[metric])):
            raise ValueError(f"Invalid {metric} polling bounds")
        row["median_interval_ms"][metric] = dict(lower=median(row[lower]), upper=row["median_ms"][metric])
    return row


def compare(builds, pairs):
    if pairs < 2 or pairs % 2:
        raise ValueError("Use a positive even number of measured pairs")
    digests = hashes(builds)
    warmup, samples = [], []
    wins = {key: dict(baseline=[], candidate=[], tie=[]) for key in METRICS}
    for pair in range(pairs + 1):
        values = {}
        for variant in (VARIANTS if pair % 2 else reversed(VARIANTS)):
            row = sample(builds[variant])
            (samples if pair else warmup).append(dict(pair=pair, variant=variant, **row))
            values[variant] = row["median_ms"]
            print(pair or "warm-up", variant, values[variant], flush=True)
        if pair:
            for metric in METRICS:
                a, b = (values[v][metric] for v in VARIANTS)
                winner = "tie" if a == b else "baseline" if a < b else "candidate"
                wins[metric][winner].append(pair)
    if hashes(builds) != digests:
        raise RuntimeError("A build changed during the comparison")
    summary = {v: {} for v in VARIANTS}
    intervals = {v: {} for v in VARIANTS}
    for variant in VARIANTS:
        runs = [s for s in samples if s["variant"] == variant]
        for metric in METRICS:
            times = [s["median_ms"][metric] for s in runs]
            summary[variant][metric] = dict(median=median(times), min=min(times), max=max(times))
        for metric in LOWER:
            lower = median(s["median_interval_ms"][metric]["lower"] for s in runs)
            intervals[variant][metric] = dict(lower=lower, upper=summary[variant][metric]["median"])
    return dict(method=METHOD, binary_sha256=digests, pairs=pairs, warmup_pairs=1, clicks=8,
                settle_ms=navigation.SETTLE_MS, marker_grace_ms=navigation.GRACE_MS,
                poll_ms=POLL_MS, marker_timeout_ms=TIMEOUT_MS, warmup=warmup, samples=samples,
                summary=summary, median_interval_ms=intervals, wins=wins)


def main():
    cli = argparse.ArgumentParser(description=__doc__, epilog=METHOD)
    for variant in VARIANTS:
        cli.add_argument("--" + variant, type=Path, required=True, help="Windows Luma executable")
    cli.add_argument("--pairs", type=int, default=6, help="Even number of measured pairs")
    cli.add_argument("--output", type=Path, required=True, help="Write raw samples and summaries")
    args = cli.parse_args()
    builds = {v: getattr(args, v).resolve() for v in VARIANTS}
    if os.name != "nt" or not all(path.is_file() for path in builds.values()):
        cli.error("Provide two Windows Luma executables on Windows")
    if args.pairs < 2 or args.pairs % 2 or args.output.resolve() in builds.values():
        cli.error("Use a positive even pair count and a separate output path")
    report = compare(builds, args.pairs)
    args.output.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    for variant in VARIANTS:
        print(variant, report["summary"][variant])
        print(variant, "Median polling bounds (ms)", report["median_interval_ms"][variant])
    print("Paired wins", report["wins"])


if __name__ == "__main__":
    main()
