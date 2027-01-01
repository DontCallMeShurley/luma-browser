"""Offline release validation for the Windows prepared-view trial. No browser or psutil."""
from copy import deepcopy
import json
from pathlib import Path
import runpy
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch


with patch.dict(sys.modules, {"memory": None, "psutil": None}):
    trial = runpy.run_path(str(Path(__file__).with_name("next_view.py")))
validate = trial["validate"]


def sample(enabled, pair):
    # The warm-up is deliberately slower. The measured pairs include a tie.
    step = (80, 9, 10, 11, 12, 13, 14)[pair] if enabled else (60 if not pair else 11)
    row = dict(
        loads=[*range(8), 0], visible=dict(one=["visible"], eight=["hidden"] * 7 + ["visible"],
                                          finish=["visible"]), shutdown="browser",
        one_to_eight_ms=step*7, tab_step_ms=[step]*7, tab_layout_ms=[step*i for i in range(1, 8)],
        tab_trace=dict(visibility=["visible"]*7, get_ms=[step*i+1 for i in range(7)],
                       before_get_ms=[1]*7, after_get_ms=[step-1]*7),
        native_tab_phases_ms=[dict(request=1+i*step, controller=2+i*step, navigate=3+i*step,
                                   complete=5+i*step) for i in range(7)])
    for stage in ("one", "eight", "after"):
        row[stage] = dict(private_bytes=[100, 120, 90], working_set_bytes=[201, 198, 200],
                          processes=[5, 5, 5], elapsed_ms=[500, 1001, 1502])
    if enabled:
        row["next_view"] = dict(enabled=True, ready=5, pending=1, miss=1)
    return row


def report(wake_test=False):
    calls = []

    def run(browser, exe, *, next_view, wake):
        assert wake is wake_test
        calls.append((browser, next_view))
        row = sample(next_view, (len(calls)-1)//2)
        if wake:
            row["queued_ids"] = list(range(1, 9))
            for stage in ("one", "eight", "after"):
                row[stage]["private_working_set_bytes"] = [80, 75, 70]
            for t in row["native_tab_phases_ms"]:
                for phase in t:
                    t[phase] += 2000
            if next_view:
                row["next_view"].update(pending=0, ready=6, outcomes=["miss"] + ["ready"] * 6)
        return row

    with patch.dict(sys.modules, {"memory": SimpleNamespace(run=run)}), patch("builtins.print"):
        result = trial["compare"](SimpleNamespace(read_bytes=lambda: b"synthetic"), 6, wake=wake_test)
    assert calls == [("luma", mode) for mode in [True, False] + [False, True, True, False]*3]
    return json.loads(json.dumps(result))


class NextViewTest(unittest.TestCase):
    def test_browser_comparison_requires_valid_resident_counters(self):
        row = sample(True, 1)
        with self.assertRaises(ValueError):
            trial["metrics"](row, True, resident=True)
        for stage in ("one", "eight", "after"):
            row[stage]["private_working_set_bytes"] = [80, 75, 70]
        self.assertEqual(trial["metrics"](row, True, resident=True)["eight_private_working_set_bytes"], 75)
        row["eight"]["private_working_set_bytes"][0] = 202
        with self.assertRaises(ValueError):
            trial["metrics"](row, True, resident=True)

    def setUp(self):
        self.data = report()
        self.digest = self.data["sha256"]

    def reject(self, *changes):
        for path, value in changes:
            with self.subTest(path=path, value=value):
                data = deepcopy(self.data)
                parent = data
                for key in path[:-1]:
                    parent = parent[key]
                parent[path[-1]] = value
                with self.assertRaises(ValueError):
                    validate(data, self.digest)

    def test_release_summary_and_wins_exclude_pair_zero(self):
        with patch.dict(sys.modules, {"memory": None, "psutil": None}):
            result = validate(self.data, self.digest.upper())
        self.assertEqual(result["normal"]["one_to_eight_ms"], dict(median=77, min=77, max=77))
        self.assertEqual(result["next_view"]["one_to_eight_ms"], dict(median=80.5, min=63, max=98))
        self.assertEqual(result["normal"]["eight_private_bytes"]["median"], 100)
        self.assertEqual(self.data["claims"], dict(ready=30, pending=6, miss=6))
        self.assertEqual(self.data["wins"]["one_to_eight_ms"], dict(normal=[4, 5, 6], next_view=[1, 2], tie=[3]))
        self.data["sha256"] = self.digest.upper()
        self.assertEqual(validate(self.data, self.digest), result)

    def test_digest_schema_and_pairing(self):
        for data, digest in [(None, self.digest), (self.data, None), (self.data, "a"*64),
                             (dict(self.data, sha256="g"*64), "g"*64), (dict(self.data, extra=1), self.digest)]:
            with self.assertRaises(ValueError):
                validate(data, digest)
        self.reject((("pairs",), 4), (("warmup_pairs",), True), (("rows_per_tab",), 100),
                    (("offsets_ms", 0), 501), (("method",), ""), (("warmup",), self.data["warmup"][::-1]),
                    (("samples",), self.data["samples"][:-1]), (("samples", 0, "pair"), True),
                    (("samples", 3, "variant"), "next_view"), (("samples", 4), None))

    def test_wake_requires_distinct_queue_memory_and_completed_claims(self):
        wake = report(wake_test=True)
        summary = validate(wake, self.digest, wake=True)
        self.assertEqual(summary["next_view"]["eight_private_working_set_bytes"]["median"], 75)
        with self.assertRaises(ValueError):
            validate(wake, self.digest)
        with self.assertRaises(ValueError):
            validate(self.data, self.digest, wake=True)
        for path, value in [(("queued_ids", 1), 1), (("queued_ids", 0), True),
                            (("next_view",), dict(enabled=True, pending=1, ready=5, miss=1)),
                            (("next_view", "outcomes", 2), "pending"),
                            (("next_view", "outcomes", 0), "ready"),
                            (("native_tab_phases_ms", 0, "request"), 100),
                            (("native_tab_phases_ms", 1, "navigate"), 2013),
                            (("eight", "private_working_set_bytes"), [555, 75, 70])]:
            data = deepcopy(wake)
            parent = data["samples"][1]
            for key in path[:-1]:
                parent = parent[key]
            parent[path[-1]] = value
            with self.assertRaises(ValueError):
                validate(data, self.digest, wake=True)

    def test_raw_observations_and_mode_receipts(self):
        self.reject((("warmup", 0, "visible", "one"), ["hidden"]), (("warmup", 1, "loads", 0), False),
                    (("samples", 0, "shutdown"), "runner"), (("samples", 0, "next_view"), None),
                    (("samples", 1, "next_view", "pending"), True), (("samples", 1, "next_view", "miss"), 2),
                    (("samples", 1, "next_view", "enabled"), 1), (("samples", 1, "tab_trace", "get_ms", 0), True),
                    (("samples", 1, "tab_trace", "visibility", 2), "hidden"),
                    (("samples", 2, "tab_step_ms", 4), float("nan")),
                    (("samples", 2, "tab_layout_ms", 5), 1), (("samples", 2, "tab_trace", "after_get_ms", 1), 99),
                    (("samples", 3, "native_tab_phases_ms", 1, "request"), 5),
                    (("samples", 3, "native_tab_phases_ms", 0, "request"), True),
                    (("samples", 4, "native_tab_phases_ms", 6, "complete"), float("inf")),
                    (("samples", 4, "one", "private_bytes", 0), 0), (("samples", 5, "eight", "processes", 0), 1),
                    (("samples", 6, "after", "elapsed_ms", 0), 701), (("samples", 6, "after", "working_set_bytes"), []))

    def test_recompute_every_derived_section(self):
        self.reject((("warmup", 0, "metrics", "before_get_ms"), True),
                    (("samples", 11, "metrics", "one_to_eight_ms"), 1),
                    (("samples", 11, "after", "private_bytes", 0), 95),
                    (("claims", "pending"), 7), (("wins", "one_to_eight_ms", "next_view", 0), True),
                    (("wins", "navigation_ms", "tie"), []), (("summary", "normal", "controller_ms", "min"), True),
                    (("summary", "next_view", "one_private_bytes", "median"), float("nan")))


if __name__ == "__main__":
    unittest.main()
