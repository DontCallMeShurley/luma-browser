"""Validation of the three-arm design, separate from native smoke tests."""
from collections import Counter
from pathlib import Path
import unittest
from unittest.mock import Mock, patch

import compare
import servo_compare as trial
import servo_compat as compat
import servo_pages as pages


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

    def test_compatibility_checks_are_separate_and_complete(self):
        self.assertNotIn(b"fixture.remove()", compare.PAGE)
        self.assertEqual(compat.fixture().count(b"fixture.remove()"), 1)
        rows = dict.fromkeys(compat.NAMES, False)
        self.assertEqual(compat.validate(rows), rows)
        for bad in (dict(rows, grid=1), dict(rows, extra=True), {}, None):
            with self.assertRaises(ValueError):
                compat.validate(bad)

    def test_reading_copy_removes_scripts_and_external_resources(self):
        sample = ('<meta http-equiv="refresh" content="0;url=http://elsewhere">'
                  '<p onclick="no()">Heading &amp; &lt;escaped&gt;</p>'
                  '<a href="http://elsewhere">Link</a><script>no()</script>'
                  '<style>p{background:url(elsewhere)}</style><img src="http://elsewhere">')
        parser = pages.ReadingCopy()
        parser.feed(sample)
        parser.close()
        self.assertEqual("".join(parser.parts), "<p>Heading &amp; &lt;escaped&gt;</p><a>Link</a>")
        workload = pages.fixture({k: sample.encode() for k in pages.CASES})
        self.assertNotIn(b"elsewhere", workload)
        self.assertEqual(workload.count(b"</script>"), 1)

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
