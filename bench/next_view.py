"""Local Windows trial of normal and prepared next views in one Luma executable."""
import argparse
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import re
from statistics import median


VARIANTS = ("normal", "next_view")
CLAIMS = ("ready", "pending", "miss")
OFFSETS = [500, 1000, 1500]
METRICS = ("private_bytes", "working_set_bytes")
STAGES = ("one", "eight", "after")
REPORT_FIELDS = {"sha256", "method", "pairs", "warmup_pairs", "rows_per_tab", "offsets_ms",
                 "warmup", "samples", "summary", "wins", "claims"}
LAUNCH_FIELDS = {"pair", "variant", "metrics", *STAGES, "loads", "visible", "shutdown",
                 "tab_step_ms", "tab_layout_ms", "one_to_eight_ms", "tab_trace", "native_tab_phases_ms"}
METHOD = (
    "Fresh hidden Luma processes and disposable profiles, same executable and eight loopback "
    "pages. Only next_view adds --benchmark-next-view. The server measures one_to_eight_ms "
    "from releasing the one-tab hold to the eighth validated layout. Each step splits at "
    "the server's validated page GET. Startup, preparation before release and paint are outside "
    "the interval. Native controller_ms measures request to controller availability, so a "
    "prepared view can move work outside that interval. navigation_ms ends at native completion. "
    "Use each clock separately. Launch metrics use medians of seven steps or three process-tree "
    "readings per stage. Private bytes measure private commit. Summed working sets can count "
    "shared pages repeatedly. After follows unloading seven tabs. Include all claims, even "
    "misses. Alternate order, exclude pair zero and list lower-valued pairs for each metric."
)

WAKE_METHOD = (
    "Queue seven background links before the one-page memory readings. The native checkpoint "
    "requires seven sleeping tabs without controllers. Select them in order after the hold. "
    "The original blank can stay ready through queuing. Each selection can reuse a completed "
    "blank, never a pending one. Private working set counts resident private pages per process tree. "
    "The last restoration is outside the timed selections. "
) + METHOD.replace("--benchmark-next-view", "--benchmark-wake-warm instead of --benchmark-wake")


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def order(pair):
    return VARIANTS if pair % 2 else VARIANTS[::-1]


def matches(actual, expected):
    """Compare derived numeric fields without accepting true and false as 1 and 0."""
    if isinstance(expected, dict):
        return (isinstance(actual, dict) and actual.keys() == expected.keys() and
                all(matches(actual[k], v) for k, v in expected.items()))
    if isinstance(expected, list):  # Winning pair indices.
        return actual == expected and all(type(i) is int for i in actual)
    return type(actual) in (int, float) and actual == expected


def metrics(row, enabled, *, wake=False, resident=False):
    require(row["loads"] == [*range(8), 0] and all(type(i) is int for i in row["loads"]) and
            row["shutdown"] == "browser" and
            row["visible"] == dict(one=["visible"], eight=["hidden"] * 7 + ["visible"], finish=["visible"]),
            "Incomplete load, visibility or shutdown sequence")
    require(("next_view" in row) == enabled, "Wrong trial mode")
    if enabled:
        receipt = row["next_view"]
        fields = {"enabled", *CLAIMS} | ({"outcomes"} if wake else set())
        require(isinstance(receipt, dict) and set(receipt) == fields and
                receipt["enabled"] is True and all(type(receipt[k]) is int and receipt[k] >= 0 for k in CLAIMS)
                and sum(receipt[k] for k in CLAIMS) == 7, "Invalid next-view receipt")
        if wake:
            outcomes = receipt["outcomes"]
            require(isinstance(outcomes, list) and len(outcomes) == 7 and receipt["pending"] == 0
                    and all(receipt[k] == outcomes.count(k) for k in CLAIMS), "Invalid wake claims")
    if wake:
        ids = row["queued_ids"]
        require(isinstance(ids, list) and len(ids) == 8 and all(type(i) is int and 0 < i < 2**53 for i in ids)
                and all(b == a + 1 for a, b in zip(ids, ids[1:])),
                "Missing sleeping tab queue")

    trace = row["tab_trace"]
    steps, layouts = row["tab_step_ms"], row["tab_layout_ms"]
    require(isinstance(trace, dict) and trace.keys() == {"get_ms", "before_get_ms", "after_get_ms", "visibility"}
            and trace["visibility"] == ["visible"] * 7, "Missing GET trace or inactive page")
    gets, before, after = (trace[k] for k in ("get_ms", "before_get_ms", "after_get_ms"))
    require(all(isinstance(xs, list) and len(xs) == 7 and all(type(t) in (int, float) and 0 < t < 39000 for t in xs)
                for xs in (steps, layouts, gets, before, after))
            and matches(row["one_to_eight_ms"], layouts[-1]), "Incomplete tab trace")
    previous = 0
    for step, layout, get, a, b in zip(steps, layouts, gets, before, after):
        require(previous < get < layout and abs(previous + a - get) < 1e-9 and
                abs(get + b - layout) < 1e-9 and abs(a + b - step) < 1e-9, "Inconsistent GET split")
        previous = layout

    phases = row.get("native_tab_phases_ms", [])
    require(isinstance(phases, list) and len(phases) == 7, "Missing native controller trace")
    previous = 0
    for tab in phases:
        require(isinstance(tab, dict) and tab.keys() == {"request", "controller", "navigate", "complete"}
                and all(type(t) in (int, float) and math.isfinite(t) for t in tab.values())
                and previous < tab["request"] < tab["controller"] <= tab["navigate"] < tab["complete"],
                "Invalid native phase order")
        previous = tab["complete"]
    values = dict(one_to_eight_ms=layouts[-1], tab_step_ms=median(steps),
                  before_get_ms=median(before), after_get_ms=median(after),
                  controller_ms=median(t["controller"] - t["request"] for t in phases),
                  navigation_ms=median(t["complete"] - t["navigate"] for t in phases))
    if wake:
        require(phases[0]["request"] > row["one"]["elapsed_ms"][-1] and phases[-1]["complete"] < 39000
                and all(t["navigate"] - t["request"] <= limit + 1 for t, limit in zip(phases, before)),
                "Controller work outside the selection interval")
        values["first_ms"] = steps[0]
        values["remaining_ms"] = median(steps[1:])
    counters = (*METRICS, "private_working_set_bytes") if wake or resident else METRICS
    for stage in STAGES:
        sample = row[stage]
        require(isinstance(sample, dict) and sample.keys() == {*counters, "processes", "elapsed_ms"} and
                all(isinstance(xs, list) and len(xs) == len(OFFSETS) for xs in sample.values()) and
                all(type(n) is int and 1 < n < 2**63 for n in sample["processes"]) and
                all(type(v) is int and 0 < v < 2**63 for key in counters for v in sample[key]) and
                all(type(t) in (int, float) and o <= t <= o + 200
                    for o, t in zip(OFFSETS, sample["elapsed_ms"])), "Invalid memory readings")
        if wake or resident:
            require(all(p <= w for p, w in zip(sample["private_working_set_bytes"], sample["working_set_bytes"])),
                    "Private RAM exceeds total working set")
        for metric in counters:
            values[f"{stage}_{metric}"] = median(sample[metric])
    return values


def aggregate(samples):
    runs = {name: [s for s in samples if s["variant"] == name] for name in VARIANTS}
    summary, wins = {name: {} for name in VARIANTS}, {}
    for key in samples[0]["metrics"]:
        values = {name: [r["metrics"][key] for r in rows] for name, rows in runs.items()}
        for name, ns in values.items():
            summary[name][key] = dict(median=median(ns), min=min(ns), max=max(ns))
        winners = wins[key] = dict(normal=[], next_view=[], tie=[])
        for pair, (normal, trial) in enumerate(zip(values["normal"], values["next_view"], strict=True), 1):
            winner = "tie" if normal == trial else "normal" if normal < trial else "next_view"
            winners[winner].append(pair)
    claims = {k: sum(r["next_view"][k] for r in runs["next_view"]) for k in CLAIMS}
    return dict(summary=summary, wins=wins, claims=claims)


def validate(report, binary_sha256, *, wake=False):
    """Verify a six-pair release report using only the Python standard library."""
    try:
        require(isinstance(report, dict) and report.keys() == REPORT_FIELDS, "Unexpected next-view fields")
        require(all(isinstance(s, str) and re.fullmatch(r"[0-9a-fA-F]{64}", s)
                    for s in (report["sha256"], binary_sha256)) and
                report["sha256"].lower() == binary_sha256.lower(), "Wrong next-view binary")
        require(report["method"] == (WAKE_METHOD if wake else METHOD) and report["offsets_ms"] == OFFSETS and
                all(type(t) is int for t in report["offsets_ms"]) and
                all(type(report[k]) is int and report[k] == v for k, v in
                    dict(pairs=6, warmup_pairs=1, rows_per_tab=1500).items()), "Wrong next-view workload")
        measured = []
        for section, count in (("warmup", 2), ("samples", 12)):
            rows = report[section]
            require(isinstance(rows, list) and len(rows) == count, "Incomplete next-view pairs")
            for i, row in enumerate(rows):
                pair = 0 if section == "warmup" else 1 + i // 2
                variant = order(pair)[i % 2]
                enabled = variant == "next_view"
                fields = LAUNCH_FIELDS | {"next_view"} if enabled else LAUNCH_FIELDS
                if wake:
                    fields = fields | {"queued_ids"}
                require(isinstance(row, dict) and row.keys() == fields and type(row["pair"]) is int and
                        row["pair"] == pair and row["variant"] == variant, "Wrong next-view order")
                values = metrics(row, enabled, wake=wake)
                require(matches(row["metrics"], values), "Wrong next-view launch metrics")
                if pair:
                    measured.append(dict(row, metrics=values))
        computed = aggregate(measured)
        for key, expected in computed.items():
            require(matches(report[key], expected), f"Incorrect next-view {key}")
        require(all(type(n) is int for n in report["claims"].values()), "Invalid next-view totals")
        return computed["summary"]
    except (KeyError, TypeError, IndexError, OverflowError, AttributeError) as exc:
        raise ValueError("Malformed next-view report") from exc


def compare(exe, pairs, *, wake=False):
    from memory import run

    require(pairs >= 2 and pairs % 2 == 0, "Use an even number of measured pairs")
    digest = sha256(exe.read_bytes()).hexdigest()
    warmup, samples = [], []
    for pair in range(pairs + 1):
        for name in order(pair):
            enabled = name == "next_view"
            row = run("luma", exe, next_view=enabled, wake=wake)
            sample = dict(pair=pair, variant=name, metrics=metrics(row, enabled, wake=wake), **row)
            (samples if pair else warmup).append(sample)
            print(pair or "warm-up", name, row["one_to_eight_ms"], "ms", row.get("next_view", ""), flush=True)
    require(sha256(exe.read_bytes()).hexdigest() == digest, "Luma changed during the comparison")
    return dict(sha256=digest, method=WAKE_METHOD if wake else METHOD, pairs=pairs, warmup_pairs=1, rows_per_tab=1500,
                offsets_ms=OFFSETS.copy(), warmup=warmup, samples=samples, **aggregate(samples))


def main():
    cli = argparse.ArgumentParser(description=__doc__, epilog=METHOD)
    cli.add_argument("--wake", action="store_true", help="Select seven previously queued sleeping tabs")
    cli.add_argument("--luma", type=Path, required=True)
    cli.add_argument("--pairs", type=int, default=6)
    cli.add_argument("--output", type=Path, required=True)
    args = cli.parse_args()
    if os.name != "nt" or args.pairs < 2 or args.pairs % 2 or not args.luma.is_file():
        cli.error("Use Windows, a Luma executable and an even number of measured pairs")
    if args.output.exists() and args.output.samefile(args.luma):
        cli.error("The report must have its own output path")
    try:
        report = compare(args.luma.resolve(), args.pairs, wake=args.wake)
    except (RuntimeError, ValueError) as error:
        raise SystemExit(str(error)) from None
    args.output.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(report["summary"], report["claims"], report["wins"]["one_to_eight_ms"])


if __name__ == "__main__":
    main()
