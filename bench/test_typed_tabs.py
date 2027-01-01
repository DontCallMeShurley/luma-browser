"""Synthetic typing reports and mocked memory runs. No browsers or network."""
from contextlib import ExitStack
import json
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, call, patch

import memory
import typed_tabs


IDS = [3, 8, 9, 13, 15, 16, 17, 19]
MODES = (("cold", "--benchmark-typing"), ("warm", "--benchmark-typing-warm"),
         ("paste-cold", "--benchmark-paste"), ("paste-warm", "--benchmark-paste-warm"),
         ("paste-home-cold", "--benchmark-home-paste"), ("paste-home-warm", "--benchmark-home-paste-warm"))


def trace(paste=False, home=False):
    delays = [0, .1, 1, 10, 100, 249.9, 4999.5] if paste else [250, 300, 301, 302, 304, 305, 4999.5]
    row = dict(ids=IDS[1:], times=[45.25] * 7, delays=delays,
               prepared=[False] * 7, pending=[False] * 7, paste=paste)
    if home:
        lead = [110, 120, 121, 122, 130, 150, 1999.9]
        row.update(delays=[0]*7, lead=lead, opening=[t + 45.25 for t in lead])
    return row


class DraftSampleTest(unittest.TestCase):
    def setUp(self):
        self.seq = memory.Sequence("luma")
        self.seq.requested, self.seq.loaded = 1, [0]
        self.root, self.engine, self.children = Mock(pid=55), Mock(), set()
        self.root.children.return_value = [self.engine]
        self.root.memory_info.return_value = SimpleNamespace(private=10, rss=20)
        self.engine.name.return_value = "MsEdgeWebView2.EXE"
        self.engine.memory_info.return_value = SimpleNamespace(private=3, rss=9)
        self.sleep = self.enterContext(patch.object(memory.time, "sleep"))

    def sample(self, *ticks):
        with patch.object(memory.time, "perf_counter", side_effect=[0, *ticks]):
            return memory.sample_draft(self.seq, self.root, self.children)

    def test_first_draft_captures_both_totals_after_marker(self):
        self.assertEqual(self.sample(.14, .14321), dict(after_marker_ms=143.21, private_bytes=13,
                                                      working_set_bytes=29, processes=2))
        self.sleep.assert_called_once_with(.14)
        self.root.children.assert_called_once_with(recursive=True)
        self.root.memory_info.assert_called_once_with()
        self.engine.memory_info.assert_called_once_with()
        self.assertEqual(self.children, {self.engine})

    def test_sampling_deadlines_cover_the_entire_process_read(self):
        with self.assertRaisesRegex(RuntimeError, "Missed"):
            self.sample(.23)
        self.root.children.assert_not_called()
        for begin, end in [(.129, .12999), (.14, .245)]:
            with self.subTest(end=end), self.assertRaisesRegex(RuntimeError, "overlapped"):
                self.sample(begin, end)
        self.assertEqual(self.sample(.13, .13)["after_marker_ms"], 130)
        self.assertEqual(self.sample(.229, .24499)["after_marker_ms"], 244.99)

    def test_reject_request_before_or_during_sampling_even_without_a_load_report(self):
        for requested, loaded in [(0, []), (1, []), (2, [0]), (2, [0, 1])]:
            self.seq.requested, self.seq.loaded = requested, loaded
            with self.subTest(requested=requested, loaded=loaded), self.assertRaisesRegex(RuntimeError, "overlapped"):
                self.sample(.14, .15)

        def navigate():
            self.seq.requested += 1
            return SimpleNamespace(private=5, rss=8)

        self.seq.requested, self.seq.loaded = 1, [0]
        self.engine.memory_info.side_effect = navigate
        with self.assertRaisesRegex(RuntimeError, "overlapped"):
            self.sample(.14, .15)

    def test_retry_recounts_the_whole_tree_and_respects_the_original_deadline(self):
        gone = Mock()
        gone.name.return_value = "msedgewebview2.exe"
        gone.memory_info.side_effect = memory.psutil.NoSuchProcess(42)
        self.root.children.side_effect = [[gone], [self.engine], [gone]]
        self.root.memory_info.side_effect = [SimpleNamespace(private=p, rss=p * 2) for p in (999, 10, 999)]
        self.assertEqual(self.sample(.14, .16, .17), dict(after_marker_ms=170, private_bytes=13,
                                                       working_set_bytes=29, processes=2))
        self.assertEqual(self.sleep.call_args_list, [call(.14), call(.01)])
        self.assertEqual(self.children, {gone, self.engine})
        with self.assertRaisesRegex(RuntimeError, "Missed"):
            self.sample(.22, .23)

    def test_no_sample_if_engine_missing_or_browser_exits(self):
        self.root.children.return_value = []
        with self.assertRaisesRegex(RuntimeError, "Missing engine"):
            self.sample(.14)
        self.root.children.side_effect = memory.psutil.NoSuchProcess(55)
        self.root.is_running.return_value = False
        with self.assertRaisesRegex(RuntimeError, "Browser exited"):
            self.sample(.14)

    def test_missing_marker_stops_after_one_tab_without_sampling(self):
        self.seq.held.add("one")
        self.seq.verified["one"] = {0: "visible"}
        with patch.object(self.seq, "checkpoint", return_value=True), patch.object(memory, "snapshots"), \
                patch.object(Path, "is_file", autospec=True, return_value=False) as marker, \
                patch.object(memory.time, "monotonic", side_effect=[0, 40]), \
                self.assertRaisesRegex(RuntimeError, "Deadline at one waiting for first address draft"):
            memory.measure(self.seq, self.root, "temp", self.children, typing="cold")
        marker.assert_called_once_with(Path("temp") / "LumaCheck-55" / "benchmark-first-draft")
        self.assertTrue(self.seq.release["one"].is_set())
        self.assertFalse(self.seq.release["eight"].is_set())
        self.root.children.assert_not_called()


class TypedTabsTest(unittest.TestCase):
    def test_exclusive_flags_and_normal_memory_mode(self):
        for mode, flag in MODES:
            self.assertEqual(memory.luma_flags("luma", False, typing=mode), ["--benchmark-memory", flag])
        self.assertEqual(memory.luma_flags("luma", False), ["--benchmark-memory"])
        with patch.object(memory, "isolated_profile") as profile:
            for unknown in ("other", "paste", ["cold", "paste-cold"]):
                with self.assertRaises(ValueError):
                    memory.run("luma", Path("stub"), typing=unknown)
            for mode, _ in MODES:
                for browser, options in (("chrome", {}), ("luma", dict(reduce_background=True)),
                                         ("luma", dict(switch_test=True))):
                    with self.assertRaises(ValueError):
                        memory.run(browser, Path("stub"), typing=mode, **options)
            profile.assert_not_called()

    def test_invalid_markers_are_rejected(self):
        bad = [None, {}, [], dict(trace(), extra=0), dict(trace(), ids=IDS[:-1])]
        for field in trace():
            bad.append({key: value for key, value in trace().items() if key != field})
            bad += [dict(trace(), **{field: value}) for value in (None, [], [1] * 6, [1] * 8)]
        for field, values in (
            ("ids", (8.0, True, IDS[2])),
            ("times", (False, True, "99", 0, -1, 39000, float("nan"), float("inf"))),
            ("delays", (249.99, 5000, float("-inf"), float("nan"))),
            ("prepared", (0, 1, None, "false")),
            ("pending", (0, 1, None, "true")),
        ):
            for value in values:
                row = trace()
                row[field][0] = value
                bad.append(row)
        with patch.object(Path, "read_bytes") as read:
            for payload in [b"broken", *(json.dumps(row).encode() for row in bad)]:
                read.return_value = payload
                with self.subTest(payload=payload), self.assertRaises(RuntimeError):
                    memory.typed_tab_times(Path("profile"), IDS, "warm")
            read.side_effect = FileNotFoundError
            with self.assertRaisesRegex(RuntimeError, "Missing"):
                memory.typed_tab_times(Path("profile"), IDS, "warm")

    def test_mode_matches_delay_and_controller_flags(self):
        def reject(data, reason):
            with self.subTest(mode=mode, data=data), \
                    patch.object(Path, "read_bytes", return_value=json.dumps(data).encode()), \
                    self.assertRaisesRegex(RuntimeError, reason):
                memory.typed_tab_times(Path("profile"), IDS, mode)

        for mode, _ in MODES:
            paste = mode.startswith("paste-")
            row = trace(paste, mode.startswith("paste-home-"))
            for marker in (not paste, int(paste), "false"):
                reject(dict(row, paste=marker), "mode")
            for delay in (False, 5000, -0.01 if paste else 249.99):
                reject(dict(row, delays=[delay] * 7), "delays")
            flag = [False] * 6 + [True]
            reject(dict(row, prepared=flag, pending=flag), "preparation")
            if mode.endswith("cold"):
                reject(dict(row, prepared=flag), "preparation")
                reject(dict(row, pending=flag), "preparation")

    def test_home_paste_requires_both_clocks_for_each_tab(self):
        def read(row, mode="paste-home-warm"):
            with patch.object(Path, "read_bytes", return_value=json.dumps(row).encode()):
                return memory.typed_tab_times(Path("profile"), IDS, mode)

        with self.assertRaises(RuntimeError):
            read(trace(True))
        with self.assertRaises(RuntimeError):
            read(trace(True, True), "paste-warm")
        for key, invalid in (("lead", [True, 109.99, 2000, float("nan")]),
                             ("delays", [1000]),
                             ("opening", [False, 155.24, 39000, float("inf")])):
            good = trace(True, True)
            for value in [good[key][1:], good[key] + [120], *([v] + good[key][1:] for v in invalid)]:
                with self.subTest(key=key, value=value), self.assertRaises(RuntimeError):
                    read(dict(good, **{key: value}))
        rounded = trace(True, True)
        rounded["opening"][0] -= 0.001
        self.assertEqual(read(rounded)["opening_ms"], rounded["opening"])

    def test_run_reads_only_typing_and_memory_checkpoints_in_the_disposable_profile(self):
        for mode, flag in MODES:
            with self.subTest(mode=mode), ExitStack() as stack:
                self.mock_run(mode, flag, stack)

    def mock_run(self, mode, flag, stack):
        seq = memory.Sequence("luma")
        seq.held.update(memory.STAGES)
        seq.verified = {"one": {0: "visible"}, "finish": {7: "visible"},
                        "eight": {i: "visible" if i == 7 else "hidden" for i in range(8)}}
        seq.requested, seq.loaded = 1, [0]
        paste = mode.startswith("paste-")
        home = mode.startswith("paste-home-")
        row = trace(paste, home)
        if mode.endswith("warm"):
            row["prepared"][2] = row["pending"][3] = True
        files = {"benchmark-memory-" + name: IDS for name in ("eight", "released", "restored")}
        files.update({"benchmark-memory-one": IDS[:1], "benchmark-typing.json": row})

        def read(path):
            self.assertEqual(path.parent, Path("temp") / "LumaCheck-55")
            if path.name == "benchmark-memory-eight":
                seq.requested, seq.loaded = 9, list(range(8)) + [0]
            return json.dumps(files.pop(path.name)).encode()

        marker = Path("temp") / "LumaCheck-55" / "benchmark-first-draft"
        observed = []

        def exists(path):
            if path != marker:
                return path.name in files
            self.assertFalse(paste, "Paste must not wait for a draft marker")
            self.assertTrue(seq.release["one"].is_set())
            self.assertFalse(seq.release["eight"].is_set())
            observed.append(samples.call_count)
            return len(observed) == 2

        def replace(name):
            return stack.enter_context(patch.object(memory, name))

        replace("isolated_profile").return_value.__enter__.return_value = "temp"
        replace("MemoryServer").return_value.__enter__.return_value.server_port = 1234
        replace("Thread")
        replace("Sequence").return_value = seq
        replace("command").return_value = (["stub", "--self-test", "--benchmark-port=1234"], {})
        process = replace("subprocess")
        browser = process.Popen.return_value.__enter__.return_value
        browser.pid, browser.wait.return_value, browser.poll.return_value = 55, 0, 0
        system = replace("psutil")
        root = system.Process.return_value
        root.pid = 55
        root.memory_info.return_value = SimpleNamespace(private=9, rss=10)
        engine = Mock()
        engine.name.return_value = "msedgewebview2.exe"
        engine.memory_info.return_value = SimpleNamespace(private=3, rss=6)
        root.children.return_value = [engine]
        system.wait_procs.return_value = ([], [])
        samples = replace("snapshots")
        samples.return_value = dict(private_bytes=[1, 2, 3])
        with patch.object(memory.time, "sleep"), patch.object(Path, "is_file", autospec=True, side_effect=exists), \
                patch.object(memory.time, "perf_counter", side_effect=[] if paste else [0, .14, .144]), \
                patch.object(Path, "read_bytes", autospec=True, side_effect=read):
            result = memory.run("luma", Path("stub"), typing=mode)
        self.assertFalse(files)
        if paste:
            self.assertNotIn("first_draft", result)
            root.children.assert_not_called()
        else:
            self.assertEqual(observed, [1, 1])
            self.assertEqual(result["first_draft"], dict(after_marker_ms=144, private_bytes=12,
                                                        working_set_bytes=16, processes=2))
        self.assertEqual(process.Popen.call_args.args[0][-2:], ["--benchmark-memory", flag])
        self.assertEqual(samples.call_count, 3)
        self.assertEqual(result["shutdown"], "browser")
        self.assertEqual(result["visible"]["eight"], ["hidden"] * 7 + ["visible"])
        self.assertEqual(result["typed_ids"], IDS[1:])
        self.assertEqual(result["prepared"], row["prepared"])
        self.assertEqual(result["pending"], row["pending"])
        self.assertIs(result["paste"], paste)
        self.assertEqual(result["typing_ms"], row["times"])
        self.assertEqual(result["draft_ms"], row["delays"])
        if home:
            self.assertEqual(result["lead_ms"], row["lead"])
            self.assertEqual(result["opening_ms"], row["opening"])
        else:
            self.assertNotIn("lead_ms", result)
            self.assertNotIn("opening_ms", result)
        self.assertNotIn("one_to_eight_ms", result)
        self.assertNotIn("native_tab_phases_ms", result)

    def test_alternating_same_build_and_run_medians_include_unprepared_warm_attempts(self):
        for paste, home in ((False, False), (True, False), (True, True)):
            with self.subTest(paste=paste, home=home):
                self.check_comparison(paste, home)

    def check_comparison(self, paste, home):
        calls = []
        exe = Path(__file__)
        delay = 0 if paste else 300

        def sample(name, path, *, typing):
            self.assertEqual((name, path), ("luma", exe))
            pair = len(calls) // 2
            calls.append(typing)
            timings = [999] * 7 if not pair else [20] * 7 if pair % 2 else [70] * 3 + [100] * 4
            sizes = {stage: dict(private_bytes=[value, value + 3, value + 1])
                     for stage, value in zip(("one", "eight", "after"), (pair * 10, 112, 6))}
            # Median of the per-launch deltas differs from the difference of medians.
            draft = dict(after_marker_ms=144, private_bytes=[5000, 20, 80, 30, 30, 100, 65][pair],
                         working_set_bytes=700, processes=3)
            if not paste:
                sizes["first_draft"] = draft
            if home:
                leads = [200, 200, 200, 120, 120, 120, 200]
                sizes.update(lead_ms=leads, opening_ms=[a + b + 2 for a, b in zip(leads, timings)])
            warm = typing.endswith("warm")
            return dict(typing_ms=timings, draft_ms=[delay] * 7, typed_ids=IDS[1:], paste=paste,
                        prepared=[warm] * 3 + [False] * 4, pending=[False] * 5 + [warm] * 2, **sizes)

        with patch.object(typed_tabs, "run", side_effect=sample), patch("builtins.print"):
            for count in (0, 1, 3):
                with self.assertRaises(ValueError):
                    typed_tabs.compare(exe, count, paste=paste, home=home)
            with self.assertRaises(ValueError):
                typed_tabs.compare(exe, 6, home=True)
            data = typed_tabs.compare(exe, 6, paste=paste, home=home)
        variants = ["warm", "cold"] + ["cold", "warm", "warm", "cold"] * 3
        prefix = "paste-home-" if home else "paste-" if paste else ""
        self.assertEqual(calls, [prefix + v for v in variants])
        if home:
            self.assertEqual(data["lead_target_ms"], 120)
            self.assertEqual(data["method"], typed_tabs.HOME_PASTE_METHOD)
        else:
            self.assertNotIn("lead_target_ms", data)
        self.assertEqual([s["pair"] for s in data["warmup"]], [0, 0])
        self.assertEqual(len(data["samples"]), 12)
        self.assertEqual(data["draft_target_ms"], delay)
        self.assertEqual(data["offsets_ms"], memory.OFFSETS)
        rows = data["warmup"] + data["samples"]
        self.assertEqual([row["variant"] for row in rows], variants)
        for row in rows:
            self.assertIs(row["paste"], paste)
            self.assertEqual(row["pending_count"], 2 if row["variant"] == "warm" else 0)
            if paste:
                self.assertNotIn("first_draft", row)
                self.assertNotIn("draft_private_bytes", row["medians"])
                self.assertNotIn("draft_growth_bytes", row["medians"])
        if not paste:
            self.assertEqual(data["samples"][0]["first_draft"]["after_marker_ms"], 144)
            self.assertEqual(data["samples"][0]["medians"]["draft_growth_bytes"], 9)
        self.assertEqual(data["samples"][2]["typing_ms"], [70] * 3 + [100] * 4)
        for variant, count in (("cold", 0), ("warm", 18)):
            summary = data["summary"][variant]
            self.assertEqual(summary["enter_to_ready_ms"], dict(median=60, min=20, max=100))
            self.assertEqual((summary["prepared_count"], summary["submissions"]), (count, 42))
            self.assertEqual(summary["pending_count"], 12 if variant == "warm" else 0)
            self.assertEqual(summary["draft_ms"], dict(median=delay, min=delay, max=delay))
            if home:
                self.assertEqual(summary["lead_ms"], dict(median=200, min=200, max=200))
                # The median of totals is not the sum of the two interval medians.
                self.assertEqual(summary["new_tab_to_ready_ms"], dict(median=247, min=222, max=272))
            else:
                self.assertNotIn("lead_ms", summary)
                self.assertNotIn("new_tab_to_ready_ms", summary)
            if paste:
                self.assertNotIn("draft_private_bytes", summary)
                self.assertNotIn("draft_growth_bytes", summary)
            else:
                self.assertEqual(summary["draft_private_bytes"], dict(median=47.5, min=20, max=100))
                self.assertEqual(summary["draft_growth_bytes"], dict(median=6.5, min=-11, max=59))
            self.assertEqual([summary[k + "_private_bytes"]["median"] for k in ("one", "eight", "after")],
                             [36, 113, 7])

    def test_cli_uses_six_pairs_and_cannot_replace_the_executable(self):
        cli = ["typed_tabs.py", "--luma", __file__, "--output", "synthetic.json"]
        with patch("sys.argv", cli), patch.object(typed_tabs, "os", SimpleNamespace(name="nt")), \
                patch.object(typed_tabs, "compare", return_value={"summary": {}}) as compare, \
                patch.object(Path, "write_text") as write, patch("builtins.print"):
            typed_tabs.main()
            compare.assert_called_once_with(Path(__file__).resolve(), 6, paste=False, home=False)
            self.assertEqual(json.loads(write.call_args.args[0]), {"summary": {}})
            cli.insert(1, "--paste")
            typed_tabs.main()
            compare.assert_called_with(Path(__file__).resolve(), 6, paste=True, home=False)
            cli.insert(1, "--home-paste")
            with patch("sys.stderr"), self.assertRaises(SystemExit):
                typed_tabs.main()
            cli.remove("--paste")
            typed_tabs.main()
            compare.assert_called_with(Path(__file__).resolve(), 6, paste=True, home=True)
            cli[-1] = __file__
            with patch("sys.stderr"), self.assertRaises(SystemExit):
                typed_tabs.main()
            self.assertEqual(write.call_count, 3)

    def test_failed_draft_does_not_publish_a_report(self):
        cli = ["typed_tabs.py", "--luma", __file__, "--output", "synthetic.json"]
        failure = RuntimeError("Navigation overlapped the draft sample")
        with patch("sys.argv", cli), patch.object(typed_tabs, "os", SimpleNamespace(name="nt")), \
                patch.object(typed_tabs, "run", side_effect=failure) as run, \
                patch.object(Path, "write_text") as write:
            with self.assertRaisesRegex(RuntimeError, "overlapped"):
                typed_tabs.main()
        run.assert_called_once()
        write.assert_not_called()


if __name__ == "__main__":
    unittest.main()
