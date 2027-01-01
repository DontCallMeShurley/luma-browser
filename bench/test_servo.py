"""Validation of the three-arm design, separate from native smoke tests."""
from collections import Counter
from pathlib import Path
import unittest
from unittest.mock import Mock, patch

import compare
import servo_compare as trial


class Design(unittest.TestCase):
    def test_each_browser_occupies_each_slot_twice(self):
        order = trial.plan(6)
        self.assertEqual(len(set(order)), 6)
        for column in zip(*order):
            self.assertEqual(Counter(column), dict(luma=2, servo=2, chrome=2))
        for n in (0, 1, 7):
            with self.assertRaises(ValueError):
                trial.plan(n)

    def test_reject_missing_extra_or_reordered_sample(self):
        data = [dict(browser=b, round=i, **dict.fromkeys((*compare.METRICS, "private_ram_mib"), i))
                for i, order in enumerate(trial.plan(6), 1) for b in order]
        self.assertEqual(trial.summarize(data, 6)["servo"]["page_ms"], 3.5)
        for broken in (data[:-1], data + data[:1], data[::-1]):
            with self.assertRaises(ValueError):
                trial.summarize(broken, 6)

    def test_servo_launch_only_passes_local_port(self):
        args, env = compare.command("servo", Path("luma-servo.exe"), "example", 12345)
        self.assertEqual(args, [Path("luma-servo.exe"), "--benchmark-port=12345"])
        self.assertEqual((env["TEMP"], env["TMP"]), ("example", "example"))

    @patch("compare.time.sleep")
    @patch("compare.time.perf_counter", return_value=2.0)
    @patch("compare.Path.is_file", return_value=True)
    def test_servo_must_not_launch_a_chromium_engine(self, *_):
        root = Mock(pid=2)
        root.name.return_value = "luma-servo.exe"
        root.memory_info.return_value.private = 42
        server = Mock(start=1, page_ms=100, root_gets=[1.01],
                      result=dict(state=2331320849, geometry=31440, scriptMs=1, domMs=45))
        for child_name in ("chrome.exe", "msedgewebview2.exe"):
            child = Mock()
            child.name.return_value = child_name
            root.children.return_value = [child]
            with self.assertRaisesRegex(RuntimeError, "Unexpected rendering process"):
                compare.measure(server, root, "servo", "test")
        root.children.return_value = []
        row, _ = compare.measure(server, root, "servo", "test", resident=lambda _: (0, 0, 5 * 2**20))
        self.assertEqual(row["private_ram_mib"], 5)


if __name__ == "__main__":
    unittest.main()
