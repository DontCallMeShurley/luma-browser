"""Offline paired launch checks using synthetic inputs and a mock process runner."""
from contextlib import ExitStack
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
        self.assertNotIn("library", result)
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
        self.assertNotIn("library", result)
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

    def simulate_populated(self, browser, exe, profile):
        profile.prepare()
        primary = profile.path / "library.json"
        recovery = profile.path / "library.recovery.json"
        data = json.loads(primary.read_bytes())
        if profile.identity is None:
            self.assertFalse(recovery.exists())
            self.assertIs(data["show_bar"], True)
            for key, kind, count in (("stars", "bookmark", 5000), ("history", "history", 400), ("pins", "pin", 8)):
                self.assertEqual(len(data[key]), count)
                for i, row in enumerate(data[key]):
                    self.assertEqual(row, dict(title=f"{kind} {i}", url=f"https://library-{i}.invalid/{kind}",
                                               time=1700000000+i,
                                               folders=["Reading", f"Travel {i%48}"] if key == "stars" else []))
            for pin in data["pins"]:
                del pin["folders"]  # The native serializer skips empty paths.
            recovery.write_text(json.dumps(dict(data, history=[])), encoding="utf-8")
            data["history"].pop()
            primary.write_text(json.dumps(data), encoding="utf-8")
            default = profile.path / "WebView2/EBWebView/Default"
            default.mkdir(parents=True)
            (default / "Preferences").write_bytes(b"{}")
        else:
            self.assertEqual(len(data["history"]), 399, "Profile unexpectedly reseeded")
        for marker in (compare.SHELL, compare.PHASES):
            (profile.path / marker).touch(exist_ok=False)
        profile.check()
        return self.simulate(browser, exe, profile)

    def test_populated_seeds_once_per_profile(self):
        with patch.object(compare, "run", side_effect=self.simulate_populated):
            result = launch_pair.measure(self.builds, 2, populated=True)
        self.assertEqual(result["mode"], "populated")
        self.assertEqual(result["library"], dict(bookmarks=5000, history=400, pins=8, show_bar=True,
                                                 recovery_history=0))
        self.assertEqual([name for name, _ in self.calls], ["candidate", "baseline", "baseline",
                                                            "candidate", "candidate", "baseline"])
        self.assertEqual(len({profile.path for _, profile in self.calls}), 2)
        self.assertTrue(all(not profile.path.exists() for _, profile in self.calls))
        self.assertNotIn(".invalid", json.dumps(result))

    def test_populated_rejects_fresh_and_missing_recovery_on_measured_launch(self):
        with self.assertRaises(ValueError):
            launch_pair.measure(self.builds, 1, fresh=True, populated=True)
        self.assertFalse(self.calls)

        def remove_recovery(browser, exe, profile):
            row = self.simulate_populated(browser, exe, profile)
            if len(self.calls) == 3:
                (profile.path / "library.recovery.json").unlink()
            return row

        with patch.object(compare, "run", side_effect=remove_recovery), self.assertRaisesRegex(ValueError, "recovery"):
            launch_pair.measure(self.builds, 1, populated=True)
        self.assertEqual(len(self.calls), 3)
        self.assertTrue(all(not profile.path.exists() for _, profile in self.calls))

    def test_populated_rejects_invalid_library_or_recovery(self):
        with ExitStack() as stack, patch.dict(launch_pair.POPULATION, bookmarks=2, history=1, pins=2):
            profile = launch_pair.PopulatedProfile("luma", stack)
            profile.prepare()
            primary = profile.path / "library.json"
            recovery = profile.path / "library.recovery.json"
            data = dict(json.loads(primary.read_bytes()), history=[])
            valid = json.dumps(data)
            recovery.write_text(valid, encoding="utf-8")
            profile.validate()
            changes = [dict(show_bar=False), dict(history=None), dict(stars=data["stars"][::-1]),
                       dict(pins=data["pins"][::-1]), dict(stars=[None]), dict(pins=[])]
            for key in ("title", "url", "folders"):
                changes.append(dict(stars=[dict(data["stars"][0], **{key: "changed"}), data["stars"][1]]))
            for path in (primary, recovery):
                path.unlink()
                with self.assertRaises(ValueError):
                    profile.validate()
                for body in ["{", "[]", "{}"] + [json.dumps(dict(data, **change)) for change in changes]:
                    path.write_text(body, encoding="utf-8")
                    with self.subTest(file=path.name, body=body), self.assertRaises(ValueError):
                        profile.validate()
                path.write_text(valid, encoding="utf-8")
            recovery.write_text(json.dumps(dict(data, history=data["pins"])), encoding="utf-8")
            with self.assertRaises(ValueError):
                profile.validate()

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
