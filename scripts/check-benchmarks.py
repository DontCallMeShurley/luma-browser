"""Check published browser and tab comparisons against its raw paired observations."""
import json
import math
from pathlib import Path
import re
from statistics import median


ROOT = Path(__file__).resolve().parents[1]


def require(ok, description):
    if not ok:
        raise SystemExit(f"Invalid benchmark report: {description}")


def paired(rows, pairs, metric):
    require(len(rows) == 2 * pairs, f"{metric} sample count")
    values = {"luma": [], "chrome": []}
    for i, row in enumerate(rows):
        pair = i // 2 + 1
        browser = "luma" if (pair + i) % 2 else "chrome"
        require(row["browser"] == browser and row["pair"] == pair, "alternating launch order")
        if metric == "navigation_ms":
            timings = row[metric]
            require(len(timings) == 8 and all(math.isfinite(x) and x > 0 for x in timings),
                    "eight link timings")
            value = median(timings)
            require(row["median_ms"] == value, "process median")
        else:
            value = row[metric]
        require(math.isfinite(value) and value > 0, f"{metric} measurement")
        values[browser].append(value)
    return [median(group) for group in values.values()]


def check_tab_switches(readme, machine):
    path = ROOT / "bench" / f"tab-switch-{machine['luma']}.json"
    report = json.loads(path.read_text(encoding="utf-8"))
    require(report["revision"] == machine["revision"] and report["run"] == machine["run"],
            "tab test revision")
    require(report["pairs"] == 6 and report["warmup_pairs"] == 1 and report["tabs"] == 64
            and report["switches_per_batch"] == len(report["selection_indices"]) == 24,
            "tab switch workload")
    for engine in ("Chromium", "WebKit"):
        data = report["engines"][engine.lower()]
        rows = data["samples"]
        require(len(rows) == 12 and len({r["bytes"] for r in rows}) == 1, engine)
        times = {"baseline": [], "candidate": []}
        for i, row in enumerate(rows):
            pair = i // 2 + 1
            variant = "baseline" if (pair + i) % 2 else "candidate"
            require(row["pair"] == pair and row["variant"] == variant, "tab test order")
            value = row["batch_ms"]
            require(math.isfinite(value) and value > 0, "tab timing")
            times[variant].append(value)
        for key, group in times.items():
            require(data["summary"][key]["median_ms"] == median(group), "tab median")
        before, after = (round(median(group), 1) for group in times.values())
        require(f"from {before:g} to {after:g} ms in {engine}" in readme, engine)


def main():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    heading = re.search(r"\| Windows Server 2025 \| Luma (\d+\.\d+\.\d+) \| Chrome (\d+) \|", readme)
    require(heading, "README comparison header")
    version, chrome = heading.groups()
    report = json.loads((ROOT / "bench" / f"windows-{version}.json").read_text(encoding="utf-8"))
    machine = report["machine"]
    require(machine["luma"] == version and machine["chrome"].split(".")[0] == chrome,
            "browser versions")
    require("Windows Server 2025" in machine["os"], "runner OS")
    require(not report["navigation"]["failures"], "navigation failures")
    for title, metric in [
        ("Launch to local page layout", "page_ms"),
        ("Same-tab link to layout", "navigation_ms"),
        ("JavaScript integer loop", "script_ms"),
        ("DOM creation and layout", "dom_ms"),
        ("Private memory", "private_mib"),
    ]:
        if metric == "navigation_ms":
            numbers = paired(report["navigation"]["samples"], 6, metric)
        else:
            numbers = paired(report["samples"], 12, metric)
        unit = "MiB" if metric == "private_mib" else "ms"
        cells = " | ".join(f"{value:.2f} {unit}" for value in numbers)
        require(readme.count(f"| {title} | {cells} |") == 1, title)
    if "](docs/benchmarks.md#switching-between-loaded-tabs)" in readme:
        check_tab_switches(readme, machine)
    print(f"Verified README medians for Luma {version} and Chrome {chrome}.")


if __name__ == "__main__":
    main()
