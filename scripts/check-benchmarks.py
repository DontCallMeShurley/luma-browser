"""Verify published medians and reuse those same values in GitHub Releases."""
import argparse
import json
import math
from pathlib import Path
import re
from statistics import median
import sys


ROOT = Path(__file__).resolve().parents[1]


def require(ok, description):
    if not ok:
        raise SystemExit(f"Invalid benchmark report: {description}")


def paired(rows, pairs, metric, names=("luma", "chrome")):
    require(len(rows) == 2 * pairs, f"{metric} sample count")
    values = {name: [] for name in names}
    for i, row in enumerate(rows):
        pair = i // 2 + 1
        browser = names[0] if (pair + i) % 2 else names[1]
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


def render_notes(version, header, rows):
    repo = "https://github.com/DontCallMeShurley/luma-browser"
    tag = f"v{version}"
    source = ROOT / ".github" / "releases" / f"{tag}.md"
    message = source.read_text(encoding="utf-8").strip() if source.is_file() else ""
    intro, _, changes = message.partition("\n\n")
    download = f"{repo}/releases/download/{tag}"
    table = "\n".join([header, "| --- | ---: | ---: |", *rows])
    parts = [
        intro, table,
        "Medians on one Windows VM with local pages, hidden Luma and headless Chrome. "
        f"[Test details and raw data]({repo}/blob/{tag}/docs/benchmarks.md)",
        changes,
        f"[Windows EXE]({download}/Luma.exe) · [macOS DMG]({download}/Luma-macos-universal2.dmg) · "
        f"[Ubuntu DEB]({download}/Luma-linux-x64.deb) · [Checksums]({download}/SHA256SUMS.txt)",
        "Experimental builds. Windows and Linux are unsigned. The Mac app is ad hoc signed and lacks notarization.",
    ]
    return "\n\n".join(part for part in parts if part)


def check_folder_speedup(message, machine):
    path = ROOT / "bench" / f"folder-list-{machine['luma']}.json"
    if not path.is_file():
        return
    report = json.loads(path.read_text(encoding="utf-8"))
    require(report["revision"] == machine["revision"] and report["run"] == machine["run"],
            "folder test revision")
    require(report["size"] == 5000 and report["batch"] == 80 and report["pairs"] == 6,
            "folder workload")
    for name in ["chromium", "webkit"]:
        rows = report["engines"][name]["samples"]
        require(len(rows) == 12, "folder sample count")
        times = {"baseline": [], "candidate": []}
        for i, row in enumerate(rows):
            pair = i // 2 + 1
            variant = "baseline" if (pair + i) % 2 else "candidate"
            require(row["pair"] == pair and row["variant"] == variant, "folder sample order")
            require(row["initial_rows"] == (5000 if variant == "baseline" else 80)
                    and row["total_rows"] == 5000, "folder reachability")
            require(math.isfinite(row["open_ms"]) and row["open_ms"] > 0, "folder timing")
            times[variant].append(row["open_ms"])
        if name == "chromium":
            ratio = median(times["baseline"]) / median(times["candidate"])
            require(f"{ratio:.1f}×" in message.splitlines()[0], "folder speedup in release notes")


def validate_pairs(section, metrics, count=6, *, rounded=()):
    rows = section["samples"]
    require(len(rows) == count * 2 and [(s["pair"], s["variant"]) for s in section["warmup"]] ==
            [(0, "candidate"), (0, "baseline")], "sample count and warm-up")
    for i, row in enumerate(rows):
        pair = i // 2 + 1
        variant = "baseline" if (pair + i) % 2 else "candidate"
        require(row["pair"] == pair and row["variant"] == variant, "alternating shell order")
    for metric in metrics:
        for variant in ["baseline", "candidate"]:
            times = [s[metric] for s in rows if s["variant"] == variant]
            coarse = metric in rounded or metric in (
                "startup_minus_page_ms", "open_ms", "full_ms", "search_ms", "search_full_ms")
            require(all(math.isfinite(t) and (t >= 0 if coarse else t > 0)
                        for t in times), metric)
            require(section["summary"][variant][metric] ==
                    dict(median=median(times), min=min(times), max=max(times)), "shell summary")


def check_first_layout(message, machine):
    if machine["luma"] != "0.14.0":
        return
    report = json.loads((ROOT / "bench" / "first-layout-0.14.0.json").read_text(encoding="utf-8"))
    require(report["revision"] == machine["revision"] and report["run"] == machine["run"]
            and report["baseline"] == "885aa195a2314290f5a9ea900e760bf09a67f49e", "layout versions")
    require(report["pairs"] == 6 and report["warmup_pairs"] == 1, "layout workload")
    for case, size in [("default", (0, 0, 6)), ("populated", (5000, 400, 8))]:
        profile = report["scenarios"][case]
        require((profile["bookmarks"], profile["history"], profile["pins"]) == size and
                profile["show_bar"] == bool(size[0]) and profile["packet_count"] == 4 and
                profile["total_bytes"] == sum(profile["packet_bytes"].values()), "startup profile")
        for name, host in [("chromium", "windows"), ("webkit", "linux")]:
            engine = report["engines"][name]
            require(engine["host"] == host, "layout platform")
            section = engine["scenarios"][case]
            validate_pairs(section, ["layout_ms"])
            require(section["calls"] == dict(baseline=dict(library=3, refresh=4),
                                             candidate=dict(library=1, refresh=1)), "render counts")
            visible = {s["visible_bookmarks"] for s in section["samples"] + section["warmup"]}
            require(len(visible) == 1 and (min(visible) > 0 if size[0] else visible == {0}), "bar layout")
    summary = report["engines"]["chromium"]["scenarios"]["populated"]["summary"]
    before, after = (summary[v]["layout_ms"]["median"] for v in ("baseline", "candidate"))
    intro = message.splitlines()[0]
    require(f"**{before / after:.2f}× faster**" in intro and f"({before:.2f} → {after:.2f} ms" in intro,
            "populated first layout in release notes")


def check_large_tabs(message, machine):
    if machine["luma"] != "0.13.0":
        return
    path = ROOT / "bench" / "large-tabs-0.13.0.json"
    report = json.loads(path.read_text(encoding="utf-8"))
    require(report["revision"] == machine["revision"] and report["run"] == machine["run"]
            and report["baseline"] == "4859f3897ee813900d35bd0e40c5f6ee7603a60d", "tab test versions")
    require(report["tabs"] == 1000 and report["sleeping"] == 999 and report["updates_per_batch"] == 6
            and report["pairs"] == 6 and report["warmup_pairs"] == 1, "tab workload")
    for name in ["chromium", "webkit"]:
        engine = report["engines"][name]
        require(engine["host"] == ("windows" if name == "chromium" else "linux"), "tab shell")
        validate_pairs(engine, ["initial_ms", "updates_ms"])
        rows = engine["samples"]
        for key in ["initial_bytes", "updates_bytes", "visible_tabs"]:
            require(len({s[key] for s in rows + engine["warmup"]}) == 1 and rows[0][key] > 0, key)
        for row in rows:
            variant = row["variant"]
            require(row["visible_tabs"] <= row["rendered_tabs"] and
                    (row["rendered_tabs"] == 1000 if variant == "baseline" else row["rendered_tabs"] <= 128),
                    "tab layout")
    summary = report["engines"]["chromium"]["summary"]
    before, after = (summary[v]["updates_ms"]["median"] for v in ("baseline", "candidate"))
    intro = message.splitlines()[0]
    require(f"**{before / after:.1f}× faster**" in intro and f"({before:.2f} → {after:.2f} ms" in intro,
            "six-update speedup in release notes")


def validate_launch(sample, luma):
    tracks = [
        ("profile_ready", "engine_start", "frame_ready", "engine_ready"),
        ("engine_ready", "shell_controller", "shell_nav", "shell_ready", "shell_layout"),
        ("engine_ready", "page_controller", "page_nav", "page_complete"),
    ]
    keys = {key for track in tracks for key in track}
    if luma:
        phases = sample.get("phases_ms", {})
        require(set(phases) == keys and all(type(t) in (int, float) and math.isfinite(t) and t >= 0
                                             for t in phases.values()), "launch phases")
        for track in tracks:
            values = [phases[k] for k in track]
            require(values == sorted(values), "launch phase order")
    require(sample["startup_ms"] >= sample["page_ms"], "page and shell layout")


def check_relaunches(report):
    for sample in report["samples"] + report["relaunch"]:
        validate_launch(sample, sample["browser"] == "luma")
    return paired(report["relaunch"], 6, "page_ms")


def check_profile_load(report, message):
    data = report["profile_load"]
    require(data["unit"] == "ns_per_batch" and data["pairs"] == 20 and data["warmup_pairs"] == 2,
            "profile test protocol")
    cases = data["cases"]
    require([case["name"] for case in cases] == ["default", "large"], "profile workloads")
    for case, expected in zip(cases, [(0, 0, 500), (5000, 400, 1)]):
        require((case["bookmarks"], case["history"], case["iterations"]) == expected and
                case["pins"] == 6 and case["bytes"] > 0, "profile size")
        for version in ["previous", "current"]:
            times = case[version]
            require(len(times) == 20 and all(type(t) is int and t > 0 for t in times), "decode timing")
    before, after = (median(cases[1][v]) / 1_000_000 for v in ["previous", "current"])
    intro = message.splitlines()[0]
    require(f"**{before / after:.2f}× faster**" in intro and f"({before:.2f} → {after:.2f} ms" in intro
            and "0.14.0" in intro and "5,000 bookmarks" in intro, "large profile decoding in release notes")


def check_memory(data):
    offsets = [500, 1000, 1500]
    require(data["offsets_ms"] == offsets and data["rows_per_tab"] == 1500 and not data["failures"],
            "memory workload")
    require([(s["pair"], s["browser"]) for s in data["warmup"]] == [(0, "chrome"), (0, "luma")],
            "memory warm-up")
    samples = []
    for sample in data["warmup"] + data["samples"]:
        luma = sample["browser"] == "luma"
        require(sample["loads"] == list(range(8)) + ([0] if luma else []), "tab load order")
        single, eight = ["visible"], ["hidden"] * 7 + ["visible"]
        require(sample["visible"] == dict(one=single, eight=eight, finish=single if luma else eight),
                "tab visibility")
        require(sample["shutdown"] == "browser" or (not luma and sample["shutdown"] == "runner"),
                "memory test shutdown")
        row = dict(browser=sample["browser"], pair=sample["pair"])
        for stage in ("one", "eight", "after"):
            group = sample[stage]
            sizes, counts, times = group["private_bytes"], group["processes"], group["elapsed_ms"]
            require(len(sizes) == len(counts) == len(times) == 3 and
                    all(type(v) is int and v > 0 for v in sizes) and
                    all(type(v) is int and v > 1 for v in counts) and
                    all(target <= t <= target + 200 for t, target in zip(times, offsets)),
                    f"{stage} memory snapshots")
            row[stage] = median(sizes) / 2**20
        samples.append(row)
    return {stage: paired(samples[2:], 6, stage) for stage in ("one", "eight", "after")}


def check_savings(text, memory):
    before, after = memory["eight"][0], memory["after"][0]
    saving = 100 * (1 - after / before)
    require(saving > 0 and f"**{saving:.1f}%**" in text and
            f"({before:.2f} → {after:.2f} MiB)" in text, "Luma unload savings")


def check_omnibox(message, machine):
    report = json.loads((ROOT / "bench" / "omnibox-0.17.0.json").read_text(encoding="utf-8"))
    require(report["run"] == machine["run"] and report["revision"] == machine["revision"]
            and report["baseline"] == "985e31d49d8d9b12057958e3013fc5cf7b311e8d", "address benchmark source")
    queries = {"early": "Reading 1", "late": "Visit 399", "absent": "NoMatch42"}
    require(report["pairs"] == 6 and report["warmup_pairs"] == 1 and report["bookmarks"] == 5000
            and report["history"] == 400 and report["queries"] == queries and report["inputs_per_case"] == 9
            and report["expected_counts"] == {"early": [6] * 9, "late": [6] * 8 + [1],
                                              "absent": [6, 6] + [0] * 7}, "address benchmark workload")
    for engine, host in [("chromium", "windows"), ("webkit", "linux")]:
        section = report["engines"][engine]
        require(section["host"] == host, "address benchmark platform")
        validate_pairs(section, ["early_ms", "late_ms", "absent_ms", "total_ms"])
        for row in section["samples"] + section["warmup"]:
            require(set(row["inputs_ms"]) == set(queries), "address queries")
            for case, times in row["inputs_ms"].items():
                require(len(times) == 9 and all(math.isfinite(t) and t >= 0 for t in times)
                        and round(sum(times), 3) == row[case + "_ms"] > 0, "input intervals")
            require(round(sum(row[q + "_ms"] for q in queries), 3) == row["total_ms"], "input total")
    summary = report["engines"]["chromium"]["summary"]
    before, after = (summary[v]["total_ms"]["median"] for v in ("baseline", "candidate"))
    intro = message.splitlines()[0]
    require(before > after and f"**{before / after:.2f}× faster**" in intro
            and f"({before:.2f} → {after:.2f} ms" in intro and "0.16.0" in intro
            and "27 keystrokes" in intro and "Chromium" in intro, "address speedup in release notes")


def check_selection(message, machine):
    report = json.loads((ROOT / "bench" / "selection-0.18.0.json").read_text(encoding="utf-8"))
    require(report["run"] == machine["run"] and report["revision"] == machine["revision"]
            and report["baseline"] == "5aa796200a90ebf41871daa25dbf220d797a3248", "selection benchmark source")
    require(report["pairs"] == 6 and report["warmup_pairs"] == 1 and report["switches_per_batch"] == 24,
            "selection sample count")
    for count in (64, 5000):
        case = report["scenarios"][str(count)]
        indices = [case["initial_index"], *case["selection_indices"]]
        require(case["tabs"] == count and case["pinned"] == 2 and case["sleeping"] == 0
                and len(indices) == 25 and min(indices) == 0 and max(indices) == count - 1
                and all(a != b for a, b in zip(indices, indices[1:])), "warm selection scenario")
        for engine, host in [("chromium", "windows"), ("webkit", "linux")]:
            data = report["engines"][engine]
            require(data["host"] == host, "selection platform")
            section = data["scenarios"][str(count)]
            validate_pairs(section, ["batch_ms", "bytes"])
            for row in section["samples"] + section["warmup"]:
                require(row["initial_bytes"] > 0 and 1 < row["peak_rendered"] <= min(count, 128)
                        and row["batch_ms"] > 0, "selection layout")
                require(row["bytes"] == section["summary"][row["variant"]]["bytes"]["median"],
                        "selection payload length")
            sizes = [section["summary"][v]["bytes"]["median"] for v in ("baseline", "candidate")]
            require(sizes[0] > sizes[1], "compact selections")
    summary = report["engines"]["chromium"]["scenarios"]["5000"]["summary"]
    before, after = (summary[v]["batch_ms"]["median"] for v in ("baseline", "candidate"))
    intro = message.splitlines()[0]
    require(before > after and f"**{before / after:.2f}× faster**" in intro
            and f"({before:.2f} → {after:.2f} ms" in intro and "0.17.0" in intro
            and "24 switches" in intro and "5,000 tabs" in intro and "Chromium" in intro,
            "selection speedup in release notes")


def check_traversal(data, names=("luma", "chrome")):
    require(data["pages"] == [0, 1, 2, 3, 4, 3, 2, 1, 0, 1, 2, 3, 4] and not data["failures"]
            and data["settle_ms"] == 220 and data["marker_grace_ms"] == 2000, "traversal sequence")
    require([(r["browser"], r["pair"]) for r in data["warmup"]] ==
            [(name, 0) for name in reversed(names)], "traversal warm-up")
    sections = [("combined", "", 0, 8), ("back", "back_", 0, 4), ("forward", "forward_", 4, 8)]
    for row in data["warmup"] + data["samples"]:
        require(len(row["extra_wait_ms"]) == 13 and all(0 <= t < 2000 for t in row["extra_wait_ms"]),
                "history acknowledgments")
        require(len(row["traversal_ms"]) == len(row["restored"]) == len(row["fetched"])
                == len(row["navigation_type"]) == 8, "eight traversal reports")
        require(all(math.isfinite(t) and t > 0 for t in row["traversal_ms"]), "traversal timings")
        for cached, fetched, kind in zip(row["restored"], row["fetched"], row["navigation_type"]):
            require(type(cached) is bool and type(fetched) is bool and kind in ("navigate", "back_forward")
                    and (not fetched if cached else kind == "back_forward"), "history cache report")
        for _, prefix, start, stop in sections:
            require(median(row["traversal_ms"][start:stop]) == row[prefix + "median_ms"]
                    and sum(row["restored"][start:stop]) == row[prefix + "restores"], "direction summary")
    for name in names:
        rows = [s for s in data["samples"] if s["browser"] == name]
        require(len(rows) == 6, "traversal pair count")
        for label, prefix, _, _ in sections:
            times = [s[prefix + "median_ms"] for s in rows]
            require(data["summary"][name][label] ==
                    dict(median_ms=median(times), min_ms=min(times), max_ms=max(times),
                         restores=sum(s[prefix + "restores"] for s in rows)), "traversal summary")
    return paired(data["samples"], 6, "median_ms", names)


def check_restore(machine):
    report = json.loads((ROOT / "bench" / "restore-layout-0.19.0.json").read_text(encoding="utf-8"))
    require(report["run"] == machine["run"] and report["revision"] == machine["revision"]
            and report["baseline"] == "ed701a9b024aa5c2d8b2ba4485499047bfa37037"
            and report["pairs"] == 6 and report["warmup_pairs"] == 1, "restored shell source")
    for engine, host in [("chromium", "windows"), ("webkit", "linux")]:
        data = report["engines"][engine]
        require(data["host"] == host, "restored shell platform")
        validate_pairs(data, ["restore_ms", "first_home_ms"])
        for row in data["samples"] + data["warmup"]:
            require(row["home_images"] == 7 and row["restore_images"] ==
                    (7 if row["variant"] == "baseline" else 0), "shortcut image availability")
    return report["engines"]["chromium"]["summary"]


def check_launch_pair(report, populated=False):
    pair = report["populated_pair" if populated else "launch_pair"]
    machine = report["machine"]
    count = 6 if populated else 12
    if populated:
        require(pair["library"] == dict(bookmarks=5000, history=400, pins=8, show_bar=True,
                                        recovery_history=0), "populated profile fixture")
    require(pair["mode"] == ("populated" if populated else "relaunch")
            and pair["pairs"] == count and pair["warmup_pairs"] == 1,
            "paired relaunch protocol")
    require(pair["binary_sha256"] == {
        "baseline": {
            "0.20.0": "3ae00249117e9d9421280903c91f28994cbfdaf6e1fc754c491edcfb88d5d6e3",
            "0.21.0": "3ae00249117e9d9421280903c91f28994cbfdaf6e1fc754c491edcfb88d5d6e3",
            "0.22.0": "df8619f0568e39fafe3bdb9c0c5f55a0a5a5bdb71c65094135d19f85e3495ba3",
            "0.23.0": "345032404e58c8b1cf34dd1cbe48a5099d5a2a4dea8dd9bd48bd2141547a754a",
            "0.24.0": "23e829ca7d1bcb465e0d81b6a8df953017566725a9fbd43a9e3089aca1792984",
            "0.25.0": "f8f53a9887e32e2e430efd025a5a353d53a3a22e39255faa6bcd690c133cf085",
            "0.26.0": "d5b9aa5c3942a3882017ab58f77ce2a05ccc6cbd0e34eb334103027a40a6b0ae",
            "0.27.0": "7bbe09e1255b84d629e522cb079df89c65cb87f7aa0ad6f362470e1899dc898e",
            "0.28.0": "da009e0c299be17b6b672d40177265357603e9774cf1831a1a300d104b358b00",
            "0.29.0": "dd1738b701481afd2ba4c3d1f8be3efc40f2efd2b659cf72e5827e88123b33d5",
            "0.30.0": "78896a704673b0c773b7c78d5f7d5730b16800ec9126cbe2f00edfe7777b3a30",
            "0.31.0": "74be8d19660c1a63472a499dcb87596576fd054ef42c44b2b8abd88269465038",
            "0.32.0": "779e0f5d7e0491d36e65826bd669365e5bd9b865d037b339745e4a13d537cd8d",
            "0.33.0": "651fdeae043fb48d041854987504d0d93ddd72e0074d166f681255b07f9b9ba5",
            "0.34.0": "9f40315341c0e8ab7d844c21ca4751516fe9109c28698ff255927c83df790994",
            "0.35.0": "e5642c8bfd5470d6986d13a2c32c4814b5dded0bc7b07947575f00b5998da28b",
            "0.36.0": "57212b02f81115eeecb54c9800d71defaf989cc082dadc1b6115f9c577512b26",
            "0.37.0": "76ecb153b4a1cca77ed0505c8ed9a08e0c5534edf5593ccf7f0dba5e45656e9d",
            "0.38.0": "796da59ef7aee5784ef7986efbcb05e370d8771fe8b84a02f8549ab8833ba91c",
            "0.39.0": "95cee9c60fe93b30f2cbac64c2db4561e7551627a0dc6cf23c193601b569e694",
            "0.40.0": "6fe7c51f6a209e81a7ecf7871d47223c524f1ef308dc50013f8ef30111103d2e",
            "0.41.0": "e1ed75b27b6c9a6f3dbc4b610dedfad6dfb9e7830ba7fadbfc31d59b32b9f8fd",
            "0.42.0": "b108c144c2096e35ab01ee37ff607eeac602aa624e79b7a23ad072a7a33c531a",
        }[machine["luma"]],
        "candidate": machine["binary_sha256"].lower(),
    }, "paired binary provenance")
    timings = {
        "shell_nav_to_ready_ms": ("shell_nav", "shell_ready"),
        "shell_nav_to_layout_ms": ("shell_nav", "shell_layout"),
        "shell_ready_to_layout_ms": ("shell_ready", "shell_layout"),
        "page_nav_to_complete_ms": ("page_nav", "page_complete"),
    }
    metrics = ("startup_ms", "page_ms", "startup_minus_page_ms", *timings)
    samples = pair["samples"]
    validate_pairs(pair, metrics, count=count)
    for number, row in enumerate(pair["warmup"] + samples):
        if number < 2:
            require(row["pair"] == 0, "relaunch warm-up")
        phases = row["phases_ms"]
        validate_launch(row, True)
        require(row["startup_minus_page_ms"] == round(row["startup_ms"] - row["page_ms"], 1),
                "startup gap")
        for key, (start, end) in timings.items():
            require(row[key] == round(phases[end] - phases[start], 6), "relaunch stage duration")
    for key in metrics:
        wins = {"baseline": [], "candidate": [], "tie": []}
        for a, b in zip(samples[::2], samples[1::2]):
            winner = min((a, b), key=lambda row: row[key])["variant"]
            wins["tie" if a[key] == b[key] else winner].append(a["pair"])
        require(wins == pair["wins"][key], "paired relaunch wins")
    return pair


def check_launch_claims(message, pair):
    intro = message.splitlines()[0]
    for key, label in [("shell_nav_to_layout_ms", "interface"), ("startup_ms", "relaunch")]:
        before, after = (pair["summary"][v][key]["median"] for v in ("baseline", "candidate"))
        require(f"{before:.2f} → {after:.2f} ms" in intro and label in intro.lower(),
                f"{label} timing in release notes")
        if key == "shell_nav_to_layout_ms" and "× faster" in intro:
            require(before > after and f"**{before / after:.2f}× faster**" in intro
                    and len(pair["wins"][key]["candidate"]) >= 9, "paired shell gain")
    wins = len(pair["wins"]["startup_ms"]["candidate"])
    require(f"({wins}/12 wins)" in intro and "0.19.0" in intro and "Windows" in intro,
            "paired comparison baseline and wins")


def check_history(report):
    machine = report["machine"]
    data = report["history_list"]
    require(data["revision"] == machine["revision"] and data["baseline"] == "84a02aa1539e0e8bccd66992aa00d132a447517c"
            and data["pairs"] == 6 and data["warmup_pairs"] == 1, "history source and pairs")
    require((data["visits"], data["sites"], data["batch"], data["search_hits"]) == (400, 20, 32, 134),
            "history workload")
    for engine, host in [("chromium", "windows"), ("webkit", "linux")]:
        section = data["engines"][engine]
        require(section["host"] == host, "history platform")
        validate_pairs(section, ["open_ms", "full_ms", "search_ms", "search_full_ms"])
        for row in section["samples"] + section["warmup"]:
            candidate = row["variant"] == "candidate"
            require(row["last_found"] is True and row["full_rows"] == 400 and row["search_full_rows"] == 134
                    and row["open_rows"] == (32 if candidate else 400)
                    and row["search_rows"] == (32 if candidate else 134)
                    and row["full_clicks"] == row["search_clicks"] == int(candidate), "history page sizes")
            require(row["full_ms"] >= row["open_ms"] and row["search_full_ms"] >= row["search_ms"],
                    "history timing order")
    checkpoint = report["checkpoint"]
    cases = [("unchanged", 8), ("unchanged", 64), ("active_beyond_cap", 96),
             ("pending_recovery", 64), ("selection_changed", 64)]
    require(checkpoint["pairs"] == 20 and checkpoint["warmup_pairs"] == 2
            and checkpoint["unit"] == "ns_per_batch"
            and [(c["name"], c["tabs"]) for c in checkpoint["cases"]] == cases, "checkpoint workload")
    for case in checkpoint["cases"]:
        for variant in ("previous", "current"):
            require(case["iterations"] == 1000 and len(case[variant]) == 20 and
                    all(isinstance(n, int) and n > 0 for n in case[variant]), "checkpoint timings")
    return data["engines"]["chromium"]


def check_history_claims(message, section):
    intro = message.splitlines()[0]
    require("0.20.0" in intro and "Chromium" in intro and "400" in intro and "32" in intro,
            "history comparison scope")
    for key in ("open_ms", "full_ms"):
        before, after = (section["summary"][v][key]["median"] for v in ("baseline", "candidate"))
        require(f"{before:.2f} → {after:.2f} ms" in intro, "history timing in release notes")
        if key == "open_ms" and "× faster" in intro:
            rows = sorted(section["samples"], key=lambda r: (r["pair"], r["variant"]))
            wins = sum(a[key] > b[key] for a, b in zip(rows[::2], rows[1::2]))
            require(wins >= 5 and before > after > 0 and f"**{before / after:.2f}× faster**" in intro,
                    "history first layout gain")


def check_folder_jump(report):
    data = report["folder_jump"]
    require(data["revision"] == report["machine"]["revision"]
            and data["baseline"] == "05a3103977ac6302ac89ba672c11c4678f703883"
            and (data["pairs"], data["warmup_pairs"], data["size"], data["batch"]) == (6, 1, 5000, 80),
            "folder comparison scope")
    for key, host in [("chromium", "windows"), ("webkit", "linux")]:
        engine = data["engines"][key]
        require(engine["host"] == host, "folder platform")
        validate_pairs(engine, ("open_ms", "reach_ms", "rows", "actions"))
        for row in engine["warmup"] + engine["samples"]:
            expected = (5000, 62) if row["variant"] == "baseline" else (40, 1)
            require((row["rows"], row["actions"]) == expected and
                    0 < row["open_ms"] <= row["reach_ms"] < math.inf, "folder reach")
    return data["engines"]["chromium"]


def check_navigation_pair(report):
    data = report["navigation_pair"]
    require(data["binary_sha256"] == report["launch_pair"]["binary_sha256"], "navigation binaries")
    require((data["pairs"], data["warmup_pairs"], data["clicks"], data["poll_ms"],
             data["settle_ms"], data["marker_grace_ms"], data["marker_timeout_ms"]) ==
            (6, 1, 8, 1, 220, 2000, 5000), "navigation workload")
    metrics = ("layout_ms", "visit_ms", "both_ms", "navigation_ms")
    bounds = {"both_ms": "both_lower_ms", "visit_ms": "visit_lower_ms"}
    samples = data["samples"]
    for row in data["warmup"] + samples:
        require(row["shutdown"] == "browser" and len(row["extra_wait_ms"]) == 9
                and all(0 <= t < 2000 for t in row["extra_wait_ms"]), "navigation process")
        for key in metrics:
            times = row[key]
            require(len(times) == 8 and all(0 < t < math.inf for t in times)
                    and row["median_ms"][key] == median(times), "navigation click medians")
        require(all(click <= wall + 1 for click, wall in zip(row["navigation_ms"], row["layout_ms"]))
                and max(row["visit_ms"]) <= data["marker_timeout_ms"], "navigation clock bounds")
        for key, name in bounds.items():
            lower = row[name]
            require(len(lower) == 8 and all(0 <= a <= b for a, b in zip(lower, row[key]))
                    and row["median_interval_ms"][key] ==
                    dict(lower=median(lower), upper=row["median_ms"][key]), "polling interval")
        for both, visit in [("both_ms", "visit_ms"), ("both_lower_ms", "visit_lower_ms")]:
            require(row[both] == list(map(max, row["layout_ms"], row[visit])), "both signals")
    # Classify each pair by the observed upper bound, never by the poll midpoint.
    normalized = [dict(pair=r["pair"], variant=r["variant"], **r["median_ms"]) for r in samples]
    validate_pairs(dict(data, samples=normalized), metrics)
    for variant in ("baseline", "candidate"):
        for key, lower in bounds.items():
            lows = [median(r[lower]) for r in samples if r["variant"] == variant]
            require(data["median_interval_ms"][variant][key] ==
                    dict(lower=median(lows), upper=data["summary"][variant][key]["median"]),
                    "navigation interval summary")
    for key in metrics:
        wins = {"baseline": [], "candidate": [], "tie": []}
        for a, b in zip(normalized[::2], normalized[1::2]):
            winner = min((a, b), key=lambda r: r[key])["variant"]
            wins["tie" if a[key] == b[key] else winner].append(a["pair"])
        require(data["wins"][key] == wins, "navigation wins")


def check_folder_claims(message, engine):
    intro = message.splitlines()[0]
    require(all(label in intro for label in ("0.21.0", "Chromium", "5,000", "62", "Last page")),
            "last bookmark comparison scope")
    before, after = (engine["summary"][v]["reach_ms"]["median"] for v in ("baseline", "candidate"))
    require(f"{before:.2f} → {after:.2f} ms" in intro, "time to last bookmark")
    if "× faster" in intro:
        require(before > after and f"**{before / after:.2f}× faster**" in intro and
                engine["summary"]["baseline"]["reach_ms"]["min"] >
                engine["summary"]["candidate"]["reach_ms"]["max"], "time to last bookmark gain")


def check_history_push(report):
    data = report["history_push"]
    require(data["revision"] == report["machine"]["revision"]
            and data["baseline"] == "a3e34145015eaebf9a426f2825fe2be9e5eef80c"
            and (data["pairs"], data["warmup_pairs"], data["visits_per_batch"], data["history"],
                 data["bookmarks"], data["show_bar"]) == (6, 1, 160, 400, 5000, True),
            "history push comparison")
    for key, host in [("chromium", "windows"), ("webkit", "linux")]:
        engine = data["engines"][key]
        require(engine["host"] == host, "history host")
        validate_pairs(engine, ("history_ms", "visit_ms"))
        sizes = engine["bytes"]
        require(0 < sizes["candidate"]["history_bytes"] < sizes["baseline"]["history_bytes"]
                and sizes["candidate"]["visit_bytes"] - sizes["candidate"]["history_bytes"] ==
                sizes["baseline"]["visit_bytes"] - sizes["baseline"]["history_bytes"] > 0,
                "history packet size and identical tab states")
    return data["engines"]["chromium"]["summary"]


def check_push_claims(message, section):
    intro = message.splitlines()[0]
    require(all(word in intro for word in ("0.22.0", "Chromium", "160", "history", "400")),
            "history update scope")
    for metric in ("history_ms", "visit_ms"):
        before, after = (section[v][metric] for v in ("baseline", "candidate"))
        a, b = before["median"], after["median"]
        require(f"{a:.2f} → {b:.2f} ms" in intro, "history update times")
        if metric == "history_ms" and "× faster" in intro:
            require(before["min"] > after["max"] and f"**{a / b:.2f}× faster**" in intro,
                    "history update gain")


def check_folder_search(report):
    data = report["folder_search"]
    require(data["revision"] == report["machine"]["revision"]
            and data["baseline"] == "7d9939dbe7b3d5575066ed105cf239240f52eed6"
            and (data["pairs"], data["warmup_pairs"], data["size"], data["batch"], data["query"])
            == (6, 1, 5000, 80, "report 4827"), "folder search comparison")
    for key, host in [("chromium", "windows"), ("webkit", "linux")]:
        engine = data["engines"][key]
        require(engine["host"] == host, "folder search platform")
        validate_pairs(engine, ("open_ms", "search_ms", "combined_ms"))
        for row in engine["warmup"] + engine["samples"]:
            inputs = row["input_ms"]
            require(row["result_counts"] == [5000, 1999, 1000, 1000, 1000, 1000, 1000, 222, 22, 3, 1]
                    and len(inputs) == len(data["query"]) and all(0 <= t < math.inf for t in inputs)
                    and math.isclose(sum(inputs), row["search_ms"], rel_tol=1e-12)
                    and row["combined_ms"] == row["open_ms"] + row["search_ms"], "folder input sequence")
    return data["engines"]["chromium"]["summary"]


def check_search_claims(message, section):
    intro = message.splitlines()[0]
    require(all(word in intro for word in ("0.23.0", "Chromium", "5,000", "report 4827", "search")),
            "folder search scope")
    before, after = (section[v]["search_ms"] for v in ("baseline", "candidate"))
    a, b = before["median"], after["median"]
    require(f"{a:.2f} → {b:.2f} ms" in intro, "search timing")
    if "× faster" in intro:
        require(before["min"] > after["max"] and f"**{a / b:.2f}× faster**" in intro,
                "search gain")


def check_tab_updates(report):
    data = report["tab_updates"]
    require(data["revision"] == report["machine"]["revision"]
            and data["baseline"] == "db5851c7aeeca8c528fd617ea243f2bc05c54ae0"
            and (data["pairs"], data["warmup_pairs"], data["updates_per_batch"]) == (6, 1, 18),
            "tab update source and workload")
    for name, host in [("chromium", "windows"), ("webkit", "linux")]:
        engine = data["engines"][name]
        require(engine["host"] == host, "tab update platform")
        for size in (64, 5000):
            scenario = data["scenarios"][str(size)]
            require(scenario == dict(tabs=size, pinned=2, sleeping=0, initial_index=2,
                    update_indices=[3, 2, size - 1] * 3 + [1, size // 2, 2] * 3),
                    "active and background updates")
            section = engine["scenarios"][str(size)]
            validate_pairs(section, ("batch_ms", "bytes"))
            initial, before, after = {64: (9224, 167077, 5824), 5000: (727936, 13103893, 5860)}[size]
            for row in section["warmup"] + section["samples"]:
                require(row["initial_bytes"] == initial and 0 < row["peak_rendered"] <= 128
                        and row["bytes"] == (before if row["variant"] == "baseline" else after),
                        "initial state and update sizes")
    return data["engines"]["chromium"]["scenarios"]


def check_tab_update_claims(message, scenarios):
    intro = message.splitlines()[0]
    require(all(word in intro for word in ("0.24.0", "Chromium", "5,000", "64", "18", "updates")),
            "tab update scope")
    for size in ("64", "5000"):
        section = scenarios[size]["summary"]
        before, after = (section[v]["batch_ms"] for v in ("baseline", "candidate"))
        a, b = before["median"], after["median"]
        require(f"{a:.2f} → {b:.2f} ms" in intro, "tab update time")
        if size == "5000" and "× faster" in intro:
            require(before["min"] > after["max"] and f"**{a / b:.2f}× faster**" in intro,
                    "tab update gain")


def check_bookmark_scope(report):
    data = report["bookmark_scope"]
    require(data["revision"] == report["machine"]["revision"]
            and data["baseline"] == "e8f63bbcc8582ada3aafe048c088586bbb5ed7e9"
            and (data["pairs"], data["warmup_pairs"], data["size"], data["prefix"], data["query"])
            == (6, 1, 5000, "@bookmarks ", "finances"), "address bar search comparison")
    for key, host in [("chromium", "windows"), ("webkit", "linux")]:
        engine = data["engines"][key]
        require(engine["host"] == host, "bookmark search platform")
        validate_pairs(engine, ("search_ms",))
        for row in engine["warmup"] + engine["samples"]:
            inputs = row["input_ms"]
            require(row["result_counts"] == [5000, 11, 9, 6, 4, 4, 2, 1]
                    and len(inputs) == len(data["query"]) and all(0 <= t < math.inf for t in inputs)
                    and math.isclose(sum(inputs), row["search_ms"], rel_tol=1e-12), "filtered result counts")
    return data["engines"]["chromium"]["summary"]


def check_scope_claims(message, section):
    intro = message.splitlines()[0]
    require(all(word in intro for word in ("0.25.0", "Chromium", "5,000", "@bookmarks finances")),
            "address bar search scope")
    before, after = (section[v]["search_ms"] for v in ("baseline", "candidate"))
    a, b = before["median"], after["median"]
    require(f"{a:.2f} → {b:.2f} ms" in intro, "address bar search timing")
    if "× faster" in intro:
        require(before["min"] > after["max"] and f"**{a / b:.2f}× faster**" in intro,
                "address bar search gain")


def check_memory_pair(report, *, idle=False):
    key = "idle_pair" if idle else "memory_pair"
    require("memory" in report and key in report, "missing memory samples")
    data = report[key]
    require(data["sha256"] == report["machine"]["binary_sha256"].lower()
            and data["order"] == [n for i in range(7) for n in (i, 7)]
            and (data["pairs"], data["warmup_pairs"], data["rows_per_tab"]) == (6, 1, 1500)
            and data["offsets_ms"] == [500, 1000, 1500], "memory setting comparison")
    variants = {"normal": "baseline", ("paused" if idle else "reduced"): "candidate"}
    samples = {}
    for group in ("warmup", "samples"):
        samples[group] = []
        for row in report["memory"][group] + data[group]:
            for stage in ("one", "eight", "after"):
                rss = row[stage]["working_set_bytes"]
                require(len(rss) == 3 and all(type(v) is int and v > 0 for v in rss),
                        "working set snapshots")
        for row in data[group]:
            require(row["loads"] == [*range(8), 0] and row["shutdown"] == "browser"
                    and row["visible"] == dict(one=["visible"], eight=["hidden"]*7 + ["visible"],
                                              finish=["visible"]), "live tabs after warm switches")
            for stage in ("one", "eight", "after"):
                obs = row[stage]
                require(all(len(obs[key]) == 3 for key in ("private_bytes", "processes", "elapsed_ms"))
                        and all(type(v) is int and v > 0 for v in obs["private_bytes"])
                        and all(type(v) is int and v > 1 for v in obs["processes"])
                        and all(o <= v <= o + 200 for o, v in zip(data["offsets_ms"], obs["elapsed_ms"])),
                        "process totals and timing")
            times = row["switch_ms"]
            require(len(times) == 14 and all(0 < t < 39000 for t in times)
                    and row["return_ms"] == median(times), "tab switch timings")
            for metric in ("working_set_bytes", "private_bytes"):
                require(row[metric] == median(row["eight"][metric]), "eight-tab totals")
            if idle:
                require(row["wake_ms"] == median(times[::2]), "first selection timing")
            require(row["variant"] in variants, "memory mode")
            samples[group].append(dict(row, variant=variants[row["variant"]]))
    samples["summary"] = {v: data["summary"][k] for k, v in variants.items()}
    metrics = ("private_bytes", "working_set_bytes", "return_ms")
    validate_pairs(samples, metrics + (("wake_ms",) if idle else ()))
    return data["summary"]


def check_memory_pair_claims(message, summary, memory):
    intro = message.splitlines()[0]
    luma, chrome = memory["eight"]
    require(luma < chrome and f"**{100*(1-luma/chrome):.1f}% less private memory**" in intro
            and "Chrome" in intro and "eight tabs" in intro, "eight tab comparison")
    line = message.split("**Settings → Reduce background memory**")[-1]
    require("working sets" in line and "private" in line, "background memory scope")
    for metric, unit in [("working_set_bytes", "MiB"), ("private_bytes", "MiB"), ("return_ms", "ms")]:
        a, b = (summary[key][metric]["median"] / (2**20 if unit == "MiB" else 1)
                for key in ("normal", "reduced"))
        require(f"{a:.2f} → {b:.2f} {unit}" in line, "background memory and latency claims")


def check_startup_launch(report):
    for row in report["traversal"]["warmup"] + report["traversal"]["samples"]:
        reasons = row["not_restored_reasons"]
        require(len(reasons) == 8, "diagnostic count")
        for item, restored in zip(reasons, row["restored"]):
            status = item["status"]
            codes = item["reasons"]
            require(status in ("restored", "unsupported", "null", "empty", "reported", "unavailable")
                    and (status == "restored") == restored
                    and isinstance(codes, list) and len(codes) <= 4
                    and (status == "reported") == bool(codes)
                    and all(re.fullmatch(r"[a-z0-9-]{1,64}", code) for code in codes),
                    "history diagnostics")


def check_tab_cycles(report):
    data = report["tab_cycles"]
    require(data["revision"] == report["machine"]["revision"]
            and data["baseline"] == "6ffb70b267883388d170cbe5874aa018a5f1d6ee"
            and (data["pairs"], data["warmup_pairs"], data["cycles_per_batch"], data["events_per_batch"]) == (6, 1, 8, 16),
            "tab cycle source and workload")
    for name, host in [("chromium", "windows"), ("webkit", "linux")]:
        engine = data["engines"][name]
        require(engine["host"] == host, "tab cycle platform")
        for size in (64, 5000):
            scenario = data["scenarios"][str(size)]
            require(scenario == dict(tabs=size, pinned=2, sleeping=0, initial_index=2,
                    cycles=[[size, size, "url"], [3, 4, "home"], [size // 2, size // 2, "home"],
                            [size, size - 1, "home"], [2, 2, "home"], [size // 2, 3, "home"],
                            [size, size, "url"], [4, size, "home"]]),
                    "active and background closes")
            section = engine["scenarios"][str(size)]
            validate_pairs(section, ("batch_ms", "bytes"))
            initial, before, after = {64: (9224, 147805, 3897), 5000: (727936, 11647161, 3949)}[size]
            for row in section["warmup"] + section["samples"]:
                require(row["initial_bytes"] == initial and 0 < row["peak_rendered"] <= 128
                        and row["bytes"] == (before if row["variant"] == "baseline" else after),
                        "initial state and cycle sizes")
    return data["engines"]["chromium"]["scenarios"]


def check_folder_order(report):
    data = report["folder_order"]
    require(data["revision"] == report["machine"]["revision"]
            and data["baseline"] == "6ffb70b267883388d170cbe5874aa018a5f1d6ee"
            and (data["pairs"], data["warmup_pairs"], data["size"],
                 data["folders"], data["repeats"]) == (6, 1, 5000, 165, 8)
            and data["targets"] == [0, 1, 3, 6, 12, 25, 82, 162, 164],
            "folder picker source and workload")
    for name, host in [("chromium", "windows"), ("webkit", "linux")]:
        engine = data["engines"][name]
        require(engine["host"] == host, "folder picker platform")
        validate_pairs(engine, ("open_ms", "repeat_ms", "confirm_ms", "combined_ms"))
        for row in engine["warmup"] + engine["samples"]:
            opens, confirmations = row["opens_ms"], row["confirmations_ms"]
            require(len(opens) == len(confirmations) == 9
                    and all(math.isfinite(t) and t >= 0 for t in opens + confirmations)
                    and opens[0] == row["open_ms"] and sum(opens[1:]) == row["repeat_ms"]
                    and sum(confirmations) == row["confirm_ms"]
                    and sum(opens) + sum(confirmations) == row["combined_ms"],
                    "folder picker sample")
    return data["engines"]["chromium"]["summary"]


def check_tab_filter(report):
    data = report["tab_filter"]
    require(data["revision"] == report["machine"]["revision"]
            and data["baseline"] == "6ffb70b267883388d170cbe5874aa018a5f1d6ee"
            and (data["pairs"], data["warmup_pairs"], data["size"], data["batch"]) == (6, 1, 5000, 80)
            and (data["mode"], data["query"], data["target_index"]) == ("all", "rome trip", 4987),
            "tab filter source and workload")
    for name, host in [("chromium", "windows"), ("webkit", "linux")]:
        engine = data["engines"][name]
        require(engine["host"] == host, "tab filter platform")
        validate_pairs(engine, ("open_ms", "narrow_ms", "search_ms", "combined_ms"))
        for row in engine["warmup"] + engine["samples"]:
            times = row["input_ms"]
            require(row["result_counts"] == [5000, 1596, 744, 135, 135, 33, 12, 6, 1]
                    and len(times) == 9 and all(math.isfinite(t) and t >= 0 for t in times)
                    and times[0] == row["first_ms"] and sum(times[1:]) == row["narrow_ms"]
                    and sum(times) == row["search_ms"]
                    and row["open_ms"] + row["search_ms"] == row["combined_ms"],
                    "tab filter sample")
    return data["engines"]["chromium"]["summary"]

def check_tab_moves(report):
    data = report["tab_moves"]
    require(data["revision"] == report["machine"]["revision"]
            and data["baseline"] == "6ffb70b267883388d170cbe5874aa018a5f1d6ee"
            and (data["pairs"], data["warmup_pairs"], data["moves_per_batch"]) == (6, 1, 16),
            "tab move source and workload")
    for name, host in [("chromium", "windows"), ("webkit", "linux")]:
        engine = data["engines"][name]
        require(engine["host"] == host, "tab move platform")
        for size in (64, 5000):
            scenario = data["scenarios"][str(size)]
            require(scenario == dict(tabs=size, pinned=2, sleeping=0, initial_index=2,
                    moves=[[2, 3], [3, 4], [4, 3], [0, 1], [6, 2], [5, 9], [4, 8], [8, 5],
                           [size - 1, size - 2], [size // 2, size // 2 + 4], [5, size - 1],
                           [size - 1, size - 2], [size - 5, size - 1], [size // 2 - 2, 4],
                           [size - 2, 3], [size - 2, 4]]),
                    "active and background moves")
            section = engine["scenarios"][str(size)]
            validate_pairs(section, ("batch_ms", "bytes"))
            initial, before, after = {64: (9224, 147592, 3124), 5000: (727936, 11646984, 3148)}[size]
            for row in section["warmup"] + section["samples"]:
                require(row["initial_bytes"] == initial and 0 < row["peak_rendered"] <= 128
                        and row["bytes"] == (before if row["variant"] == "baseline" else after),
                        "initial state and move sizes")
    return data["engines"]["chromium"]["scenarios"]


def check_tab_move_claims(message, scenarios):
    intro = message.splitlines()[0]
    require(all(word in intro for word in ("0.27.0", "Chromium", "5,000", "64", "16", "moves")),
            "tab move scope")
    for size in ("64", "5000"):
        section = scenarios[size]["summary"]
        before, after = (section[v]["batch_ms"] for v in ("baseline", "candidate"))
        a, b = before["median"], after["median"]
        require(f"{a:.2f} → {b:.2f} ms" in intro, "tab move time")
        if size == "5000" and "× faster" in intro:
            require(before["min"] > after["max"] and f"**{a / b:.2f}× faster**" in intro,
                    "tab move gain")


def check_star_lookup(report):
    require("star_lookup" in report, "missing bookmark lookup measurements")
    data = report["star_lookup"]
    require(data["revision"] == report["machine"]["revision"]
            and data["baseline"] == "ac993ab2da055646686b882bfc02ac2d0d5287a3"
            and (data["pairs"], data["warmup_pairs"], data["tabs"], data["initial_index"],
                 data["switches_per_batch"], data["bookmarks"]) == (6, 1, 8, 0, 24, [20, 5000])
            and data["selection_indices"] == [1, 2, 3, 4, 5, 6, 7, 0, 3, 6, 1, 4, 7, 2, 5, 0, 5, 4, 7, 0, 3, 6, 1, 2],
            "bookmark lookup source and workload")
    for name, host in [("chromium", "windows"), ("webkit", "linux")]:
        engine = data["engines"][name]
        require(engine["host"] == host, "bookmark lookup platform")
        for size in ("20", "5000"):
            section = engine["scenarios"][size]
            validate_pairs(section, ("selection_ms", "total_ms"))
            for row in section["warmup"] + section["samples"]:
                require(0 <= row["first_ms"] < row["total_ms"] and row["selection_ms"] > 0
                        and math.isclose(row["first_ms"] + row["selection_ms"], row["total_ms"]),
                        "bookmark lookup layout and selection time")
            for variant in ("baseline", "candidate"):
                times = [r["first_ms"] for r in section["samples"] if r["variant"] == variant]
                require(section["summary"][variant]["first_ms"] ==
                        dict(median=median(times), min=min(times), max=max(times)), "first layout summary")
    return data["engines"]["chromium"]["scenarios"]


def check_visit_claims(message, scenarios):
    intro = message.splitlines()[0]
    require(all(word in intro for word in ("5,000 bookmarks", "20 bookmarks", "eight history updates",
                                          "after the first save", "full rewrite")), "history update scope")
    for size in ("5000", "20"):
        section = scenarios[size]["summary"]
        before, after = (section[v]["subsequent_ms"] for v in ("baseline", "candidate"))
        a, b = before["median"], after["median"]
        require(f"{a:.2f} → {b:.2f} ms" in intro, "history update time")
        if size == "5000":
            require(before["min"] > after["max"] and a / b > 1.05
                    and f"**{a / b:.2f}× faster**" in intro, "history update gain")


def check_visit_saves(report):
    require("visit_saves" in report, "missing history write measurements")
    data = report["visit_saves"]
    require((data["pairs"], data["warmup_pairs"], data["history"], data["pins"],
             data["show_bar"], data["subsequent_visits"]) == (6, 1, 400, 8, True, 8)
            and data["visit_ids"] == [400, 401, 42, 402, 400, 403, 404, 97, 405],
            "visit save fixture and timing scope")
    for size in (20, 5000):
        section = data["scenarios"][str(size)]
        require(section["bookmarks"] == size, "visit library size")
        validate_pairs(section, ("first_ms", "subsequent_ms", "batch_ms"))
        for row in section["warmup"] + section["samples"]:
            times = row["next_ms"]
            require(len(times) == 8 and all(math.isfinite(t) and t > 0 for t in times)
                    and math.isfinite(row["first_ms"]) and row["first_ms"] > 0
                    and math.isclose(sum(times), row["subsequent_ms"])
                    and math.isclose(row["first_ms"] + row["subsequent_ms"], row["batch_ms"]),
                    "total visit save time")
    return data["scenarios"]


def check_tab_opening(memory):
    for row in memory["warmup"] + memory["samples"]:
        offsets, steps = row["tab_layout_ms"], row["tab_step_ms"]
        total = row["one_to_eight_ms"]
        require(len(offsets) == len(steps) == 7 and all(math.isfinite(x) and x > 0 for x in steps)
                and all(math.isclose(sum(steps[:i]), t, abs_tol=1e-6) for i, t in enumerate(offsets, 1))
                and math.isclose(total, offsets[-1]) and 0 < total < 39000,
                "seven consecutive tab openings through layout")
        if row["browser"] == "luma":
            native = row.get("native_tab_phases_ms", [])
            require(len(native) == 7, "timings for seven new WebView2 controllers")
            prior = 0
            for tab in native:
                require(prior < tab["request"] < tab["controller"] <= tab["navigate"] < tab["complete"]
                        and math.isfinite(tab["complete"]), "controller and navigation timing order")
                prior = tab["complete"]
        else:
            require("native_tab_phases_ms" not in row, "unexpected engine timings for Chrome")
    for name in ("luma", "chrome"):
        times = [s["one_to_eight_ms"] for s in memory["samples"] if s["browser"] == name]
        require(memory["summary"][name]["one_to_eight_ms"] ==
                dict(median=median(times), min=min(times), max=max(times)), "tab opening summary")
    return paired(memory["samples"], 6, "one_to_eight_ms")


def check_tab_scope(report):
    data = report["tab_scope"]
    require(data["revision"] == report["machine"]["revision"]
            and data["baseline"] == "6eba1295f77ef27bc9a2b5fc484cfc9a3260ac42"
            and (data["pairs"], data["warmup_pairs"], data["sizes"], data["prefix"]) == (6, 1, [64, 5000], "@tabs ")
            and data["keys"] == [*"finances", "Backspace", "Backspace", *"ial"],
            "tab search source and input sequence")
    for name, host in [("chromium", "windows"), ("webkit", "linux")]:
        engine = data["engines"][name]
        require(engine["host"] == host, "tab search platform")
        for size in ("64", "5000"):
            section = engine["scenarios"][size]
            validate_pairs(section, ("search_ms",))
            for row in section["warmup"] + section["samples"]:
                times = row["input_ms"]
                require(row["result_counts"] ==
                        [12, 11, 9, 7, 5, 5, 2, 1, 2, 5, 2, 1, 1], "tab search results")
                require(len(times) == 13 and all(math.isfinite(t) and t >= 0 for t in times)
                        and row["search_ms"] > 0 and math.isclose(sum(times), row["search_ms"]),
                        "tab search event timings")
    return data["engines"]["chromium"]["scenarios"]


def check_tab_scope_claims(message, scenarios):
    intro = message.splitlines()[0]
    require(all(word in intro for word in ("0.29.0", "Chromium", "5,000", "64", "@tabs", "13")),
            "tab search scope")
    for size in ("5000", "64"):
        section = scenarios[size]["summary"]
        before, after = (section[v]["search_ms"] for v in ("baseline", "candidate"))
        a, b = before["median"], after["median"]
        require(f"{a:.2f} → {b:.2f} ms" in intro, "tab search time")
        if size == "5000" and "× faster" in intro:
            require(before["min"] > after["max"] and a / b > 1.05
                    and f"**{a / b:.2f}× faster**" in intro, "tab search gain")


def check_recent_filter(report):
    require("recent_filter" in report, "missing closed tab filter measurements")
    data = report["recent_filter"]
    require(data["revision"] == report["machine"]["revision"]
            and data["baseline"] == "89d355debbb5b1e31622f54b3f9f548d300eb855"
            and (data["size"], data["pairs"], data["warmup_pairs"], data["query"]) == (30, 6, 1, "release-2026"),
            "closed tab filter input and revisions")
    for name, host in [("chromium", "windows"), ("webkit", "linux")]:
        engine = data["engines"][name]
        require(engine["host"] == host, "closed tab filter platform")
        for size, low, high in (("ordinary", 39, 56), ("long", 1309, 1326)):
            section = engine["scenarios"][size]
            require(section["prefix_counts"] == [23, 23, 14, 10, 10, 10, 10, 6, 6, 6, 6, 1],
                    "closed tab filter matches")
            lengths = section["url_bytes"]
            require(len(lengths) == 30 and (min(lengths), max(lengths)) == (low, high),
                    "closed tab address lengths")
            # WebKit rounds individual events. All twelve in a half can round to zero.
            # Still require a positive full cycle and recompute every sum below.
            validate_pairs(section, ("type_ms", "erase_ms", "combined_ms"),
                           rounded=("type_ms", "erase_ms") if name == "webkit" else ())
            for row in section["warmup"] + section["samples"]:
                times = row["input_ms"]
                require(len(times) == 24 and all(math.isfinite(t) and t >= 0 for t in times)
                        and math.isclose(sum(times[:12]), row["type_ms"])
                        and math.isclose(sum(times[12:]), row["erase_ms"])
                        and math.isclose(sum(times), row["combined_ms"]), "closed tab event times")


def check_omnibox_current(report):
    require("omnibox" in report, "missing address suggestions")
    data = report["omnibox"]
    require(data["revision"] == report["machine"]["revision"]
            and data["baseline"] == "89d355debbb5b1e31622f54b3f9f548d300eb855"
            and (data["bookmarks"], data["history"], data["pairs"], data["warmup_pairs"],
                 data["inputs_per_case"]) == (5000, 400, 6, 1, 9), "address suggestion workload")
    require(data["queries"] == dict(early="Reading 1", late="Visit 399", absent="NoMatch42")
            and data["expected_counts"] == dict(early=[6]*9, late=[6]*8+[1], absent=[6, 6]+[0]*7),
            "address results")
    for name, host in [("chromium", "windows"), ("webkit", "linux")]:
        engine = data["engines"][name]
        require(engine["host"] == host, "suggestion platform")
        validate_pairs(engine, ("early_ms", "late_ms", "absent_ms", "total_ms"))
        for row in engine["warmup"] + engine["samples"]:
            elapsed = 0
            for key in ("early", "late", "absent"):
                times = row["inputs_ms"][key]
                require(len(times) == 9 and all(math.isfinite(t) and t >= 0 for t in times)
                        and math.isclose(sum(times), row[key + "_ms"]), "keyboard input timings")
                elapsed += sum(times)
            require(math.isclose(elapsed, row["total_ms"]), "suggestion batch time")


def check_group_switch(report):
    data = report["group_switch"]
    require(data["revision"] == report["machine"]["revision"]
            and (data["pairs"], data["warmup_pairs"], data["tabs"], data["groups"], data["group_size"],
                 data["initial_index"], data["switches_per_batch"]) == (6, 1, 1000, 10, 100, 0, 24),
            "tab group workload")
    require(data["selection_indices"] == [1, 2, 3, 4, 25, 26, 27, 50, 49, 48, 85, 86, 99, 98, 97,
                                          74, 75, 54, 53, 52, 29, 13, 1, 0], "tab group selections")
    for name, host in [("chromium", "windows"), ("webkit", "linux")]:
        engine = data["engines"][name]
        require(engine["host"] == host and len(engine["warmup"]) == 2 and len(engine["samples"]) == 12,
                "group switch host and sample count")
        rows = engine["warmup"] + engine["samples"]
        require(len({row["packet_bytes"] for row in rows}) == 1 and rows[0]["packet_bytes"] > 0,
                "same selection packets")
        for i, row in enumerate(rows):
            pair = i // 2
            expanded = (i + pair) % 2
            require(row["pair"] == pair and row["variant"] == ("expanded" if expanded else "collapsed")
                    and row["projected_tabs"] == (1000 if expanded else 109)
                    and math.isfinite(row["selection_ms"]) and row["selection_ms"] > 0,
                    "group state, order and timing")
        for variant in ("expanded", "collapsed"):
            values = [r["selection_ms"] for r in engine["samples"] if r["variant"] == variant]
            require(engine["summary"][variant]["selection_ms"] ==
                    dict(median=median(values), min=min(values), max=max(values)), "group switch summary")


def check_cache_trial(report):
    data = report["cache_trial"]
    require(data["sha256"] == report["machine"]["binary_sha256"].lower()
            and data["development_flag"] == "BackForwardCache" and data["pairs"] == 6,
            "isolated cache trial executable and scope")
    check_traversal(data, ("default", "experimental"))
    require(all(row["shutdown"] == "browser" for row in data["samples"] + data["warmup"]),
            "cache trial shutdown")


def check_group_claims(message, report):
    intro = message.splitlines()[0]
    summary = report["group_switch"]["engines"]["chromium"]["summary"]
    before, after = [summary[k]["selection_ms"] for k in ("expanded", "collapsed")]
    a, b = before["median"], after["median"]
    require(all(s in intro for s in ("in Luma", "9 of 10 groups", "1,000 simulated tabs",
                                      "24 switches", "in Chromium", f"{a:.2f} → {b:.2f} ms")),
            "group comparison and scope")
    if "× faster" in intro:
        require(before["min"] > after["max"] and a / b > 1.05
                and f"**{a / b:.2f}× faster**" in intro, "group switching gain")


def check_backup_buffer(report):
    scenarios = check_visit_saves(report)
    data = report["visit_saves"]
    require(data["reference"] == "contiguous writes and full backup reads"
            and data["candidate"] == "split writes and bounded backup reads",
            "recovery benchmark methods")
    for size, length in (("20", 3183), ("5000", 617545)):
        require(scenarios[size]["recovery_bytes"] == length
                and scenarios[size]["verify_buffer_bytes"] == min(length, 65536),
                "history-free fixture and recovery buffer sizes")


def check_typed_tabs(report):
    from runpy import run_path
    validate = run_path(str(Path(__file__).with_name("typed_report.py")))["validate"]
    try:
        machine = report["machine"]
        digest = machine["binary_sha256"]
        if tuple(map(int, machine["luma"].split("."))) >= (0, 34, 0):
            validate(report["pasted_tabs"], digest, paste=True)
            return validate(report["typed_tabs"], digest, paste=False)
        return validate(report["typed_tabs"], digest)
    except (ValueError, KeyError) as exc:
        raise SystemExit(f"Invalid typing results: {exc}") from exc


def check_typing_claims(message, timing):
    cold, warm = timing["cold"], timing["warm"]
    a, b = cold["enter_to_ready_ms"], warm["enter_to_ready_ms"]
    ratio = a["median"] / b["median"]
    intro = message.splitlines()[0]
    require(all(s in intro for s in ("in Luma on Windows", "After Enter", "local pages", "300 ms typing pause",
                                      f"{a['median']:.2f} → {b['median']:.2f} ms")), "typed tab timing scope")
    if "× faster" in intro:
        require(a["min"] > b["max"] and ratio >= 1.05 and f"**{ratio:.2f}× faster**" in intro,
                "typed tab speedup")
    delta = (warm["draft_growth_bytes"]["median"] - cold["draft_growth_bytes"]["median"]) / 1048576
    direction = "more" if delta >= 0 else "less"
    require(f"{abs(delta):.2f} MiB {direction} private memory" in message and "off by default" in message,
            "draft memory scope")


def check_recovery_plan(report):
    tests = report["checkpoints"]
    require(tests["pairs"] == 20 and tests["warmup_pairs"] == 2 and tests["unit"] == "ns_per_batch"
            and tests["limit"] == 64 and tests["previous"] == "scan every eligible tab"
            and tests["current"] == "stop once full and active included",
            "recovery planning method")
    rows = tests["cases"]
    expected = [("unchanged", 8, 7), ("unchanged", 64, 63), ("active_beyond_cap", 96, 95),
                ("pending_recovery", 64, 63), ("selection_changed", 64, 63),
                ("first", 1000, 0), ("first", 5000, 0), ("middle", 5000, 2499),
                ("last", 5000, 4999), ("omitted", 5000, None)]
    require([(row["name"], row["tabs"], row["selected"]) for row in rows] == expected,
            "recovery cases and active positions")
    for row in rows:
        require(row["iterations"] == 1000 and all(len(row[key]) == 20 and
                all(type(value) is int and 0 < value < 2**62 for value in row[key])
                for key in ("previous", "current")), "recovery paired batches")


def check_address_updates(report):
    data = report["address_updates"]
    require(data["revision"] == report["machine"]["revision"]
            and data["baseline"] == "workspace (full state)"
            and (data["pairs"], data["warmup_pairs"], data["updates_per_batch"]) == (6, 1, 12),
            "address submission workload")
    sizes = {8: (1187, 14948, 3944), 64: (8797, 106268, 3980),
             1000: (138794, 1666232, 4016), 5000: (706793, 8482220, 4052)}
    for engine, host in [("chromium", "windows"), ("webkit", "linux")]:
        browser = data["engines"][engine]
        hashes = browser["html_sha256"]
        require(browser["host"] == host and hashes["candidate"] == hashes["baseline"],
                "compare both messages in the same shell")
        for count, (initial, before, after) in sizes.items():
            require(data["scenarios"][str(count)] == dict(tabs=count, changes=12), "tab count")
            case = browser["scenarios"][str(count)]
            validate_pairs(case, ("batch_ms", "bytes"))
            for row in case["warmup"] + case["samples"]:
                require(row["initial_bytes"] == initial and
                        row["bytes"] == (before if row["variant"] == "baseline" else after),
                        "address message sizes")
    return data["engines"]["chromium"]["scenarios"]


def check_address_claims(message, scenarios):
    intro = message.splitlines()[0]
    require(all(word in intro for word in ("Chromium", "5,000 simulated tabs", "12 address changes",
                                            "8 tabs", "interface")), "address update scope")
    for size in ("8", "5000"):
        stats = scenarios[size]["summary"]
        before, after = (stats[key]["batch_ms"] for key in ("baseline", "candidate"))
        a, b = before["median"], after["median"]
        require(f"{a:.2f} → {b:.2f} ms" in intro, "address timing")
        if size == "5000" and "× faster" in intro:
            require(before["min"] > after["max"] and f"**{a / b:.2f}× faster**" in intro,
                    "address update speedup")


def check_request_traces(report):
    require(all(key in report for key in ("samples", "relaunch", "memory")), "missing request traces")
    for sample in report["samples"] + report["relaunch"]:
        before, after = sample["first_get_ms"], sample["first_get_to_page_ms"]
        require(all(type(v) in (int, float) and math.isfinite(v) for v in (before, after))
                and before > 0 and after >= 0 and abs(before + after - sample["page_ms"]) <= 0.050001,
                "launch request timing")
    memory = report["memory"]
    for sample in memory["warmup"] + memory["samples"]:
        trace = sample["tab_trace"]
        require(len(sample["tab_layout_ms"]) == len(sample["tab_step_ms"]) == 7
                and all(len(trace[key]) == 7 for key in ("get_ms", "before_get_ms", "after_get_ms", "visibility"))
                and all(s in ("visible", "hidden") for s in trace["visibility"]), "tab request trace")
        for i, total in enumerate(sample["tab_layout_ms"]):
            at, before, after = (trace[k][i] for k in ("get_ms", "before_get_ms", "after_get_ms"))
            require(all(type(v) in (int, float) and math.isfinite(v) and v > 0 for v in (at, before, after))
                    and math.isclose(at + after, total, abs_tol=1e-6)
                    and math.isclose(before + after, sample["tab_step_ms"][i], abs_tol=1e-6),
                    "tab request timing")


def check_tab_batches(report):
    # Each tuple gives UTF-8 sizes of the initial state, twelve snapshots and twelve compact messages.
    windows = {8: (1216, 14590, 546), 64: (8828, 105934, 546),
               1000: (138827, 1665922, 546), 5000: (706828, 8481934, 546)}
    folders = {8: (1216, 98815, 15184), 64: (8830, 190996, 15382),
               1000: (138833, 1753984, 15820), 5000: (706834, 8569996, 15832)}
    for key, sizes in (("window_mode", windows), ("folder_batch", folders)):
        data = report[key]
        hosts = {"chromium": "windows"}
        extra = {}
        if key == "folder_batch":
            hosts["webkit"] = "linux"
            extra["folder_size"] = 8
        require(data["revision"] == report["machine"]["revision"]
                and (data["pairs"], data["warmup_pairs"], data["updates_per_batch"]) == (6, 1, 12)
                and set(data["engines"]) == set(hosts), "tab batch workload")
        for name, host in hosts.items():
            engine = data["engines"][name]
            hashes = engine["html_sha256"]
            require(engine["host"] == host and hashes["candidate"] == hashes["baseline"]
                    and re.fullmatch(r"[0-9a-f]{64}", hashes["candidate"]), "shell identity")
            for count, (initial, before, after) in sizes.items():
                require(data["scenarios"][str(count)] == dict(tabs=count, changes=12, **extra),
                        "tab batch counts")
                case = engine["scenarios"][str(count)]
                validate_pairs(case, ("batch_ms", "bytes"))
                for row in case["warmup"] + case["samples"]:
                    require(row["initial_bytes"] == initial
                            and row["bytes"] == (before if row["variant"] == "baseline" else after),
                            "tab message sizes")


def check_scope_edits(report):
    data = report["scope_edits"]
    query = "finishes"
    require(data["baseline"] == "6cd0fdaf200e712814ccf2c17ff3d5769af9c327"
            and data["revision"] == report["machine"]["revision"]
            and data["sizes"] == dict(bookmarks=5000, history=400)
            and data["query"] == query and data["keys"] == [*query] + ["Backspace"] * 8
            and (data["pairs"], data["warmup_pairs"]) == (6, 1), "search editing fixture")
    for name, host in [("chromium", "windows"), ("webkit", "linux")]:
        engine = data["engines"][name]
        digests = engine["html_sha256"]
        require(engine["host"] == host and digests["candidate"] != digests["baseline"]
                and all(re.fullmatch(r"[0-9a-f]{64}", h) for h in digests.values()), "search shells")
        for scope, size in data["sizes"].items():
            case = engine["scenarios"][scope]
            counts = [size, size, 11, 9, 5, 4, 4, 2, 1]
            for row in case["warmup"] + case["samples"]:
                times = row["input_ms"]
                require(len(times) == 16 and all(math.isfinite(t) and t >= 0 for t in times)
                        and row["result_counts"] == counts[1:] + counts[-2::-1]
                        and math.isclose(sum(times[:8]), row["type_ms"])
                        and math.isclose(sum(times[8:]), row["erase_ms"])
                        and math.isclose(sum(times), row["combined_ms"]), "search edits")
            validate_pairs(case, ("type_ms", "erase_ms", "combined_ms"),
                           rounded=("type_ms", "erase_ms") if name == "webkit" else ())
    return data["engines"]["chromium"]["scenarios"]["bookmarks"]


def check_edit_claim(message, case):
    intro = message.splitlines()[0]
    a, b = (case["summary"][k]["combined_ms"] for k in ("baseline", "candidate"))
    old, new = a["median"], b["median"]
    require(all(word in intro for word in ("5,000 bookmarks", "Chromium", "0.33.0",
            f"{old:.2f} → {new:.2f} ms", "typing", "erasing")), "search scope")
    if "× faster" in intro:
        require(a["min"] > b["max"] and f"**{old / new:.2f}× faster**" in intro, "search ratio")


def check_next_view(report):
    from runpy import run_path
    validate = run_path(str(Path(__file__).resolve().parents[1] / "bench" / "next_view.py"))["validate"]
    try:
        return validate(report.get("next_view"), report["machine"]["binary_sha256"])
    except ValueError as error:
        raise SystemExit(str(error)) from error


def check_next_claim(message, summary, wins):
    intro = message.splitlines()[0]
    off, on = (summary[v] for v in ("normal", "next_view"))
    a, b = (v["one_to_eight_ms"] for v in (off, on))
    before, after = a["median"], b["median"]
    delta = (on["eight_private_bytes"]["median"] - off["eight_private_bytes"]["median"]) / 2**20
    require(all(s in intro for s in ("Windows", "seven more tabs", "Keep a new tab ready",
            f"{before:.2f} → {after:.2f} ms", f"{delta:+.2f} MiB", "off by default", "private memory")),
            "next view speed and memory disclosure")
    if "× faster" in intro:
        step_off, step_on = (v["tab_step_ms"] for v in (off, on))
        x, y = step_off["median"], step_on["median"]
        require(len(wins) == 6 and step_off["min"] > step_on["max"]
                and f"Median time per tab fell from {x:.2f} to {y:.2f} ms" in intro
                and f"**{x / y:.2f}× faster**" in intro, "next view time per tab")


def check_wake(report):
    data = report.get("tab_wake")
    require(isinstance(data, dict) and data["revision"] == report["machine"]["revision"]
            and set(data["engines"]) == {"chromium", "webkit"}
            and (data["pairs"], data["warmup_pairs"], data["updates_per_batch"]) == (6, 1, 6)
            and data["baseline"] == "workspace (full state)" and data["candidate"] == "workspace",
            "wake workload")
    sizes = {8: (1269, 7614, 1864),
             64: (9161, 54966, 1873),
             1000: (142937, 857622, 1882),
             5000: (722937, 4337622, 1891)}
    for name, host in [("chromium", "windows"), ("webkit", "linux")]:
        engine = data["engines"][name]
        hashes = engine["html_sha256"]
        require(engine["host"] == host and hashes["candidate"] == hashes["baseline"]
                and hashes["candidate"] == report["scope_edits"]["engines"][name]["html_sha256"]["candidate"]
                and re.fullmatch(r"[0-9a-f]{64}", hashes["candidate"]), "wake shell identity")
        for n, (initial, before, after) in sizes.items():
            require(data["scenarios"][str(n)] == dict(tabs=n, pinned=2, initial_index=0,
                    wake_indices=[n - 1, 1, n // 2, 2, n - 2, 3]), "selected tab order")
            case = engine["scenarios"][str(n)]
            validate_pairs(case, ("batch_ms", "bytes"))
            for row in case["samples"] + case["warmup"]:
                require(type(row["batch_ms"]) in (float, int) and 0 < row["batch_ms"] < math.inf,
                        "wake timing")
                require(row["initial_bytes"] == initial
                        and row["bytes"] == (before if row["variant"] == "baseline" else after),
                        "wake message sizes")


def check_resident(data):
    # check_memory already verified the sampling times, process counts, commit
    # totals and visibility. These counters come from the same process reads.
    method = data.get("method")
    require(isinstance(method, str) and "K32GetProcessMemoryInfo EX2" in method, "private RAM source")
    samples = []
    for sample in data["warmup"] + data["samples"]:
        row = dict(browser=sample["browser"], pair=sample["pair"])
        for stage in ("one", "eight", "after"):
            private = sample[stage].get("private_working_set_bytes")
            total = sample[stage].get("working_set_bytes")
            require(isinstance(private, list) and isinstance(total, list)
                    and len(private) == len(total) == 3
                    and all(type(p) is int and type(t) is int and 0 < p <= t
                            for p, t in zip(private, total)), f"{stage} private RAM samples")
            row[stage] = median(private) / 2**20
        samples.append(row)

        phases = sample.get("page_phases_ms")
        require(isinstance(phases, list) and len(phases) == 7, "seven page timings")
        # Compare elapsed durations only. Each page has its own time origin.
        for page, elapsed in zip(phases, sample["tab_trace"]["after_get_ms"]):
            require(isinstance(page, dict)
                    and page.keys() == {"response_end", "load_start", "dom_start", "layout"}
                    and all(type(t) in (int, float) and 0 < t < 39000 for t in page.values())
                    and page["response_end"] <= page["load_start"] <= page["dom_start"] < page["layout"]
                    and page["layout"] - page["response_end"] <= elapsed + 1, "page timing order and duration")
    return {stage: paired(samples[2:], 6, stage) for stage in ("one", "eight", "after")}


def check_resident_intro(message, memory, populated):
    intro = message.splitlines()[0].replace("**", "")
    luma, chrome = memory["eight"]
    figures = re.findall(r"\b(?:Luma|Chrome)\b|(?<![.\d+-])\d+\.\d{2} MiB\b", intro)
    require("eight tabs" in intro.lower() and "private ram" in intro.lower()
            and figures[-4:] == ["Luma", f"{luma:.2f} MiB", "Chrome", f"{chrome:.2f} MiB"],
            "eight-tab private RAM comparison")
    if "%" in intro:
        require(luma < chrome and intro.count("%") == 1
                and f"**{100*(1-luma/chrome):.1f}% less private RAM**" in message.splitlines()[0],
                "eight-tab RAM reduction")
    if "×" in intro:
        metric = "shell_ready_to_layout_ms"
        a, b = (populated["summary"][v][metric]["median"] for v in ("baseline", "candidate"))
        require(a > b > 0 and a / b >= 1.05 and populated["wins"][metric]["candidate"] == list(range(1, 7))
                and "5,000 bookmarks" in intro and "0.35.0" in intro and "layout" in intro.lower()
                and intro.count("×") == 1 and f"**{a / b:.2f}× faster**" in message.splitlines()[0]
                and f"{a:.2f} → {b:.2f} ms" in intro, "populated interface layout gain")


def check_history_refresh(report):
    from hashlib import sha256

    data = report.get("history_refresh")
    require(isinstance(data, dict) and data.get("revision") == report["machine"]["revision"]
            and re.fullmatch(r"[0-9a-f]{40}", data["revision"]) and data["revision"] != data.get("baseline")
            and data.get("baseline") == "841fd1a277012504085837ba5049400ae47b9d88"
            and data.get("candidate") == "workspace", "grouped history revisions")
    workload = dict(visits=400, sites=20, updates=1, pairs=6, warmup_pairs=1)
    require(all(type(data.get(k)) is int and data[k] == v for k, v in workload.items())
            and data["viewport"] == dict(width=1280, height=900)
            and set(data["engines"]) == {"chromium", "webkit"}, "grouped history workload")
    require("One historyPush with Group by site in its default order." in data.get("metric", "")
            and "forced layout and focused link readback" in data["metric"]
            and "native work, storage, IPC, asynchronous events, paint" in data.get("excludes", ""),
            "grouped history timing scope")
    fixture = ROOT / "bench" / "history_refresh.py"
    require(data.get("fixture_sha256") == sha256(fixture.read_bytes()).hexdigest()
            and data.get("payload_sha256") == "cf7409f50e952a80503b886e7409bc9f13640ba21a8abb75fdf72f5917207626",
            "grouped history fixture and payload")
    baseline = {
        "chromium": "8507665f8b05b13840ab83938f5643ef838112ef44fe18b25695f906147d87a0",
        "webkit": "e80f55ed617ee326882c1a1f33b2f88f5ecc279e8f0d420df3f4b39433f4daaa",
    }
    for name, host in (("chromium", "windows"), ("webkit", "linux")):
        engine = data["engines"][name]
        hashes = engine["html_sha256"]
        require(engine["host"] == host and hashes["baseline"] == baseline[name]
                and re.fullmatch(r"[0-9a-f]{64}", hashes["candidate"])
                and hashes["candidate"] != baseline[name], "grouped history shells")
        for key in ("scope_edits", "tab_wake"):
            other = report[key]["engines"][name]
            require(data["playwright"] == report[key]["playwright"]
                    and engine["version"] == other["version"]
                    and hashes["candidate"] == other["html_sha256"]["candidate"],
                    "grouped history candidate and engine")
        for row in engine["warmup"] + engine["samples"]:
            require(type(row["pair"]) is int and row["focused"] is True
                    and (row["visits"], row["sites"]) == (400, 20)
                    and type(row["refresh_ms"]) in (int, float) and 0 < row["refresh_ms"] < math.inf,
                    "grouped history timing, coverage and focus")
        validate_pairs(engine, ("refresh_ms",))
        wins = dict(baseline=[], candidate=[], ties=[])
        rows = engine["samples"]
        for a, b in zip(rows[::2], rows[1::2]):
            winner = min((a, b), key=lambda row: row["refresh_ms"])["variant"]
            wins["ties" if a["refresh_ms"] == b["refresh_ms"] else winner].append(a["pair"])
        require(engine["wins"] == dict(refresh_ms=wins)
                and all(type(i) is int for ids in engine["wins"]["refresh_ms"].values() for i in ids),
                "grouped history paired wins")
    return data["engines"]["chromium"]


def check_history_refresh_claim(message, engine):
    before, after = (engine["summary"][key]["refresh_ms"]["median"] for key in ("baseline", "candidate"))
    scope = f" With 400 pages across 20 expanded sites, adding a visit went from {before:.2f} to {after:.2f} ms in my Chromium test."
    allowed = ["I compared grouped history updates with Luma 0.36.0." + scope]
    if engine["wins"]["refresh_ms"]["candidate"] == list(range(1, 7)) and before / after >= 1.05:
        allowed.append(f"I made grouped history updates **{before / after:.2f}× faster** than in Luma 0.36.0." + scope)
    require(message.partition("\n\n")[0] in allowed, "grouped history claim and scope")


def check_prepared_windows(report, *, spare_renderer=True):
    from hashlib import sha256
    from itertools import permutations
    from runpy import run_path

    trial = report["prepared_windows11"]
    names = ("default", "prepared", "chrome")
    page = (ROOT / "bench" / "memory.html").read_text(encoding="utf-8")
    require(trial["sha256"]["luma"] == report["machine"]["binary_sha256"].lower()
            and re.fullmatch("[0-9a-f]{64}", trial["sha256"]["chrome"])
            and trial["workload"] == sha256(page.encode()).hexdigest()
            and trial["spare_renderer"] is spare_renderer, "prepared browser binaries and workload")
    samples = trial["warmup"] + trial["samples"]
    orders = list(permutations(names)) * 3
    require([(s["round"], s["browser"]) for s in trial["warmup"]] == [(0, b) for b in names] * 3
            and [(s["round"], s["browser"]) for s in trial["samples"]] ==
            [(i, b) for i, order in enumerate(orders, 1) for b in order],
            "three blocks with warm-ups and all six prepared browser orders")
    check_request_traces(dict(samples=[], relaunch=[], memory=dict(
        warmup=[], samples=[s["data"] for s in samples])))
    metrics = run_path(str(ROOT / "bench" / "next_view.py"))["metrics"]
    for sample in samples:
        name, data = sample["browser"], sample["data"]
        require("window_size" not in data, "windowed and hidden tab tests must stay separate")
        if name == "chrome":
            eight = ["hidden"] * 7 + ["visible"]
            require(data["loads"] == list(range(8)) and data["visible"] ==
                    dict(one=["visible"], eight=eight, finish=eight)
                    and data["shutdown"] in ("runner", "browser") and "next_view" not in data,
                    "Chrome pages and visibility")
        else:
            metrics(data, name == "prepared", resident=True)
        offsets = data["tab_layout_ms"]
        require(data["tab_trace"]["visibility"] == ["visible"] * 7, "foreground local pages")
        require(all(math.isclose(sum(data["tab_step_ms"][:i]), t, abs_tol=1e-6)
                    for i, t in enumerate(offsets, 1)) and data["one_to_eight_ms"] == offsets[-1]
                and sample["metrics"]["one_to_eight_ms"] == offsets[-1], "seven additional layouts")
        for stage in ("one", "eight"):
            ram = data[stage]["private_working_set_bytes"]
            readings = data[stage]["elapsed_ms"]
            require(len(ram) == len(readings) == len(data[stage]["working_set_bytes"]) == 3
                    and all(offset <= t <= offset + 200 for offset, t in zip((500, 1000, 1500), readings))
                    and all(type(p) is int and 0 < p <= total
                            for p, total in zip(ram, data[stage]["working_set_bytes"]))
                    and sample["metrics"][stage + "_mib"] == round(median(ram) / 2**20, 2),
                    "private working set samples")
    medians = {name: {key: round(median(s["metrics"][key] for s in trial["samples"]
                                        if s["browser"] == name), 2)
                      for key in ("one_to_eight_ms", "one_mib", "eight_mib")} for name in names}
    require(medians == trial["medians"], "Windows 11 medians")
    return [medians[name] for name in names]


def check_prepared_relaunch(report):
    samples = report["prepared_windows11"]["relaunch"]
    times = paired(samples, 12, "startup_ms")
    for sample in samples:
        require("window_size" not in sample and "backgrounding_occluded_windows" not in sample,
                "windowed and hidden launches must stay separate")
        require(sample["page_ms"] > 0 and sample["startup_ms"] >= sample["page_ms"],
                "foreground page before launch confirmation")
        if sample["browser"] == "luma":
            phases = sample["phases_ms"]
            require(0 < phases["page_controller"] <= phases["page_nav"] <= phases["page_complete"]
                    <= phases["prepared_launch"] and 0 < phases["shell_controller"] <= phases["shell_nav"]
                    <= phases["shell_ready"] <= phases["shell_layout"], "prepared launch receipt")
        else:
            require("phases_ms" not in sample, "unexpected Chrome host phases")
    return times


def check_strip_growth(report, message=None):
    test = report["strip_growth"]
    revisions = ("87061d11b1ec7711890d3552bb3e7367b1dc808e", report["machine"]["revision"])
    require(test["batches"] == 20 and test["viewport"] == [1386, 520], "strip workload")
    for host, engine in (("windows", "chromium"), ("linux", "webkit"), ("macos", "webkit")):
        times = [[], []]
        for field in ("counted", "plain"):
            rows = [r for r in test[field] if r["host"] == host]
            require(len(rows) == 26, "strip warm-up and twelve pairs")
            for i, row in enumerate(rows):
                pair = i // 2
                build = (i + pair) % 2
                require(row["round"] == pair and row["revision"] == revisions[build] and
                        row["engine"] == engine and row["version"] == rows[0]["version"], "strip pair order")
                require(math.isfinite(row["ms"]) and row["ms"] > 0, "strip time")
                if field == "counted":
                    require(row["reads"] == (7, 1)[build], "strip width checks")
                elif pair:
                    times[build].append(row["ms"])
        if message and host == "windows":
            old, new = map(median, times)
            require(f"{old:.2f} to {new:.2f} ms" in message and f"{old/new:.2f}×" in message,
                    "tab bar comparison in release notes")


def check_prepared_wins(text, report):
    trial = report["prepared_windows11"]
    runs = {(s["round"], s["browser"]): s["metrics"]["one_to_eight_ms"] for s in trial["samples"]}
    wins = sum(runs[i, "prepared"] < runs[i, "chrome"] for i in range(1, 19))
    require(f"Luma won {wins} of 18 rounds" in text, "prepared tab win count")


def check_prepared_claim(text, results, relaunch=None):
    off, on, chrome = results
    if relaunch:
        claim = f"Relaunch took {relaunch[0]:.0f} and {relaunch[1]:.0f} ms"
        if round(relaunch[0]) == round(relaunch[1]):
            claim = f"Both browsers relaunched in about {relaunch[0]:.0f} ms"
        require(claim in text, "Windows 11 relaunch comparison")
    require(all(word in text for word in (
        "Windows 11", "Chrome", "Keep a new tab ready" if relaunch else "experimental",
        f'{off["one_to_eight_ms"]:.0f}',
        f'{on["one_to_eight_ms"]:.0f}', f'{chrome["one_to_eight_ms"]:.0f}',
        f'{on["eight_mib"]:.0f}', f'{chrome["eight_mib"]:.0f}',
        f'{off["one_to_eight_ms"] / on["one_to_eight_ms"]:.2f}×')), "Windows 11 comparison")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--notes", metavar="VERSION", help="Print the release post with verified benchmarks")
    args = parser.parse_args()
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
    if version == "0.15.0":
        require("relaunch" in report and "profile_load" in report, "missing launch measurements")
    release = tuple(map(int, version.split(".")))
    if release >= (0, 16, 0):
        require("relaunch" in report and "memory" in report, "missing multi-tab measurements")
    if release >= (0, 19, 0):
        require("traversal" in report, "missing history traversals")
    if release >= (0, 20, 0):
        require("launch_pair" in report, "missing paired launch measurement")
        launch = check_launch_pair(report)
    if release >= (0, 22, 0):
        check_navigation_pair(report)
    if release >= (0, 28, 0):
        check_startup_launch(report)
        check_launch_pair(report, populated=True)
    if release >= (0, 31, 0):
        check_recent_filter(report)
        check_cache_trial(report)
        check_group_switch(report)
        check_omnibox_current(report)
    if release >= (0, 32, 0):
        check_backup_buffer(report)
        typing = check_typed_tabs(report)
    if release >= (0, 33, 0):
        check_recovery_plan(report)
        addresses = check_address_updates(report)
    if release >= (0, 34, 0):
        check_memory_pair(report, idle=True)
        edits = check_scope_edits(report)
        check_tab_batches(report)
        check_request_traces(report)
    if release >= (0, 35, 0):
        next_view = check_next_view(report)
        check_wake(report)
    if release >= (0, 37, 0):
        refresh = check_history_refresh(report)
    if release >= (0, 38, 0):
        prepared = check_prepared_windows(report, spare_renderer=version == "0.38.0")
        prepared_start = check_prepared_relaunch(report) if release >= (0, 39, 0) else None
        check_prepared_claim(readme, prepared, prepared_start)
        if release >= (0, 40, 0):
            check_prepared_wins(readme, report)

    if version == "0.41.0":
        check_strip_growth(report)

    # Earlier releases also measured a feature specific to that release.
    if version == "0.19.0":
        restore = check_restore(machine)
    if version == "0.21.0":
        history = check_history(report)
    if version == "0.22.0":
        jump = check_folder_jump(report)
    if version == "0.23.0":
        updates = check_history_push(report)
    if version == "0.24.0":
        search = check_folder_search(report)
    if version == "0.25.0":
        tab_updates = check_tab_updates(report)
    if version == "0.26.0":
        bookmark_scope = check_bookmark_scope(report)
    if version == "0.27.0":
        memory_pair = check_memory_pair(report)
    if version == "0.28.0":
        check_tab_cycles(report)
        check_folder_order(report)
        check_tab_filter(report)
        tab_moves = check_tab_moves(report)
    if version == "0.29.0":
        visit_saves = check_visit_saves(report)
        check_star_lookup(report)
    if version == "0.30.0":
        tab_scope = check_tab_scope(report)
    rows = []
    memory = check_memory(report["memory"]) if "memory" in report else None
    if memory:
        resident = release >= (0, 36, 0)
        if resident:
            memory = check_resident(report["memory"])
        check_savings(readme, memory)
        if version == "0.18.0":
            first = report["earlier_windows_run"]
            require(first["machine"]["luma"] == version and first["machine"]["run"] == "52690173576"
                    and first["machine"]["run"] != machine["run"] and not first["navigation"]["failures"],
                    "earlier Windows comparison")
            check_memory(first["memory"])
            check_relaunches(first)
            paired(first["navigation"]["samples"], 6, "navigation_ms")
            for key in ("page_ms", "script_ms", "dom_ms"):
                paired(first["samples"], 12, key)
        earlier = report.get("earlier_memory_run")
        if earlier:
            require(earlier["machine"]["luma"] == version and earlier["machine"]["run"] != machine["run"],
                    "earlier memory run")
            check_memory(earlier["memory"])
        label = "Private RAM" if resident else "Private memory"
        memory_rows = [(f"{label} · 1 tab", "one"), (f"{label} · 8 tabs", "eight")]
    else:
        memory_rows = [("Private memory", "private_mib")]
    for title, metric in [
        *memory_rows,
        ("Open 7 more tabs to layout", "one_to_eight_ms"),
        ("Launch to local page layout", "page_ms"),
        ("Relaunch to local page layout", "relaunch_ms"),
        ("Same-tab link to layout", "navigation_ms"),
        ("Back / Forward to layout", "traversal_ms"),
        ("JavaScript integer loop", "script_ms"),
        ("DOM creation and layout", "dom_ms"),
    ]:
        if metric in ("one", "eight"):
            numbers = memory[metric]
        elif metric == "one_to_eight_ms":
            if tuple(map(int, version.split("."))) < (0, 30, 0):
                continue
            numbers = check_tab_opening(report["memory"])
        elif metric == "relaunch_ms":
            if "relaunch" not in report:
                continue
            numbers = check_relaunches(report)
        elif metric == "traversal_ms":
            if "traversal" not in report:
                continue
            numbers = check_traversal(report["traversal"])
        elif metric == "navigation_ms":
            numbers = paired(report["navigation"]["samples"], 6, metric)
        else:
            numbers = paired(report["samples"], 12, metric)
        unit = "MiB" if metric in ("one", "eight", "private_mib") else "ms"
        cells = " | ".join(f"{value:.2f} {unit}" for value in numbers)
        row = f"| {title} | {cells} |"
        require(readme.count(row) == 1, title)
        rows.append(row)
    if args.notes:
        require(args.notes == version, "release version must match the measured version")
        message = render_notes(version, heading.group(), rows)
        check_folder_speedup(message, machine)
        check_large_tabs(message, machine)
        check_first_layout(message, machine)
        if version == "0.15.0":
            check_profile_load(report, message)
        if version == "0.16.0":
            check_savings(message.splitlines()[0], memory)
        if version == "0.17.0":
            check_omnibox(message, machine)
        if version == "0.18.0":
            check_selection(message, machine)
        if version == "0.19.0":
            luma, chrome = memory["eight"]
            intro = message.splitlines()[0]
            require(luma < chrome and f"**{100*(1-luma/chrome):.1f}% less private memory**" in intro
                    and "Chrome" in intro and "eight tabs" in intro, "eight tab comparison in release notes")
            before, after = (restore[k]["restore_ms"]["median"] for k in ("baseline", "candidate"))
            first, last = (restore[k]["first_home_ms"]["median"] for k in ("baseline", "candidate"))
            require(before > after and f"**{before / after:.2f}× faster**" in intro
                    and f"{before:.2f} → {after:.2f} ms in Chromium" in intro and "0.18.0" in intro
                    and f"{first:.2f} → {last:.2f} ms in Chromium" in message, "restore and new tab timings")
        if version == "0.20.0":
            check_launch_claims(message, launch)
        if version == "0.21.0":
            check_history_claims(message, history)
        if version == "0.22.0":
            check_folder_claims(message, jump)
        if version == "0.23.0":
            check_push_claims(message, updates)
        if version == "0.24.0":
            check_search_claims(message, search)
        if version == "0.25.0":
            check_tab_update_claims(message, tab_updates)
        if version == "0.26.0":
            check_scope_claims(message, bookmark_scope)
        if version == "0.27.0":
            check_memory_pair_claims(message, memory_pair, memory)
        if version == "0.28.0":
            check_tab_move_claims(message, tab_moves)
        if version == "0.29.0":
            check_visit_claims(message, visit_saves)
        if version == "0.30.0":
            check_tab_scope_claims(message, tab_scope)
        if version == "0.31.0":
            check_group_claims(message, report)
        if version == "0.32.0":
            check_typing_claims(message, typing)
        if version == "0.33.0":
            check_address_claims(message, addresses)
        if version == "0.34.0":
            check_edit_claim(message, edits)
        if version == "0.35.0":
            check_next_claim(message, next_view, report["next_view"]["wins"]["one_to_eight_ms"]["next_view"])
        if version == "0.36.0":
            check_resident_intro(message, memory, report["populated_pair"])
        if version == "0.37.0":
            check_history_refresh_claim(message, refresh)
        if release >= (0, 38, 0):
            check_prepared_claim(message.splitlines()[0], prepared, prepared_start)
            if release >= (0, 40, 0):
                check_prepared_wins(message.splitlines()[0], report)
            if version == "0.41.0":
                check_strip_growth(report, message)
            if version in ("0.40.0", "0.41.0", "0.42.0"):
                previous = f"0.{release[1] - 1}.0"
                pair = report["launch_pair"]
                old, new = (pair["summary"][key]["startup_ms"]["median"] for key in ("baseline", "candidate"))
                wins = len(pair["wins"]["startup_ms"]["candidate"])
                require(f"{old:.2f} to {new:.2f} ms" in message and
                        f"{version} beat {previous} in {wins} of 12 pairs" in message,
                        "paired relaunch comparison in release notes")
        print(message)
        return
    print(f"Verified README medians for Luma {version} and Chrome {chrome}.")


if __name__ == "__main__":
    # Windows pipes may default to a code page without the multiplication sign.
    sys.stdout.reconfigure(encoding="utf-8")
    main()
