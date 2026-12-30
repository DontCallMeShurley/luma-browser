"""Validate the isolated Windows typed-tabs comparison using its raw observations."""
import re
from statistics import median


OFFSETS = [500, 1000, 1500]
VISIBLE = dict(one=["visible"], eight=["hidden"] * 7 + ["visible"], finish=["visible"])
COUNTERS = ("private_bytes", "working_set_bytes", "processes")


def require(ok, message):
    if not ok:
        raise ValueError("Invalid typed-tabs report: " + message)


def matches(actual, expected):
    # JSON booleans otherwise compare equal to 0 and 1 in Python.
    if isinstance(expected, dict):
        return (isinstance(actual, dict) and actual.keys() == expected.keys() and
                all(matches(actual[k], v) for k, v in expected.items()))
    # A JSON round trip can write an integral median as 42 instead of 42.0.
    return type(actual) in (int, float) and type(expected) in (int, float) and actual == expected


def array(value, count):
    return isinstance(value, list) and len(value) == count


def counters(sample):
    return all(type(sample[k]) is int and (1 if k == "processes" else 0) < sample[k] < 2**63
               for k in COUNTERS)


def launch(row, pair, variant):
    require(type(row["pair"]) is int and row["pair"] == pair and row["variant"] == variant,
            "alternating launch order")
    require(row["shutdown"] == "browser" and row["visible"] == VISIBLE and
            row["loads"] == [*range(8), 0] and all(type(i) is int for i in row["loads"]),
            "tab loads, visibility or shutdown")
    ids, flags = row["typed_ids"], row["prepared"]
    require(array(ids, 7) and all(type(i) is int and 0 < i < 2**53 for i in ids) and
            all(a < b for a, b in zip(ids, ids[1:])), "typed tab identities")
    require(array(flags, 7) and all(type(v) is bool for v in flags) and
            (variant == "warm" or not any(flags)) and matches(row["prepared_count"], sum(flags)),
            "prepared controllers")

    times, delays = row["typing_ms"], row["draft_ms"]
    require(array(times, 7) and all(type(t) in (int, float) and 0 < t < 39000 for t in times),
            "Enter timings")
    require(array(delays, 7) and all(type(t) in (int, float) and 250 <= t < 5000 for t in delays),
            "draft timings")
    values = dict(enter_to_ready_ms=median(times), draft_ms=median(delays))
    for stage in ("one", "eight", "after"):
        group = row[stage]
        require(all(array(group[k], 3) for k in (*COUNTERS, "elapsed_ms")) and
                all(counters({k: group[k][i] for k in COUNTERS}) for i in range(3)) and
                all(type(t) in (int, float) and start <= t <= start + 200
                    for t, start in zip(group["elapsed_ms"], OFFSETS)), stage + " memory samples")
        values[stage + "_private_bytes"] = median(group["private_bytes"])
    draft = row["first_draft"]
    elapsed = draft["after_marker_ms"]
    require(counters(draft) and type(elapsed) in (int, float) and 130 <= elapsed < 245,
            "first draft marker")
    values["draft_private_bytes"] = draft["private_bytes"]
    values["draft_growth_bytes"] = draft["private_bytes"] - values["one_private_bytes"]
    require(matches(row["medians"], values), "launch medians")
    return values, sum(flags)


def validate(report, digest):
    """Return the recomputed summaries or raise ValueError for invalid input."""
    try:
        require(re.fullmatch(r"[0-9A-Fa-f]{64}", digest) and report["sha256"] == digest.lower(),
                "binary digest")
        require(isinstance(report["method"], str) and report["method"].strip() and
                report["offsets_ms"] == OFFSETS and all(type(t) is int for t in report["offsets_ms"]) and
                all(matches(report[key], value) for key, value in
                    dict(pairs=6, warmup_pairs=1, rows_per_tab=1500, draft_target_ms=300).items()),
                "workload")
        require(array(report["warmup"], 2) and array(report["samples"], 12), "sample count")
        runs = {"cold": [], "warm": []}
        for index, row in enumerate(report["warmup"] + report["samples"]):
            pair = index // 2
            variant = "cold" if (pair + index) % 2 else "warm"
            observation = launch(row, pair, variant)
            if pair:
                runs[variant].append(observation)
        summary = {}
        for variant, observations in runs.items():
            totals = dict(prepared_count=sum(n for _, n in observations), submissions=42)
            for key in observations[0][0]:
                values = [row[key] for row, _ in observations]
                totals[key] = dict(median=median(values), min=min(values), max=max(values))
            summary[variant] = totals
        require(matches(report["summary"], summary), "measured summaries")
        return summary
    except (KeyError, TypeError, IndexError) as error:
        raise ValueError("Malformed typed-tabs report") from error
