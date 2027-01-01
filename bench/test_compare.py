"""Exercise the launch runner with synthetic files, no browser or network."""

from contextlib import ExitStack
import json
from pathlib import Path
import subprocess
import unittest
from unittest.mock import MagicMock, Mock, call, patch

import compare


BROWSERS = {"luma": "fake-luma", "chrome": "fake-chrome"}
PHASES = dict(profile_ready=0.5, engine_start=1, frame_ready=2, engine_ready=3,
              page_controller=4, page_nav=5, shell_controller=6, shell_nav=7,
              page_complete=8, shell_ready=9, shell_layout=10)


class FirstGetTest(unittest.TestCase):
    def setUp(self):
        self.server = Mock(host="127.0.0.1:12345", start=10, root_gets=[], page_ms=321.046,
                           result=dict(state=2331320849, geometry=31440, scriptMs=3, domMs=9, fcpMs=4))
        self.clock = self.enterContext(patch.object(compare, "time"))
        self.enterContext(patch.object(Path, "is_file", return_value=True))

    def measure(self, browser, desktop=None):
        root, child = Mock(pid=42), Mock()
        root.children.return_value = [child]
        child.name.return_value = "msedgewebview2.exe" if browser == "luma" else "chrome.exe"
        root.memory_info.return_value.private = child.memory_info.return_value.private = 2**20
        self.clock.perf_counter.return_value = 10.5
        return compare.measure(self.server, root, browser, "synthetic", desktop=desktop)[0]

    def test_windowed_requires_the_root_frame_after_layout(self):
        self.server.root_gets = [100]
        self.server.visibility = "visible"
        for browser in BROWSERS:
            desktop = Mock()
            desktop.wait_window.return_value = (1000, 800)
            self.server.release.reset_mock()
            row = self.measure(browser, desktop)
            self.assertEqual(row["startup_ms"], 500.0)
            self.assertEqual(row["page_ms"], 321.0)
            self.assertEqual(row["window_size"], (1000, 800))
            desktop.wait_window.assert_called_once()
            self.server.release.reset_mock()
            desktop.wait_window.side_effect = TimeoutError()
            with self.assertRaises(TimeoutError):
                self.measure(browser, desktop)
            self.server.release.set.assert_not_called()

    def test_only_valid_root_dispatches_count(self):
        handler = Mock(server=self.server, path="/", headers={"Host": "wrong.invalid"})
        self.clock.perf_counter.return_value = 10.01
        compare.Handler.do_GET(handler)
        handler.headers["Host"] = self.server.host
        handler.path = "/finish"
        compare.Handler.do_GET(handler)
        self.assertEqual(self.server.root_gets, [])
        handler.path = "/"
        for at in (10.25, 10.123456):  # Two request threads recorded in reverse order.
            self.clock.perf_counter.return_value = at
            compare.Handler.do_GET(handler)
        self.assertEqual(handler.reply.call_args_list[-2:], [call(compare.PAGE)] * 2)
        for name, startup in (("chrome", 321.0), ("luma", 500.0)):
            with self.subTest(browser=name):
                row = self.measure(name)
                self.assertAlmostEqual(row["first_get_ms"], 123.456)
                self.assertAlmostEqual(row["first_get_to_page_ms"], 197.590)
                self.assertEqual([row[key] for key in compare.METRICS], [startup, 321.0, 3, 9, 2])
                self.assertEqual(row["page_fcp_from_navigation_ms"], 4)

    def test_windowed_rejects_a_hidden_document_even_in_an_open_window(self):
        self.assertIn(b"X-Page-Visibility", compare.WINDOWED_PAGE)
        self.assertNotIn(b"X-Page-Visibility", compare.PAGE)
        for browser in BROWSERS:
            for status in (None, "hidden"):
                self.server.visibility = status
                with self.assertRaisesRegex(ValueError, "visible document"):
                    self.measure(browser, Mock())

    def test_missing_nonfinite_or_late_get_rejected(self):
        for arrivals in ([], [-1], [0], [float("nan")], [float("inf")], [321.047]):
            with self.subTest(arrivals=arrivals), self.assertRaisesRegex(ValueError, "first GET"):
                self.server.root_gets = arrivals
                self.measure("chrome")


class LaunchTest(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        for name in ("Thread", "ThreadingHTTPServer", "time", "print"):
            stack.enter_context(patch.object(compare, name, create=True))
        self.ps = stack.enter_context(patch.object(compare, "psutil"))
        self.ps.wait_procs.return_value = ([], [])
        self.sub = stack.enter_context(patch.object(compare, "subprocess"))
        self.sub.TimeoutExpired = subprocess.TimeoutExpired
        self.sub.list2cmdline = subprocess.list2cmdline
        self.process = self.sub.Popen.return_value.__enter__.return_value
        self.process.pid = 1234
        self.process.wait.return_value = self.process.poll.return_value = 0
        stack.enter_context(patch.object(compare, "measure", side_effect=self.simulate))
        self.folders = []
        self.phases = PHASES
        self.prefs = b"{}"

    def simulate(self, server, root, name, folder, slot, desktop=None):
        args = self.sub.Popen.call_args.args[0]
        env = self.sub.Popen.call_args.kwargs["env"]
        self.assertEqual(env["TMP"], folder)
        self.assertEqual(env["TEMP"], folder)
        self.folders.append(Path(folder))
        if name == "luma":
            self.assertNotIn("WEBVIEW2_USER_DATA_FOLDER", env)
            self.assertIn("--self-test", args)
            if slot:
                self.assertRegex(slot, "^[a-f0-9]{16}$")
                self.assertIn(f"--benchmark-slot={slot}", args)
            else:
                self.assertFalse(any(arg.startswith("--benchmark-slot=") for arg in args))
            path = Path(folder) / f"LumaCheck-{slot or self.process.pid}"
            path.mkdir(exist_ok=True)
            (path / compare.SHELL).touch(exist_ok=False)
            self.assertFalse((path / compare.PHASES).exists())
            if self.phases is not None:
                (path / compare.PHASES).write_text(json.dumps(self.phases), encoding="utf-8")
            path = path / "WebView2/EBWebView"
        else:
            self.assertIsNone(slot)
            self.assertIn(f"--user-data-dir={folder}/profile", args)
            path = Path(folder) / "profile"
        prefs = path / "Default/Preferences"
        prefs.parent.mkdir(parents=True, exist_ok=True)
        prefs.write_bytes(self.prefs)
        return {"startup_ms": len(self.folders)}, ["child"]

    def test_prepared_restarts_require_a_receipt_and_stay_local_to_luma(self):
        with self.assertRaises(ValueError):
            compare.compare(BROWSERS, 1, False, prepared=True)
        with self.assertRaises(ValueError):
            compare.compare(BROWSERS, 1, True, prepared=True)
        self.phases = dict(PHASES, prepared_launch=999.0)
        rows = compare.compare(BROWSERS, 2, True, prepared=True)
        for row in rows:
            self.assertEqual("prepared_launch" in row.get("phases_ms", {}), row["browser"] == "luma")
        for call_args in self.sub.Popen.call_args_list:
            args = call_args.args[0]
            self.assertEqual("--benchmark-prepared-launch" in args, "--self-test" in args)

    def test_windowed_uses_its_own_desktop_for_both_browsers(self):
        windows = MagicMock()
        desktop = windows.Desktop.return_value.__enter__.return_value
        desktop.name = "LumaTrial-" + "a" * 24
        desktop.launch = self.sub.Popen
        with patch.dict("sys.modules", windowed=windows):
            compare.compare(BROWSERS, 1, True, windowed=True)
        windows.Desktop.assert_called_once()
        windows.Desktop.return_value.__exit__.assert_called_once()
        self.assertEqual(desktop.launch.call_count, 4)
        for entry in desktop.launch.call_args_list:
            args = entry.args[0]
            self.assertNotIn("--headless=new", args)
            flags = entry.kwargs["env"]["WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS"] if "--self-test" in args else args
            self.assertIn("--disable-backgrounding-occluded-windows", flags)
            self.assertEqual(entry.kwargs["env"].get("LUMA_WINDOW_TEST"),
                             desktop.name if "--self-test" in args else None)

    def test_headless_does_not_inherit_the_window_test(self):
        with patch.dict("os.environ", LUMA_WINDOW_TEST="unexpected"):
            compare.compare(BROWSERS, 1, False)
        for entry in self.sub.Popen.call_args_list:
            args = entry.args[0]
            self.assertNotIn("LUMA_WINDOW_TEST", entry.kwargs["env"])
            self.assertEqual("--headless=new" in args, "--self-test" not in args)

    def test_restarts(self):
        rows = compare.compare(BROWSERS, 6, True)
        self.assertEqual(self.sub.Popen.call_count, 14)
        self.assertEqual(self.ps.wait_procs.call_count, 14)
        self.assertEqual(len(set(self.folders)), 2)
        self.assertFalse(any(path.exists() for path in self.folders))
        self.assertEqual([r["startup_ms"] for r in rows], list(range(3, 15)))
        self.assertEqual([r["browser"] for r in rows], ["luma", "chrome", "chrome", "luma"] * 3)
        for row in rows:
            self.assertEqual(row.get("phases_ms"), PHASES if row["browser"] == "luma" else None)

    def test_fresh_profiles_and_older_binaries(self):
        for self.phases in (PHASES, None):
            rows = compare.compare(BROWSERS, 1, False)
            self.assertEqual(rows[0].get("phases_ms"), self.phases)
        self.assertEqual(len(set(self.folders)), 8)

    def test_slow_clean_exit_preserves_measurements_and_order(self):
        def wait(*, timeout):
            if timeout < 12:
                raise subprocess.TimeoutExpired(["synthetic"], timeout)
            return 0

        self.process.wait.side_effect = wait
        rows = compare.compare(BROWSERS, 2, True)
        self.assertEqual(self.process.wait.call_args_list, [call(timeout=20)] * 6)
        self.process.kill.assert_not_called()
        self.assertEqual(self.ps.wait_procs.call_count, 6)
        self.assertEqual([(r["pair"], r["browser"], r["startup_ms"]) for r in rows],
                         [(1, "luma", 3), (1, "chrome", 4), (2, "chrome", 5), (2, "luma", 6)])

    def test_late_shutdown_timeout_aborts_without_retry_or_command_leak(self):
        # Warm-up and ten pairs, then Luma exits and Chrome stalls in pair 11.
        expired = subprocess.TimeoutExpired(["fake-chrome", "--user-data-dir=private-path"], 20)
        self.process.wait.side_effect = [0] * 23 + [expired, -1]
        self.process.poll.side_effect = [0] * 23 + [None]
        with self.assertRaises(TimeoutError) as failure:
            compare.compare(BROWSERS, 12, False)
        self.assertEqual(str(failure.exception), "chrome did not exit within 20s after /finish")
        self.assertTrue(failure.exception.__suppress_context__)
        self.assertEqual(self.sub.Popen.call_count, 24)
        self.assertEqual(compare.print.call_count, 23)
        self.process.kill.assert_called_once_with()
        self.assertEqual(self.process.wait.call_args_list, [call(timeout=20)] * 24 + [call()])
        self.assertFalse(any(path.exists() for path in self.folders))

    def test_missing_or_inconsistent_phases(self):
        for self.phases in (None, {}, dict(PHASES, extra=1), dict(PHASES, engine_ready=True),
                            dict(PHASES, page_nav=float("nan")), dict(PHASES, page_complete=4),
                            dict(PHASES, shell_layout=8), dict(PHASES, profile_ready=-1)):
            with self.subTest(phases=self.phases), self.assertRaises((RuntimeError, ValueError)):
                compare.compare(BROWSERS, 1, True)

    def test_reject_incomplete_shutdown_or_empty_storage(self):
        self.process.wait.return_value = 1
        with self.assertRaisesRegex(RuntimeError, "failed during shutdown"):
            compare.compare(BROWSERS, 1, True)
        self.process.wait.return_value = 0
        self.ps.wait_procs.return_value = ([], ["child"])
        with self.assertRaisesRegex(RuntimeError, "survived shutdown"):
            compare.compare(BROWSERS, 1, True)
        self.ps.wait_procs.return_value = ([], [])
        self.prefs = b""
        with self.assertRaisesRegex(RuntimeError, "nonempty profile"):
            compare.compare(BROWSERS, 1, True)


if __name__ == "__main__":
    unittest.main()
