"""Validate the isolated Windows typed-tabs comparison using its raw observations."""
import re
from statistics import median


OFFSETS = [500, 1000, 1500]
VISIBLE = dict(one=["visible"], eight=["hidden"] * 7 + ["visible"], finish=["visible"])
COUNTERS = ("private_bytes", "working_set_bytes", "processes")
REPORT_FIELDS = {"method", "sha256", "pairs", "warmup_pairs", "offsets_ms", "rows_per_tab",
                 "draft_target_ms", "warmup", "samples", "summary"}
LAUNCH_FIELDS = {"pair", "variant", "medians", "prepared_count", "one", "eight", "after",
                 "loads", "visible", "shutdown", "typing_ms", "draft_ms", "typed_ids", "prepared"}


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


def controller_count(row, name, variant):
    flags = row[name]
    require(array(flags, 7) and all(type(v) is bool for v in flags) and
            (variant == "warm" or not any(flags)) and matches(row[name + "_count"], sum(flags)),
            name + " controllers")
    return sum(flags)


def launch(row, pair, variant, paste, home=False):
    fields = LAUNCH_FIELDS.copy()
    if paste is not None:
        fields.update(("paste", "pending", "pending_count"))
    if not paste:
        fields.add("first_draft")
    if home:
        fields.update(("lead_ms", "opening_ms"))
    require(isinstance(row, dict) and row.keys() == fields, "launch fields")
    require(type(row["pair"]) is int and row["pair"] == pair and row["variant"] == variant,
            "alternating launch order")
    require(row["shutdown"] == "browser" and row["visible"] == VISIBLE and
            row["loads"] == [*range(8), 0] and all(type(i) is int for i in row["loads"]),
            "tab loads, visibility or shutdown")
    ids = row["typed_ids"]
    require(array(ids, 7) and all(type(i) is int and 0 < i < 2**53 for i in ids) and
            all(a < b for a, b in zip(ids, ids[1:])), "typed tab identities")
    counts = dict(prepared_count=controller_count(row, "prepared", variant))
    if paste is not None:
        require(row["paste"] is paste, "paste marker")
        counts["pending_count"] = controller_count(row, "pending", variant)
        require(not any(a and b for a, b in zip(row["prepared"], row["pending"])),
                "simultaneous ready and pending controllers")

    times, delays = row["typing_ms"], row["draft_ms"]
    require(array(times, 7) and all(type(t) in (int, float) and 0 < t < 39000 for t in times),
            "Enter timings")
    minimum = 0 if paste else 250
    require(array(delays, 7) and all(type(t) in (int, float) and minimum <= t < 5000 for t in delays),
            "draft timings")
    values = dict(enter_to_ready_ms=median(times), draft_ms=median(delays))
    if home:
        leads, openings = row["lead_ms"], row["opening_ms"]
        require(array(leads, 7) and array(openings, 7)
                and all(type(lead) in (int, float) and 110 <= lead < 2000
                        and type(total) in (int, float) and 0 < total < 39000
                        and total + 0.001 >= lead + draft + typing
                        for lead, total, draft, typing in zip(leads, openings, delays, times)),
                "Home paste lead or new-tab duration")
        values.update(lead_ms=median(leads), new_tab_to_ready_ms=median(openings))
    for stage in ("one", "eight", "after"):
        group = row[stage]
        require(isinstance(group, dict) and group.keys() == {*COUNTERS, "elapsed_ms"} and
                all(array(group[k], 3) for k in group) and
                all(counters({k: group[k][i] for k in COUNTERS}) for i in range(3)) and
                all(type(t) in (int, float) and start <= t <= start + 200
                    for t, start in zip(group["elapsed_ms"], OFFSETS)), stage + " memory samples")
        values[stage + "_private_bytes"] = median(group["private_bytes"])
    if not paste:
        draft = row["first_draft"]
        elapsed = draft["after_marker_ms"]
        require(isinstance(draft, dict) and draft.keys() == {*COUNTERS, "after_marker_ms"} and
                counters(draft) and type(elapsed) in (int, float) and 130 <= elapsed < 245,
                "first draft marker")
        values["draft_private_bytes"] = draft["private_bytes"]
        values["draft_growth_bytes"] = draft["private_bytes"] - values["one_private_bytes"]
    require(matches(row["medians"], values), "launch medians")
    return values, counts


def validate(report, digest, *, paste=None, home=False):
    """Recompute summaries for legacy typing, typing, immediate paste or paste after Home."""
    try:
        require(paste is None or type(paste) is bool, "mode")
        require(type(home) is bool and (not home or paste is True), "Home paste mode")
        fields = REPORT_FIELDS | {"lead_target_ms"} if home else REPORT_FIELDS
        require(isinstance(report, dict) and report.keys() == fields, "report fields")
        if home:
            require(type(report["lead_target_ms"]) is int and report["lead_target_ms"] == 120, "Home lead")
        require(re.fullmatch(r"[0-9A-Fa-f]{64}", digest) and report["sha256"] == digest.lower(),
                "binary digest")
        require(isinstance(report["method"], str) and report["method"].strip() and
                report["offsets_ms"] == OFFSETS and all(type(t) is int for t in report["offsets_ms"]) and
                all(matches(report[key], value) for key, value in
                    dict(pairs=6, warmup_pairs=1, rows_per_tab=1500, draft_target_ms=0 if paste else 300).items()),
                "workload")
        require(array(report["warmup"], 2) and array(report["samples"], 12), "sample count")
        runs = {"cold": [], "warm": []}
        for index, row in enumerate(report["warmup"] + report["samples"]):
            pair = index // 2
            variant = "cold" if (pair + index) % 2 else "warm"
            observation = launch(row, pair, variant, paste, home)
            if pair:
                runs[variant].append(observation)
        summary = {}
        for variant, observations in runs.items():
            totals = {key: sum(counts[key] for _, counts in observations) for key in observations[0][1]}
            totals["submissions"] = 42
            for key in observations[0][0]:
                values = [row[key] for row, _ in observations]
                totals[key] = dict(median=median(values), min=min(values), max=max(values))
            summary[variant] = totals
        require(matches(report["summary"], summary), "measured summaries")
        return summary
    except (KeyError, TypeError, IndexError) as error:
        raise ValueError("Malformed typed-tabs report") from error
