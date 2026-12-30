"""Exercise paired visit timing with synthetic clocks. No browsers or network."""
from pathlib import Path
import unittest
from unittest.mock import Mock, patch

import navigation
import navigation_pair as pilot


class TimingTest(unittest.TestCase):
    def setUp(self):
        self.sleep = self.enterContext(patch.object(pilot.time, "sleep"))

    def test_coarse_polling_brackets_last_absent_start_and_first_present_end(self):
        path, done = Mock(), Mock()
        done.is_set.return_value = False
        path.is_file.side_effect = [False, False, True]
        ticks = [10.001, 10.002, 10.017, 10.020, 10.036, 10.037]
        with patch.object(pilot.time, "perf_counter", side_effect=ticks):
            self.assertEqual(pilot.observe(path, 10, done), (17, 37))
        self.assertEqual(self.sleep.call_count, 2)
        self.sleep.assert_called_with(pilot.POLL_MS / 1000)

    def test_immediate_hit_or_cancelled(self):
        path, done = Mock(), Mock()
        done.is_set.return_value = False
        path.is_file.return_value = True
        with patch.object(pilot.time, "perf_counter", side_effect=[10.005, 10.006]):
            self.assertEqual(pilot.observe(path, 10, done), (0, 6))
        self.sleep.assert_not_called()
        done.is_set.return_value = True
        with self.assertRaisesRegex(ValueError, "interrupted"):
            pilot.observe(path, 10, done)

    def test_timeout_and_bad_clocks(self):
        path, done = Mock(), Mock()
        path.is_file.return_value = done.is_set.return_value = False
        ticks = [10, 10, 10.001, 10 + pilot.TIMEOUT_MS / 1000]
        with patch.object(pilot.time, "perf_counter", side_effect=ticks):
            with self.assertRaisesRegex(ValueError, "Timed out"):
                pilot.observe(path, 10, done)
        self.sleep.assert_called_once()
        with patch.object(pilot.time, "perf_counter", side_effect=[10.002, 10.001]):
            with self.assertRaisesRegex(ValueError, "Invalid marker"):
                pilot.observe(path, 10, done)
        for end in [10, 9, float("nan"), float("inf")]:
            with self.assertRaises(ValueError):
                pilot.elapsed_ms(10, end)

    def test_release_excludes_settling_and_rejects_stale_marker(self):
        worker = Mock()
        worker.submit.return_value.result.return_value = (4, 9)
        seq = pilot.Sequence(worker)
        seq.profile = Path("synthetic")
        seq.done.wait = Mock(return_value=False)
        first = dict(step=0, run=seq.token, type="navigate", valid=True, prior="",
                     origin=50000, elapsed=6, loaded=3)
        seq.layout(first, 10)
        with patch.object(Path, "is_file", return_value=True), \
                patch.object(Path, "exists", return_value=False) as exists, \
                patch.object(pilot.time, "perf_counter", return_value=10.22) as clock:
            seq.settle()
            self.assertEqual(seq.layout_ms, [])
            self.assertEqual(seq.visit_ms, [])
            worker.submit.assert_called_once_with(pilot.observe, seq.profile / "benchmark-visit-1",
                                                  10.22, seq.done)
            seq.layout(dict(first, step=1, prior=f"{seq.token}:1:50230", origin=50231), 10.232)
            clock.return_value = 10.452
            seq.settle()
            self.assertEqual((seq.timings, seq.layout_ms, seq.visit_ms), ([7], [12], [9]))
            self.assertEqual(seq.visit_lower_ms, [4])
            self.assertEqual(seq.released, 10.452)
            exists.return_value = True
            with self.assertRaisesRegex(ValueError, "Premature"):
                seq.settle()

    def test_alternation_warmup_and_per_click_maximum(self):
        calls = []
        base = [900, 20, 22, 24, 40, 50, 60]
        candidate = [999, 30, 22, 20, 41, 45, 59]

        def fake_launch(name, exe, row, seq, handler, flag):
            self.assertEqual((name, handler, flag), ("luma", navigation.Handler, "--benchmark-visits"))
            n = (base if exe == "A" else candidate)[len(calls) // 2]
            calls.append(exe)
            seq.timings = [2] * 8
            seq.layout_ms = [n + 3, n + 13] * 4
            seq.visit_lower_ms = [n + 9, 0] * 4
            seq.visit_ms = [n + 17, n + 7] * 4
            seq.extra_waits = [0] * 9
            row["shutdown"] = "browser"

        builds = {"baseline": "A", "candidate": "B"}
        with patch.object(navigation, "launch", fake_launch), patch.object(pilot, "hashes", return_value={}), \
                patch.object(pilot, "print", create=True):
            for count in [0, 1, 3]:
                with self.assertRaises(ValueError):
                    pilot.compare(builds, count)
            result = pilot.compare(builds, 6)
        self.assertEqual("".join(calls), "BA" + "ABBA" * 3)
        self.assertEqual([s["pair"] for s in result["warmup"]], [0, 0])
        self.assertEqual(len(result["samples"]), 12)
        self.assertEqual(result["samples"][0]["both_ms"], [37, 33] * 4)
        self.assertEqual(result["samples"][0]["both_lower_ms"], [29, 33] * 4)
        self.assertEqual(result["samples"][0]["median_interval_ms"]["both_ms"], dict(lower=31, upper=35))
        self.assertEqual(result["median_interval_ms"]["baseline"]["visit_ms"], dict(lower=20.5, upper=44))
        self.assertEqual(result["median_interval_ms"]["baseline"]["both_ms"], dict(lower=43, upper=47))
        self.assertEqual(result["median_interval_ms"]["candidate"]["both_ms"], dict(lower=46.5, upper=50.5))
        self.assertEqual(result["summary"]["baseline"]["both_ms"], dict(median=47, min=35, max=75))
        self.assertEqual(result["summary"]["candidate"]["both_ms"]["median"], 50.5)
        self.assertEqual(result["wins"]["both_ms"], dict(baseline=[1, 4], candidate=[3, 5, 6], tie=[2]))
        self.assertEqual(result["wins"]["navigation_ms"]["tie"], list(range(1, 7)))


if __name__ == "__main__":
    unittest.main()
