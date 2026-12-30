"""Offline checks for the multi-tab workload. No browser launches."""
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import memory
import memory_pair
from memory import PATHS, Sequence


def layout(i, visible=True):
    return dict(rows=1500, height=30000, cell=400, index=i,
                visibility="visible" if visible else "hidden")


class SwitchTest(unittest.TestCase):
    def test_luma_only_and_layout_protocol(self):
        with self.assertRaises(ValueError):
            Sequence("chrome", switch_test=True)
        self.assertIn(b'"switchTest": true', Sequence("luma", switch_test=True).page("/"))
        self.assertIn(b'"switchTest": false', Sequence("chrome").page("/"))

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

    def load(self, i):
        html = self.seq.page(PATHS[i])
        self.assertIn(self.seq.token.encode(), html)
        self.seq.receive("loaded", layout(i))

    def stage(self, stage, others):
        seq = self.seq
        active = 0 if stage == "one" else 7
        gate = seq.receive("hold/" + stage, layout(active))
        self.assertFalse(gate.is_set())
        if stage != "after":
            seq.receive("verify/" + stage, layout(active))
            for i in range(others):
                self.assertFalse(seq.complete(stage))
                seq.receive("verify/" + stage, layout(i, False))
        self.assertTrue(seq.complete(stage))
        gate.set()

    def load_tabs(self):
        self.load(0)
        self.stage("one", 0)
        for i in range(1, 8):
            self.load(i)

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
