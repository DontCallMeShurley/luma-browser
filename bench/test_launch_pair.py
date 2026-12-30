"""Offline paired launch checks using synthetic inputs and a mock process runner."""
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import compare
import launch_pair


PHASES = dict(profile_ready=0.5, engine_start=1, frame_ready=2, engine_ready=3,
              page_controller=4, page_nav=5, shell_controller=6, shell_nav=7,
              page_complete=8, shell_ready=9, shell_layout=10)


class PairTest(unittest.TestCase):
    def setUp(self):
        folder = self.enterContext(TemporaryDirectory())
        self.builds = {name: Path(folder) / (name + ".exe") for name in launch_pair.VARIANTS}
        for name, path in self.builds.items():
            path.write_bytes(name.encode())
        self.calls = []
        self.enterContext(patch.object(compare, "run", side_effect=self.simulate))
        self.enterContext(patch.object(launch_pair, "print", create=True))

    def simulate(self, browser, exe, profile):
        self.assertEqual(browser, "luma")
        self.assertEqual(exe, self.builds[exe.stem])
        pair = len(self.calls) // 2
        self.calls.append((exe.stem, profile))
        times = {"baseline": [999, 20, 21, 22], "candidate": [888, 19, 21, 24]}
        return dict(startup_ms=times[exe.stem][pair], page_ms=15, phases_ms=PHASES,
                    dom_ms=12, script_ms=3, private_mib=180, page_fcp_from_navigation_ms=None,
                    scratch_path=str(exe))

    def test_relaunch_profiles_order_and_wins(self):
        result = launch_pair.measure(self.builds, 3)
        self.assertEqual(result["mode"], "relaunch")
        self.assertEqual([name for name, _ in self.calls], ["candidate", "baseline", "baseline", "candidate"] * 2)
        profiles = dict(self.calls)
        self.assertNotEqual(profiles["baseline"].folder, profiles["candidate"].folder)
        for name, profile in self.calls:
            self.assertEqual(profile.name, "luma")
            self.assertIs(profiles[name], profile)
            self.assertFalse(Path(profile.folder).exists())
        self.assertEqual([s["pair"] for s in result["warmup"]], [0, 0])
        self.assertEqual([s["pair"] for s in result["samples"]], [1, 1, 2, 2, 3, 3])
        self.assertEqual(result["summary"]["candidate"]["startup_ms"], dict(median=21, min=19, max=24))
        self.assertEqual(result["wins"]["startup_ms"], dict(baseline=[3], candidate=[1], tie=[2]))
        self.assertEqual(result["wins"]["page_ms"]["tie"], [1, 2, 3])
        self.assertEqual(result["binary_sha256"]["baseline"], hashlib.sha256(b"baseline").hexdigest())
        text = json.dumps(result, allow_nan=False)
        self.assertNotIn("scratch_path", text)
        self.assertNotIn(".exe", text)
        self.assertNotIn("LumaCheck-", text)

    def test_fresh_also_warms_up_and_preserves_raw_times(self):
        result = launch_pair.measure(self.builds, 2, fresh=True)
        self.assertEqual(result["mode"], "fresh")
        self.assertEqual(len(self.calls), 6)
        self.assertTrue(all(profile is None for _, profile in self.calls))
        self.assertEqual([s["startup_ms"] for s in result["warmup"]], [888, 999])
        row = result["samples"][0]
        self.assertEqual(row["phases_ms"], PHASES)
        self.assertEqual(row["startup_minus_page_ms"], 5)
        self.assertEqual(row["shell_nav_to_ready_ms"], 2)
        self.assertEqual(row["shell_nav_to_layout_ms"], 3)
        self.assertEqual(row["shell_ready_to_layout_ms"], 1)
        self.assertEqual(row["page_nav_to_complete_ms"], 3)
        self.assertEqual(result["summary"]["candidate"]["startup_ms"]["median"], 20)

    def test_require_complete_phases_and_both_gates(self):
        row = self.simulate("luma", self.builds["baseline"], None)
        for change in [dict(phases_ms=None), dict(phases_ms={}), dict(phases_ms=dict(PHASES, extra=1)),
                       dict(startup_ms=14), dict(page_ms=float("nan"))]:
            with self.subTest(change=change), patch.object(compare, "run", return_value=dict(row, **change)):
                with self.assertRaises(ValueError):
                    launch_pair.measure(self.builds, 1, fresh=True)

    def test_abort_if_executable_changes_or_launch_fails(self):
        with patch.object(launch_pair, "hashes", side_effect=[{"baseline": "v1"}, {"baseline": "v2"}]):
            with self.assertRaisesRegex(RuntimeError, "changed"):
                launch_pair.measure(self.builds, 1)
        with patch.object(compare, "run", side_effect=TimeoutError("missing marker")) as run:
            with self.assertRaises(TimeoutError):
                launch_pair.measure(self.builds, 1)
            self.assertEqual(run.call_count, 1)
            self.assertFalse(Path(run.call_args.args[2].folder).exists())


if __name__ == "__main__":
    unittest.main()
