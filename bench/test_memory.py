"""Offline checks for the multi-tab workload. No browser launches."""
from io import BytesIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import memory
import memory_pair
import prepared_tabs
import windows_memory
from memory import PATHS, Sequence


def layout(i, visible=True):
    return dict(rows=1500, height=30000, cell=400, index=i,
                visibility="visible" if visible else "hidden")


class PreparedTabsTest(unittest.TestCase):
    @patch.object(memory, "run")
    def test_every_tab_must_report_foreground_layout(self, run):
        for name in prepared_tabs.BROWSERS:
            for index in range(7):
                with self.subTest(browser=name, index=index):
                    visible = ["visible"] * 7
                    visible[index] = "hidden"
                    run.return_value = {"tab_trace": {"visibility": visible}}
                    with self.assertRaisesRegex(ValueError, "background page"):
                        prepared_tabs.measure(name, Path("browser.exe"))


class SpareRendererTest(unittest.TestCase):
    def test_only_with_explicit_preparation(self):
        flags = memory.luma_flags
        self.assertEqual(flags("luma", False, next_view=True, spare_renderer=True),
                         ["--benchmark-memory", "--benchmark-next-renderer"])
        self.assertEqual(flags("luma", False, next_view=True), ["--benchmark-memory", "--benchmark-next-view"])
        for options in ({}, dict(next_view=False), dict(next_view=True, wake=True)):
            with self.assertRaises(ValueError):
                flags("luma", False, spare_renderer=True, **options)
        with self.assertRaises(ValueError):
            flags("chrome", False, next_view=True, spare_renderer=True)


class ShutdownTest(unittest.TestCase):
    @patch.object(memory.psutil, "wait_procs", side_effect=memory.psutil.AccessDenied(42))
    @patch.object(memory.time, "sleep")
    def test_teardown_race_requires_verified_exit(self, sleep, wait):
        gone, late = Mock(), Mock()
        gone.is_running.side_effect = memory.psutil.NoSuchProcess(41)
        late.is_running.side_effect = [memory.psutil.AccessDenied(42), True, False]
        self.assertTrue(memory.children_exited([gone, late]))
        gone.is_running.assert_called_once()
        self.assertEqual(sleep.call_count, 2)
        wait.assert_called_once_with([gone, late], timeout=10)

    @patch.object(memory.psutil, "wait_procs", side_effect=memory.psutil.AccessDenied(42))
    def test_denied_or_live_children_still_fail_at_the_deadline(self, wait):
        child = Mock()
        child.is_running.side_effect = memory.psutil.AccessDenied(42)
        self.assertFalse(memory.children_exited([child], timeout=0))
        self.assertFalse(memory.children_exited([Mock()], timeout=0))

    @patch.object(memory.psutil, "wait_procs", return_value=([], [Mock()]))
    def test_normal_timeout_is_final(self, wait):
        self.assertFalse(memory.children_exited([Mock()]))


class TabTimingTest(unittest.TestCase):
    def test_controller_and_navigation_events_are_ordered_by_tab(self):
        ids = list(range(8, 16))
        phases = ("request", "controller", "navigate", "complete")
        events = [[key, phase, key * 10 + i] for key in ids[1:] for i, phase in enumerate(phases)]
        rows = memory.native_tab_phases(events, ids)
        self.assertEqual((len(rows), rows[0]["controller"], rows[6]["complete"]), (7, 91, 153))
        for index, value in ((0, 7), (1, "navigate"), (2, 20), (2, float("nan"))):
            damaged = [row.copy() for row in events]
            damaged[9][index] = value
            with self.assertRaises(RuntimeError):
                memory.native_tab_phases(damaged, ids)
        with self.assertRaises(RuntimeError):
            memory.native_tab_phases(events[:-1], ids)


class SwitchTest(unittest.TestCase):
    def test_luma_only_and_layout_protocol(self):
        with self.assertRaises(ValueError):
            Sequence("chrome", switch_test=True)
        self.assertIn(b'"switchTest": true', Sequence("luma", switch_test=True).page("/"))
        self.assertIn(b'"switchTest": false', Sequence("chrome").page("/"))

    def test_idle_requires_an_exclusive_luma_switch_test(self):
        self.assertEqual(memory.luma_flags("luma", False, switch_test=True), ["--benchmark-memory"])
        self.assertEqual(memory.luma_flags("luma", False, switch_test=True, idle=True),
                         ["--benchmark-memory", "--benchmark-memory-idle"])
        with patch.object(memory, "isolated_profile") as profile:
            for browser, options in [("chrome", dict(switch_test=True)), ("luma", {}),
                                     ("luma", dict(switch_test=True, reduce_background=True)),
                                     ("luma", dict(switch_test=True, typing="warm"))]:
                with self.subTest(browser=browser, options=options), self.assertRaisesRegex(ValueError, "Idle"):
                    memory.run(browser, Path("synthetic.exe"), idle=True, **options)
            profile.assert_not_called()

    def test_page_offsets_enabled_only_for_ordinary_comparison(self):
        with patch.object(memory, "isolated_profile"), patch.object(memory, "MemoryServer"), \
                patch.object(windows_memory, "reader") as probe, \
                patch.object(memory, "Sequence", side_effect=RuntimeError("stop before launch")) as seq:
            for browser, options in [("chrome", {}), ("luma", {}), ("luma", dict(next_view=False)),
                                     ("luma", dict(next_view=True)), ("luma", dict(typing="warm")),
                                     ("luma", dict(switch_test=True)), ("luma", dict(reduce_background=True)),
                                     ("luma", dict(switch_test=True, idle=True))]:
                probe.reset_mock()
                with self.subTest(browser=browser, options=options), self.assertRaisesRegex(RuntimeError, "stop"):
                    memory.run(browser, Path("synthetic.exe"), **options)
                self.assertIs(seq.call_args.kwargs["measure_pages"], not options)
                self.assertIs(probe.called, not options)

    def test_compare_alternates_and_excludes_warmup(self):
        modes = []

        def sample(browser, exe, *, reduce_background, switch_test):
            self.assertTrue(switch_test)
            self.assertEqual(browser, "luma")
            modes.append(reduce_background)
            ms = 99 if len(modes) <= 2 else (5 if reduce_background else 3)
            row = {stage: dict(private_bytes=[2, 10, 3], working_set_bytes=[7, 8, 200])
                   for stage in ("one", "eight", "after")}
            return dict(switch_ms=[ms]*14, **row)

        with patch.object(memory_pair, "run", sample), patch("builtins.print"):
            data = memory_pair.compare(Path(__file__), 2)
        self.assertEqual(modes, [True, False, False, True, True, False])
        self.assertEqual(data["summary"]["normal"]["return_ms"]["median"], 3)
        self.assertEqual(data["summary"]["reduced"]["return_ms"]["max"], 5)
        self.assertEqual(data["summary"]["normal"]["private_bytes"]["median"], 3)
        self.assertEqual(data["summary"]["reduced"]["working_set_bytes"]["median"], 8)
        self.assertNotIn("wake_ms", data["summary"]["normal"])
        self.assertNotIn("wake_ms", data["samples"][0])

    def test_idle_alternates_and_measures_only_outward_switches_for_wake(self):
        modes = []
        binary = Path(__file__)

        def sample(browser, exe, *, idle, switch_test):
            self.assertEqual((browser, exe, switch_test), ("luma", binary, True))
            modes.append(idle)
            base = 99 if len(modes) <= 2 else (11 if idle else 7)
            switches = [ms for i in range(7) for ms in (base + i, 1)]
            return dict(switch_ms=switches, **{stage: dict(private_bytes=[2], working_set_bytes=[3])
                                               for stage in ("one", "eight", "after")})

        with patch.object(memory_pair, "run", sample), patch("builtins.print"):
            data = memory_pair.compare(binary, 2, idle=True)
        self.assertEqual(modes, [True, False, False, True, True, False])
        self.assertEqual(set(data["summary"]), {"normal", "paused"})
        self.assertEqual([s["wake_ms"] for s in data["warmup"]], [102, 102])
        self.assertEqual([s["wake_ms"] for s in data["samples"]], [10, 14, 14, 10])
        self.assertEqual(data["summary"]["paused"]["wake_ms"], dict(median=14, min=14, max=14))
        self.assertEqual(data["summary"]["normal"]["wake_ms"]["median"], 10)
        self.assertEqual(data["summary"]["paused"]["return_ms"]["median"], 6)


class WindowsMemoryTest(unittest.TestCase):
    def setUp(self):
        self.process = Mock(pid=42)
        self.read = object.__new__(windows_memory.Reader)
        self.read.open = Mock(return_value=123)
        self.read.close = Mock()

    def test_limited_handle_and_single_ex2_query(self):
        def query(handle, pointer, size):
            self.assertEqual((handle, size), (123, windows_memory.ct.sizeof(windows_memory.Counters)))
            counters = pointer._obj
            counters.cb, counters.PrivateUsage, counters.WorkingSetSize = size, 90, 103
            counters.PrivateWorkingSetSize = 79
            return True

        self.read.query = Mock(side_effect=query)
        self.assertEqual(self.read(self.process), (90, 103, 79))
        self.read.open.assert_called_once_with(0x1000, False, 42)
        self.read.query.assert_called_once()
        self.read.close.assert_called_once_with(123)

    def test_short_read_and_vanished_process_release_handles(self):
        def partial(handle, pointer, size):
            pointer._obj.cb = size - 16
            pointer._obj.WorkingSetSize = 100
            return True

        self.read.query = Mock(side_effect=partial)
        with self.assertRaisesRegex(RuntimeError, "Incomplete"):
            self.read(self.process)
        self.process.is_running.side_effect = [False, True, False]
        for _ in range(2):
            with self.assertRaises(memory.psutil.NoSuchProcess):
                self.read(self.process)
        self.assertEqual(self.read.query.call_count, 2)
        self.assertEqual(self.read.close.call_count, 3)

    def test_unsupported_probe_never_returns_a_zero_counter(self):
        with patch.object(windows_memory, "os", SimpleNamespace(name="nt", getpid=lambda: 42)), \
                patch.object(windows_memory.psutil, "Process", return_value=self.process), \
                patch.object(windows_memory, "Reader") as factory:
            factory.return_value.side_effect = [(100, 50, 0), RuntimeError("short read"), (100, 50, 30)]
            self.assertIsNone(windows_memory.reader.__wrapped__())
            self.assertIsNone(windows_memory.reader.__wrapped__())
            self.assertIs(windows_memory.reader.__wrapped__(), factory.return_value)

    def test_required_ex2_fails_before_launch(self):
        argv = ["memory.py", "--luma", __file__, "--chrome", __file__, "--require-private-working-set"]
        with patch("sys.argv", argv), patch.object(memory, "os", SimpleNamespace(name="nt", environ={})), \
                patch.object(windows_memory, "reader", return_value=None), patch.object(memory, "run") as run, \
                patch("sys.stderr"), self.assertRaises(SystemExit) as exit_code:
            memory.main()
        self.assertEqual(exit_code.exception.code, 2)
        run.assert_not_called()


class SnapshotTest(unittest.TestCase):
    @staticmethod
    def process(*values):
        proc = Mock()
        proc.name.return_value = "Engine.exe"
        proc.memory_info.side_effect = [SimpleNamespace(private=p, rss=r) for p, r in values]
        return proc

    def test_same_process_reads_feed_both_metrics_at_each_offset(self):
        root = self.process((20, 100), (30, 101), (40, 102))
        child = self.process((5, 9), (6, 8), (7, 7))
        root.children.return_value = [child]
        children = set()
        ticks = [0, 0, 0.5, 0.5, 1, 1, 1.5]
        with patch.object(memory.time, "perf_counter", side_effect=ticks), patch.object(memory.time, "sleep"):
            sample = memory.snapshots(root, "engine.exe", children)
        self.assertEqual(sample, dict(elapsed_ms=[500, 1000, 1500], processes=[2, 2, 2],
                                      private_bytes=[25, 36, 47], working_set_bytes=[109, 109, 109]))
        self.assertEqual(children, {child})
        self.assertEqual(root.memory_info.call_count, 3)
        self.assertEqual(child.memory_info.call_count, 3)
        root.children.assert_called_with(recursive=True)

    def test_vanished_renderer_discards_both_partial_totals(self):
        root = self.process((999, 888), (12, 15))
        gone, live = self.process(), self.process((1, 2))
        gone.memory_info.side_effect = memory.psutil.NoSuchProcess(42)
        root.children.side_effect = [[gone], [live]]
        children = set()
        with patch.object(memory, "OFFSETS", [500]), patch.object(memory.time, "sleep"), \
                patch.object(memory.time, "perf_counter", side_effect=[0, 0, 0.5, 0.51]):
            sample = memory.snapshots(root, "engine.exe", children)
        self.assertEqual(sample, dict(elapsed_ms=[510], processes=[2],
                                      private_bytes=[13], working_set_bytes=[17]))
        self.assertEqual(children, {gone, live})
        self.assertEqual(root.memory_info.call_count, 2)

    def test_ex2_tree_retry_discards_all_three_partial_totals(self):
        root, gone, child = self.process(), self.process(), self.process()
        root.children.side_effect = [[gone], [child], [child], [child]]
        read = Mock(side_effect=[(999, 999, 999), memory.psutil.NoSuchProcess(42),
                                 (20, 100, 15), (5, 9, 2), (30, 101, 16), (6, 8, 3),
                                 (40, 102, 17), (7, 7, 1)])
        with patch.object(memory.time, "sleep"), patch.object(memory.time, "perf_counter",
                                                            side_effect=[0, 0, .5, .51, .51, 1, 1, 1.5]):
            sample = memory.snapshots(root, "engine.exe", set(), read)
        self.assertEqual(sample, dict(elapsed_ms=[510, 1000, 1500], processes=[2, 2, 2],
                                      private_bytes=[25, 36, 47], working_set_bytes=[109, 109, 109],
                                      private_working_set_bytes=[17, 19, 18]))
        self.assertEqual([c.args[0] for c in read.call_args_list], [root, gone] + [root, child] * 3)
        self.assertEqual(memory.stage_medians(dict.fromkeys(memory.STAGES, sample), "private_working_set_bytes"),
                         dict(one=18, eight=18, after=18))
        for process in (root, gone, child):
            process.memory_info.assert_not_called()

    def test_ex2_cannot_downgrade_or_emit_an_empty_working_set(self):
        tree = [self.process(), self.process()]
        with self.assertRaisesRegex(RuntimeError, "private working set"):
            memory.tree_totals(tree, lambda _: (30, 20, 0))
        with self.assertRaises(OSError):
            memory.tree_totals(tree, Mock(side_effect=[(30, 20, 5), OSError("unavailable")]))

    def test_stage_medians_and_private_only_reports(self):
        row = {stage: dict(private_bytes=[n, n + 2, n + 1])
               for n, stage in enumerate(("one", "eight", "after"), 1)}
        self.assertEqual(memory.stage_medians(row), dict(one=2, eight=3, after=4))
        for stage in row.values():
            stage["working_set_bytes"] = [20, 8, 10]
        self.assertEqual(memory.stage_medians(row, "working_set_bytes"), dict(one=10, eight=10, after=10))
        with self.assertRaises(ValueError):
            memory.stage_medians(row, "processes")

    def test_background_experiment_is_opt_in_and_luma_only(self):
        self.assertEqual(memory.luma_flags("chrome", False), [])
        self.assertEqual(memory.luma_flags("luma", False), ["--benchmark-memory"])
        self.assertEqual(memory.luma_flags("luma", True), ["--benchmark-memory", "--benchmark-memory-low"])
        with patch.object(memory, "isolated_profile") as profile:
            with self.assertRaisesRegex(ValueError, "Luma-only"):
                memory.run("chrome", Path("synthetic.exe"), reduce_background=True)
            profile.assert_not_called()


class MemoryTest(unittest.TestCase):
    def setUp(self):
        self.seq = Sequence("luma")
        # Synthetic events can finish within one clock tick on a Windows VM.
        # Sequence tests use a deterministic clock. Timing tests override it.
        clock = patch.object(memory.time, "perf_counter_ns", side_effect=range(0, 15000000, 1000000))
        clock.start()
        self.addCleanup(clock.stop)

    def load(self, i, visible=True):
        html = self.seq.page(PATHS[i])
        self.assertIn(self.seq.token.encode(), html)
        self.seq.receive("loaded", layout(i, visible))

    def stage(self, stage, others):
        seq = self.seq
        active = 0 if stage == "one" else 7
        if stage != "after":
            verification = seq.receive("verify/" + stage, layout(active))
            for i in range(others):
                self.assertFalse(seq.complete(stage))
                self.assertIsNone(seq.receive("verify/" + stage, layout(i, False)))
            if seq.switch_test and stage == "eight":
                self.assertTrue(verification.is_set())
            else:
                self.assertIsNone(verification)
        gate = (seq.hold_switch() if seq.switch_test and stage == "eight"
                else seq.receive("hold/" + stage, layout(active)))
        self.assertFalse(gate.is_set())
        self.assertTrue(seq.complete(stage))
        gate.set()
        if stage == "one":
            seq.start_opening()

    def load_tabs(self, hidden=()):
        self.load(0)
        self.stage("one", 0)
        for i in range(1, 8):
            self.load(i, i not in hidden)

    def test_active_verification_waits_for_each_valid_background_report(self):
        self.seq = seq = Sequence("luma", switch_test=True)
        self.load_tabs()
        gate = seq.receive("verify/eight", layout(7))
        for i in range(6):
            self.assertIsNone(seq.receive("verify/eight", layout(i, False)))
        with self.assertRaisesRegex(RuntimeError, "visible"):
            seq.receive("verify/eight", layout(6))
        with self.assertRaisesRegex(RuntimeError, "Unexpected switch"):
            seq.hold_switch()
        with self.assertRaisesRegex(RuntimeError, "Unexpected separate switch"):
            seq.receive("hold/eight", layout(7))
        self.assertFalse(gate.is_set())
        self.assertIsNone(seq.receive("verify/eight", layout(6, False)))
        self.assertTrue(gate.is_set())
        self.assertFalse(seq.complete("eight"))
        self.assertFalse(seq.hold_switch().is_set())
        self.assertTrue(seq.complete("eight"))
        with self.assertRaisesRegex(RuntimeError, "Unexpected switch"):
            seq.hold_switch()

    def switch_handler(self):
        self.seq = seq = Sequence("luma", switch_test=True)
        self.load_tabs()
        for i in range(7):
            seq.receive("verify/eight", layout(i, False))
        handler = object.__new__(memory.Handler)
        handler.server = SimpleNamespace(host="fixture", seq=seq)
        handler.path = f"/{seq.token}/verify/eight"
        body = json.dumps(layout(7)).encode()
        handler.headers = {"Host": "fixture", "Origin": "http://fixture", "Content-Length": str(len(body))}
        handler.rfile, handler.wfile = BytesIO(body), BytesIO()
        handler.send_response, handler.send_header, handler.end_headers = Mock(), Mock(), Mock()
        return handler

    def test_switch_response_is_not_finished_before_the_native_measurements(self):
        handler = self.switch_handler()
        seq = self.seq

        def release(timeout):
            self.assertEqual(handler.wfile.getvalue(), b"ready\n")
            self.assertTrue(seq.complete("eight"))
            return True

        with patch.object(seq.release["eight"], "wait", side_effect=release) as wait:
            handler.do_POST()
        wait.assert_called_once_with(40)
        handler.send_header.assert_any_call("Content-Length", "13")
        self.assertEqual(handler.wfile.getvalue(), b"ready\nresume\n")

    def test_switch_reset_reports_failed_verification_without_waiting_for_native(self):
        handler = self.switch_handler()
        handler.wfile = Mock()
        handler.wfile.write.side_effect = ConnectionResetError(handler.path)
        with patch.object(self.seq.release["eight"], "wait") as wait:
            handler.do_POST()
        wait.assert_not_called()
        self.assertTrue(handler.close_connection)
        self.assertEqual(self.seq.error, "Eight-tab verification response failed at ready (ConnectionResetError)")

    def test_switch_disconnect_after_measurement_reports_resume(self):
        handler = self.switch_handler()
        handler.wfile = Mock()
        handler.wfile.write.side_effect = [6, BrokenPipeError(handler.path)]
        with patch.object(self.seq.release["eight"], "wait", return_value=True):
            handler.do_POST()
        self.assertTrue(handler.close_connection)
        self.assertEqual(self.seq.error, "Eight-tab verification response failed at resume (BrokenPipeError)")

    def test_active_verification_last_replies_immediately(self):
        self.seq = seq = Sequence("luma", switch_test=True)
        self.load_tabs()
        for i in range(7):
            self.assertIsNone(seq.receive("verify/eight", layout(i, False)))
        self.assertTrue(seq.receive("verify/eight", layout(7)).is_set())
        self.assertFalse(seq.release["eight"].is_set())

    def test_timer_starts_between_wait_and_reply(self):
        self.load(0)
        seq = self.seq
        seq.receive("verify/one", layout(0))
        gate = seq.release["one"]
        handler = object.__new__(memory.Handler)
        handler.server = SimpleNamespace(host="fixture", seq=seq)
        handler.path = f"/{seq.token}/hold/one"
        body = json.dumps(layout(0)).encode()
        handler.headers = {"Host": "fixture", "Origin": "http://fixture", "Content-Length": str(len(body))}
        handler.rfile = BytesIO(body)
        handler.reply = Mock(side_effect=lambda: self.assertEqual(seq.open_ticks, [123]))

        def release(timeout):
            self.assertEqual(timeout, 40)
            self.assertTrue(seq.complete("one"))
            self.assertFalse(seq.open_ticks)
            gate.set()
            return True

        with patch.object(gate, "wait", release), patch.object(memory.time, "perf_counter_ns", return_value=123):
            handler.do_POST()
        handler.reply.assert_called_once_with()
        with self.assertRaisesRegex(RuntimeError, "one-tab release"):
            seq.start_opening()

    def test_get_is_recorded_after_validation_and_before_generating_the_reply(self):
        self.load(0)
        self.stage("one", 0)
        seq = self.seq
        handler = object.__new__(memory.Handler)
        handler.server = SimpleNamespace(host="fixture", seq=seq)
        handler.headers, handler.path = {"Host": "other"}, PATHS[1]
        handler.reply, handler.send_error = Mock(), Mock()
        handler.do_GET()
        handler.send_error.assert_called_once_with(403)
        with self.assertRaisesRegex(RuntimeError, "page order"):
            seq.page(PATHS[2])
        self.assertEqual(seq.get_ticks, [])

        def render(marker, config):
            self.assertEqual(seq.get_ticks, [1_000_000])
            self.assertEqual(json.loads(config)["index"], 1)
            return "test"

        handler.headers["Host"] = "fixture"
        with patch.object(memory, "PAGE") as page:
            page.replace.side_effect = render
            handler.do_GET()
        handler.reply.assert_called_once_with(b"test")
        with self.assertRaisesRegex(RuntimeError, "page order"):
            seq.page(PATHS[1])
        self.assertEqual(seq.get_ticks, [1_000_000])

    def test_windowed_samples_require_both_frames_before_reading_ram(self):
        for browser in ("chrome", "luma"):
            memory.time.perf_counter_ns.side_effect = range(0, 15000000, 1000000)
            self.seq = seq = Sequence(browser)
            self.load_tabs()
            self.stage("eight", 7)
            self.stage("after", 0)
            self.stage("finish", 0 if seq.luma else 7)
            if seq.luma:
                self.load(0)
            order = []
            desktop = Mock()
            desktop.wait_window.side_effect = lambda _, name, deadline: order.append(name) or (900, 600)
            with patch.object(memory, "snapshots", side_effect=lambda *_: order.append("read") or {}), \
                    patch.object(seq, "checkpoint", return_value=True):
                result = memory.measure(seq, SimpleNamespace(pid=1), "fixture", set(), desktop=desktop)
            self.assertEqual(result["window_size"], {"one": (900, 600), "eight": (900, 600)})
            self.assertEqual(order, [browser, "read", browser, "read", "read"])

    def test_steps_use_same_clock_and_exclude_restoration_and_later_stages(self):
        offsets = [0, 12, 31, 48, 68, 95, 117, 140]
        gets = [4, 17, 37, 55, 78, 106, 129]
        ticks = [(1 << 60) + us * 1000 for us in sorted(offsets + gets)]
        for browser, switches in [("chrome", False), ("luma", False), ("luma", True)]:
            self.seq = seq = Sequence(browser, switch_test=switches)
            with self.subTest(browser=browser, switches=switches), \
                    patch.object(memory.time, "perf_counter_ns", side_effect=ticks), \
                    patch.object(memory, "snapshots", return_value={}) as snapshots, \
                    patch.object(seq, "checkpoint", return_value=True), \
                    patch.object(Path, "read_bytes", return_value=json.dumps([4] * 14).encode()):
                self.load_tabs(hidden=(2, 6))
                self.stage("eight", 7)
                self.stage("after", 0)
                self.stage("finish", 0 if seq.luma else 7)
                if seq.luma:
                    self.load(0)
                result = memory.measure(seq, SimpleNamespace(pid=1), "fixture", set())
                self.assertEqual(snapshots.call_count, 3)
                self.assertEqual(result["tab_layout_ms"], [n / 1000 for n in offsets[1:]])
                self.assertEqual(result["tab_step_ms"], [0.012, 0.019, 0.017, 0.020, 0.027, 0.022, 0.023])
                self.assertEqual(result["one_to_eight_ms"], 0.14)
                self.assertAlmostEqual(sum(result["tab_step_ms"]), result["one_to_eight_ms"])
                trace = result["tab_trace"]
                self.assertEqual(trace["get_ms"], [n / 1000 for n in gets])
                self.assertEqual(trace["before_get_ms"], [0.004, 0.005, 0.006, 0.007, 0.010, 0.011, 0.012])
                self.assertEqual(trace["after_get_ms"], [0.008, 0.014, 0.011, 0.013, 0.017, 0.011, 0.011])
                self.assertEqual(trace["visibility"], ["visible", "hidden", "visible", "visible",
                                                       "visible", "hidden", "visible"])
                for i, step in enumerate(result["tab_step_ms"]):
                    self.assertAlmostEqual(trace["before_get_ms"][i] + trace["after_get_ms"][i], step)
                    self.assertAlmostEqual(trace["get_ms"][i] + trace["after_get_ms"][i], result["tab_layout_ms"][i])
                self.assertEqual(result.get("switch_ms"), [4] * 14 if switches else None)
                self.assertNotIn("page_phases_ms", result)

    def test_page_clocks_are_local_to_seven_new_pages_only(self):
        for browser in ("chrome", "luma"):
            self.seq = seq = Sequence(browser, measure_pages=True)
            with self.subTest(browser=browser), patch.object(memory.time, "perf_counter_ns",
                                                           side_effect=range(0, 150_000_000, 10_000_000)):
                self.assertIn(b'"measurePage": false', seq.page("/"))
                seq.receive("loaded", layout(0))
                self.stage("one", 0)
                expected = []
                for i in range(1, 8):
                    self.assertIn(b'"measurePage": true', seq.page(PATHS[i]))
                    # Offsets restart on navigation and may decrease between pages.
                    start = 10 - i
                    expected.append(dict(response_end=start, load_start=start + .25,
                                         dom_start=start + .5, layout=start + 9.75))
                    seq.receive("loaded", dict(layout(i), phases=expected[-1]))
                self.stage("eight", 7)
                self.stage("after", 0)
                self.stage("finish", 0 if seq.luma else 7)
                if seq.luma:
                    self.assertIn(b'"measurePage": false', seq.page("/"))
                    with self.assertRaisesRegex(RuntimeError, "unexpected page phases"):
                        seq.receive("loaded", dict(layout(0), phases=expected[0]))
                    seq.receive("loaded", layout(0))
                result = seq.opening_times()
                self.assertEqual(result["page_phases_ms"], expected)
                self.assertEqual(result["tab_trace"]["after_get_ms"], [10] * 7)
                self.assertEqual(result["one_to_eight_ms"], 140)
                seq.page_phases.pop()
                with self.assertRaisesRegex(RuntimeError, "Incomplete page phases"):
                    seq.opening_times()

    def test_bad_page_offsets_cannot_complete_a_load(self):
        self.seq = seq = Sequence("luma", measure_pages=True)
        self.load(0)
        self.stage("one", 0)
        seq.page(PATHS[1])
        good = dict(response_end=4, load_start=4, dom_start=4, layout=4.75)
        with self.assertRaisesRegex(RuntimeError, "Missing"):
            seq.receive("loaded", layout(1))
        for bad in [None, [], {}, dict(good, extra=2), dict(good, response_end=True),
                    dict(good, dom_start=float("nan")), dict(good, layout=float("inf")),
                    dict(good, load_start=3), dict(good, load_start=4.1),
                    dict(good, response_end=-1), dict(good, dom_start=3), dict(good, layout=4),
                    dict(good, layout=39000), dict(good, layout=6.1)]:
            with self.subTest(phases=bad), patch.object(memory.time, "perf_counter_ns", return_value=2_000_000), \
                    self.assertRaisesRegex(RuntimeError, "page phases|GET interval"):
                seq.receive("loaded", dict(layout(1), phases=bad))
        self.assertEqual((seq.loaded, seq.open_ticks, seq.page_phases), ([0], [0], []))
        seq.receive("loaded", dict(layout(1), phases=good))
        self.assertEqual(seq.page_phases, [good])

    def test_reject_missing_release_and_nonmonotone_or_incomplete_timings(self):
        self.load(0)
        with self.assertRaises(RuntimeError):
            self.seq.start_opening()
        with patch.object(memory.time, "perf_counter_ns", side_effect=[100, 100, 103, 102, 103]):
            self.stage("one", 0)
            with self.assertRaisesRegex(RuntimeError, "GET timing"):
                self.seq.page(PATHS[1])
            self.assertEqual(self.seq.get_ticks, [])
            self.seq.page(PATHS[1])
            with self.assertRaisesRegex(RuntimeError, "layout"):
                self.seq.receive("loaded", dict(layout(1), rows=0))
            with self.assertRaisesRegex(RuntimeError, "visibility"):
                self.seq.receive("loaded", dict(layout(1), visibility="unknown"))
            for _ in range(2):
                with self.assertRaisesRegex(RuntimeError, "timing"):
                    self.seq.receive("loaded", layout(1))
        self.assertEqual(self.seq.loaded, [0])
        self.assertEqual(self.seq.open_visibility, [])
        with self.assertRaisesRegex(RuntimeError, "Incomplete tab timings"):
            self.seq.opening_times()

    def test_summary_excludes_warmup_and_keeps_browser_order(self):
        def sample(browser, exe):
            values = {stage: dict(private_bytes=[1], working_set_bytes=[2]) for stage in ("one", "eight", "after")}
            return dict(one_to_eight_ms=next(times), **values)

        times = iter([999, 888, 30, 22, 18, 10])
        with TemporaryDirectory() as temp:
            output = Path(temp) / "result.json"
            argv = ["memory.py", "--pairs", "2", "--luma", __file__, "--chrome", __file__, "--output", str(output)]
            with patch("sys.argv", argv), patch.object(memory, "os", SimpleNamespace(name="nt", environ={})), \
                    patch.object(windows_memory, "reader", return_value=None), \
                    patch.object(memory, "run", side_effect=sample), patch("builtins.print"):
                memory.main()
            result = json.loads(output.read_bytes())
        self.assertEqual([s["browser"] for s in result["samples"]], ["luma", "chrome", "chrome", "luma"])
        self.assertEqual(result["summary"]["luma"]["one_to_eight_ms"], dict(median=20, min=10, max=30))
        self.assertEqual(result["summary"]["chrome"]["one_to_eight_ms"], dict(median=20, min=18, max=22))

    def test_slow_report_is_not_a_completed_stage(self):
        self.load_tabs()
        self.seq.receive("hold/eight", layout(7))
        for i in [7, 0, 1, 3, 4, 5, 6]:
            self.seq.receive("verify/eight", layout(i, i == 7))
        self.assertFalse(self.seq.complete("eight"))
        self.assertEqual(self.seq.stopped("eight", "page reports", True),
                         "Deadline at eight waiting for page reports, loads=8, held=True, "
                         "verified=[0, 1, 3, 4, 5, 6, 7]")
        self.seq.receive("verify/eight", layout(2, False))
        self.assertTrue(self.seq.complete("eight"))
        self.assertEqual(self.seq.stopped("eight", "native checkpoint", False),
                         "Browser exit at eight waiting for native checkpoint, loads=8, held=True, "
                         "verified=[0, 1, 2, 3, 4, 5, 6, 7]")

    def test_prepared_browser_order_and_medians(self):
        from itertools import permutations
        import prepared_tabs as trial

        runs = [dict(browser=name, round=i, metrics=dict.fromkeys(trial.METRICS, i))
                for i, order in enumerate(permutations(trial.BROWSERS), 1) for name in order]
        self.assertEqual(trial.summarize(runs)["prepared"]["eight_mib"], 3.5)
        for invalid in (runs[:-1], runs[::-1], runs + runs[:1]):
            with self.assertRaises(ValueError):
                trial.summarize(invalid)

    def test_prepared_browser_comparison_rejects_mixed_trials(self):
        for options in [dict(wake=True), dict(idle=True), dict(next_view=False), dict(typing="warm"),
                        dict(switch_test=True), dict(reduce_background=True)]:
            with self.assertRaises(ValueError):
                memory.run("luma", None, prepared=True, **options)
        with self.assertRaises(ValueError):
            memory.run("chrome", None, prepared=True)

    def test_wake_requires_the_next_view_pair_without_other_experiments(self):
        for on in (False, True):
            expected = ["--benchmark-memory", "--benchmark-wake-warm" if on else "--benchmark-wake"]
            self.assertEqual(memory.luma_flags("luma", False, next_view=on, wake=True), expected)
        for options in [{}, dict(next_view=True, idle=True), dict(next_view=False, switch_test=True),
                        dict(next_view=True, typing="warm"), dict(next_view=1)]:
            with self.assertRaises(ValueError):
                memory.luma_flags("luma", False, wake=True, **options)
        with self.assertRaises(ValueError):
            memory.luma_flags("chrome", False, next_view=True, wake=True)

    def test_checkpoint_retries_only_transient_sharing_conflicts(self):
        with TemporaryDirectory() as name, patch.object(memory.time, "sleep") as sleep:
            folder = Path(name)
            (folder / "benchmark-memory-one").touch()
            with patch.object(Path, "read_bytes", side_effect=[PermissionError(), b"[2]"]):
                self.assertTrue(self.seq.checkpoint(folder, "one"))
            sleep.assert_called_once_with(0.01)
            with patch.object(Path, "read_bytes", side_effect=PermissionError()) as read:
                with self.assertRaises(PermissionError):
                    self.seq.checkpoint(folder, "one")
                self.assertEqual(read.call_count, 4)
            with patch.object(Path, "read_bytes", return_value=b"[") as read:
                with self.assertRaises(json.JSONDecodeError):
                    self.seq.checkpoint(folder, "one")
                read.assert_called_once_with()
            self.assertEqual(self.seq.ids, [2])

    def test_multiple_tabs_reload_one(self):
        self.load_tabs()
        self.stage("eight", 7)
        self.stage("after", 0)
        self.stage("finish", 0)
        self.load(0)
        self.assertEqual(self.seq.loaded, list(range(8)) + [0])
        with self.assertRaises(RuntimeError):
            self.load(0)

    def test_control_retains_all_pages(self):
        self.seq = Sequence("chrome")
        self.load_tabs()
        self.stage("eight", 7)
        self.stage("after", 0)
        self.stage("finish", 7)
        with self.assertRaises(RuntimeError):
            self.load(0)

    def test_reject_early_or_duplicate_events_and_bad_layout(self):
        self.load(0)
        for event, info in [("loaded", layout(0)), ("hold/eight", layout(0)),
                            ("verify/one", layout(0, False)), ("verify/one", dict(layout(0), rows=1))]:
            with self.assertRaises(RuntimeError):
                self.seq.receive(event, info)
        with self.assertRaises(RuntimeError):
            self.seq.page(PATHS[1])
        self.seq.receive("verify/one", layout(0))
        with self.assertRaises(RuntimeError):
            self.seq.receive("verify/one", layout(0))

    def test_missing_or_changed_tab_identity(self):
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            self.assertFalse(self.seq.checkpoint(folder, "one"))
            (folder / "benchmark-memory-one").write_text("[2]")
            self.assertTrue(self.seq.checkpoint(folder, "one"))
            (folder / "benchmark-memory-eight").write_text("[2,3,4,5,6,7,8,9]")
            self.assertTrue(self.seq.checkpoint(folder, "eight"))
            for ids in ["[2,3,4,5,7,6,8,9]", "[2,3,4,5,6,7,8,8]", "[2]"]:
                (folder / "benchmark-memory-released").write_text(ids)
                with self.assertRaises(RuntimeError):
                    self.seq.checkpoint(folder, "released")


if __name__ == "__main__":
    unittest.main()
