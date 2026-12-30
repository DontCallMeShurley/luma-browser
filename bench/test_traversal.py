"""Offline traversal protocol checks. No sockets, browser processes or real profiles."""
import json
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import cache_trial
import navigation
import traversal


class TraversalTest(unittest.TestCase):
    def setUp(self):
        self.seq = traversal.Sequence()
        self.seq.done.wait = Mock(return_value=False)

    def report(self, restored=False, fetch=True):
        s = self.seq
        step, page = s.step, traversal.PAGES[s.step]
        if fetch:
            body = s.page(traversal.PATHS[step])
            self.assertIn(s.token.encode(), body)
            self.assertIn(f"Local traversal {page}".encode(), body)
            self.assertNotIn(b"NEXT_PATH", body)
        start = 1000 if not step else s.previous + 225
        origin = s.origins[page] if restored else start + 1
        return dict(run=s.token, path=traversal.PATHS[step], valid=True,
                    prior=f"{s.token}:{step}:{start}" if step else None,
                    key=f"entry-{page}", index=page, length=min(step + 1, 5),
                    restored=restored, type="navigate" if step < 5 or restored else "back_forward",
                    origin=origin, elapsed=start + step + 4 - origin, loaded=2)

    def accept(self, data):
        self.seq.layout(data, getattr(self.seq, "released", 0) + 0.025)
        self.seq.settle(traversal.PATHS)

    def seed(self):
        for _ in range(5):
            self.accept(self.report())

    def test_development_cache_flag_is_isolated_and_counterbalanced(self):
        for name, flag in [("chrome", "--benchmark-traversal"), ("luma", "--benchmark-navigation")]:
            with self.assertRaises(ValueError):
                navigation.launch(name, None, {}, None, None, flag, cache_trial=True)

        def sample(name, exe, row, *, cache_trial):
            self.assertEqual(name, "luma")
            self.assertEqual(row["browser"] == "experimental", cache_trial)
            value = 500 if not row["pair"] else 2 if cache_trial else 10
            for prefix in ("", "back_", "forward_"):
                row[prefix + "median_ms"] = value
                row[prefix + "restores"] = 0

        with patch.object(traversal, "run", sample), patch("builtins.print"):
            data = cache_trial.experiment(Path(__file__), 2)
        self.assertEqual([r["browser"] for r in data["warmup"]], ["experimental", "default"])
        self.assertEqual([r["browser"] for r in data["samples"]],
                         ["default", "experimental", "experimental", "default"])
        self.assertEqual(data["summary"]["default"]["combined"]["median_ms"], 10)
        self.assertEqual(data["summary"]["experimental"]["combined"]["median_ms"], 2)

    def test_mixed_traversal(self):
        self.seed()
        s = self.seq
        for i in range(8):
            self.accept(self.report(restored=i % 2 == 0, fetch=i % 2 == 1))
        s.finish()
        self.assertEqual(s.timings, list(range(9, 17)))
        self.assertEqual(s.restored, [True, False] * 4)
        self.assertEqual(s.fetched, [False, True] * 4)
        self.assertEqual(s.extra_waits, [0] * 13)
        with self.assertRaises(ValueError):
            s.finish()

    def test_restore_diagnostics_are_optional_and_never_decide_restores(self):
        self.seed()
        cases = [
            ("unsupported", "unsupported", []),
            (None, "null", []),
            ([], "empty", []),
            (["masked", "unload-listener"], "reported", ["masked", "unload-listener"]),
            (["private", {"url": "private"}, "fetch", "masked", "lock"],
             "reported", ["other", "other", "fetch", "masked"]),
            ({"children": ["private"]}, "unavailable", []),
            ("restored", "unavailable", []),
            (["unload-listener"], "restored", []),
        ]
        for i, (value, status, reasons) in enumerate(cases):
            data = self.report(restored=i == 7, fetch=False)
            self.accept(dict(data, notRestoredReasons=value))
            self.assertEqual(self.seq.diagnostics[i], dict(status=status, reasons=reasons))
        self.seq.finish()
        self.assertEqual(self.seq.timings, list(range(9, 17)))
        self.assertEqual(self.seq.restored, [False] * 7 + [True])
        self.assertNotIn("private", json.dumps(self.seq.diagnostics))

    def test_reason_budget_fits_layout_report(self):
        self.assertNotIn(b"REASON_CODES", traversal.PAGE)
        self.assertNotIn(b"REASON_LIMIT", traversal.PAGE)
        self.seed()
        longest = max(traversal.REASON_CODES, key=len)
        self.assertIn(longest.encode(), traversal.PAGE)
        data = dict(self.report(), key="k" * 128, origin=1730000000000.123,
                    notRestoredReasons=[longest] * traversal.REASON_LIMIT)
        self.assertLess(len(json.dumps(data).encode()), 1024)

    def test_restores_use_most_recent_document_origin(self):
        self.seed()
        old = self.seq.origins[3]
        self.accept(self.report())
        for _ in range(5):
            self.accept(self.report(restored=True, fetch=False))
        self.assertNotEqual(self.seq.origins[3], old)
        data = self.report(restored=True, fetch=False)
        data.update(origin=old, elapsed=data["elapsed"] + self.seq.origins[3] - old)
        with self.assertRaisesRegex(ValueError, "clock"):
            self.accept(data)

    def test_reject_wrong_setup_order_and_overlapping_layouts(self):
        s = self.seq
        for action in (s.finish, lambda: s.page("/step/1"), lambda: self.accept(self.report(fetch=False))):
            with self.assertRaises(ValueError):
                action()
        data = self.report()
        with self.assertRaises(ValueError):
            s.page("/")
        s.layout(data, 1)
        with self.assertRaises(ValueError):
            s.layout(data, 1)
        s.settle(traversal.PATHS)
        with self.assertRaisesRegex(ValueError, "fresh history entry"):
            self.accept(dict(self.report(), key="entry-0"))

    def test_reject_bad_traversals(self):
        cases = [
            dict(run="wrong"), dict(path="/step/4"), dict(key="entry-4"), dict(index=4),
            dict(length=6), dict(length=4), dict(type="navigate"), dict(type="reload"),
            dict(restored=True), dict(valid=False), dict(prior="bad"), dict(restored=1),
            dict(loaded=0), dict(elapsed=float("inf")), dict(elapsed=100), dict(origin=1),
        ]
        for changes in cases:
            with self.subTest(changes=changes):
                self.setUp()
                self.seed()
                data = self.report()
                with self.assertRaises(ValueError):
                    self.accept(dict(data, **changes))

    def test_reject_skipped_handoff_and_unsettled_time(self):
        for ordinal, delta in [(6, 225), (5, 217)]:
            self.setUp()
            self.seed()
            s = self.seq
            data = self.report()
            data["prior"] = f"{s.token}:{ordinal}:{s.previous + delta}"
            with self.assertRaises(ValueError):
                self.accept(data)

    def test_missing_or_premature_profile_markers(self):
        for present, problem in [({"benchmark-shell-ready"}, "Missing"),
                                 ({"benchmark-visit-0"}, "Missing"),
                                 ({"benchmark-visit-0", "benchmark-shell-ready", "benchmark-visit-1"},
                                  "Premature")]:
            self.setUp()
            s = self.seq
            s.profile = traversal.HERE
            with patch.object(traversal.Path, "is_file", lambda p: p.name in present), \
                    patch.object(traversal.Path, "exists", lambda p: p.name in present), \
                    patch.object(navigation.time, "perf_counter", side_effect=[0, 3]), \
                    self.assertRaisesRegex(ValueError, problem):
                self.accept(self.report())
            self.assertEqual(s.step, 0)

    def test_both_runners_and_process_summaries(self):
        def simulate(name, exe, row, seq, handler, flag):
            self.assertEqual(name, "luma")
            self.assertIs(handler, traversal.Handler if hasattr(seq, "restored") else navigation.Handler)
            if handler is navigation.Handler:
                self.assertEqual(flag, "--benchmark-visits")
                seq.timings.extend(range(1, 9))
                return
            self.assertEqual(flag, "--benchmark-traversal")
            self.seq = seq
            seq.done.wait = Mock(return_value=False)
            self.seed()
            for i in range(8):
                self.accept(self.report(restored=i < 3, fetch=i >= 3))
            seq.finish()

        with patch.object(navigation, "launch", side_effect=simulate):
            original = {}
            navigation.run("luma", "fake", original)
            self.assertEqual(original, dict(navigation_ms=list(range(1, 9)), median_ms=4.5, extra_wait_ms=[]))
            row = dict(pair=1, browser="luma")
            traversal.run("luma", "fake", row)
        self.assertEqual([row[k] for k in ("median_ms", "back_median_ms", "forward_median_ms")],
                         [12.5, 10.5, 14.5])
        self.assertEqual(row["not_restored_reasons"],
                         [dict(status="restored", reasons=[])] * 3 +
                         [dict(status="unavailable", reasons=[])] * 5)
        other = dict(row, pair=2, median_ms=14.5)
        summary = traversal.summarize([row, other, dict(row, browser="chrome")], "luma")
        self.assertEqual(summary["combined"], dict(median_ms=13.5, min_ms=12.5, max_ms=14.5, restores=6))
        self.assertEqual(summary["back"]["restores"], 6)
        self.assertEqual(summary["forward"]["restores"], 0)


if __name__ == "__main__":
    unittest.main()
