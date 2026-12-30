"""Offline checks for the multi-tab workload. No browser launches."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from memory import PATHS, Sequence


def layout(i, visible=True):
    return dict(rows=1500, height=30000, cell=400, index=i,
                visibility="visible" if visible else "hidden")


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
