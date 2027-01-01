"""Compare isolated Windows launches of Luma and Chrome on a loopback page."""

import argparse
from contextlib import contextmanager, ExitStack, nullcontext
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import math
import os
from pathlib import Path
import secrets
from statistics import median
import subprocess
import tempfile
from threading import Event, Thread
import time

import psutil


HERE = Path(__file__).resolve().parent
PAGE = (HERE / "workload.html").read_bytes()
# Only the windowed comparison also requires document visibility. Keep
# the historical hidden/headless workload byte-for-byte unchanged.
WINDOWED_PAGE = PAGE.replace(b'fetch("/ready", { method: "POST" })',
                             b'fetch("/ready", { method: "POST", headers: { "X-Page-Visibility": document.visibilityState } })')
FLAGS = [
    "--disable-background-networking", "--disable-component-update", "--disable-sync",
    "--no-proxy-server", "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1",
]
METRICS = ("startup_ms", "page_ms", "script_ms", "dom_ms", "private_mib")
SHELL = "benchmark-shell-ready"
PHASES = "benchmark-phases.json"
SHUTDOWN_TIMEOUT = 20
# These are timestamps since Rust main. The two controller paths can overlap.
PHASE_TRACKS = (
    ("profile_ready", "engine_start", "frame_ready", "engine_ready"),
    ("engine_ready", "shell_controller", "shell_nav", "shell_ready", "shell_layout"),
    ("engine_ready", "page_controller", "page_nav", "page_complete"),
)


@contextmanager
def isolated_profile(prefix):
    # Windows can keep cache files open briefly after a clean browser exit.
    # Retry only disposal of this run's directory, never the measurement.
    profile = tempfile.TemporaryDirectory(prefix=prefix)
    try:
        yield profile.name
    finally:
        for attempt in range(21):
            try:
                profile.cleanup()
                break
            except OSError as error:
                if attempt == 20 or getattr(error, "winerror", None) not in (5, 32, 33, 145):
                    raise
                time.sleep(0.25)


class ReusedProfile:
    """One temporary browser profile for the warm-up and subsequent full restarts."""

    def __init__(self, name, stack):
        self.name = name
        self.folder = stack.enter_context(isolated_profile(f"luma-bench-{name}-"))
        self.slot = secrets.token_hex(8) if name == "luma" else None
        self.path = Path(self.folder) / (f"LumaCheck-{self.slot}" if self.slot else "profile")
        self.identity = None

    def check(self):
        # Preferences may be rewritten at shutdown. Check the enclosing Default
        # directory's identity and only the file size, never the profile contents.
        roots = [self.path]
        if self.slot:
            roots = [self.path / "WebView2/EBWebView", self.path / "WebView2"]
        for root in roots:
            prefs = root / "Default/Preferences"
            if prefs.is_file() and prefs.stat().st_size > 0:
                info = prefs.parent.stat()
                identity = (root, info.st_dev, info.st_ino)
                if self.identity is not None and self.identity != identity:
                    raise RuntimeError(f"{self.name} replaced the initialized profile")
                self.identity = identity
                return
        raise RuntimeError(f"{self.name} did not retain a nonempty profile")

    def prepare(self):
        if self.identity is None:
            if self.path.exists():
                raise RuntimeError(f"{self.name} warm-up profile already exists")
            return
        self.check()
        if self.slot:
            # Prior process and children have exited. Require both files to be
            # recreated by this launch, even on filesystems with coarse mtime.
            for filename in (SHELL, PHASES):
                marker = self.path / filename
                marker.unlink()
                if marker.exists():
                    raise RuntimeError(f"Stale Luma marker {filename}")


def read_phases(path, required, *, prepared=False):
    try:
        values = json.loads((path / PHASES).read_bytes())
    except FileNotFoundError:
        if required:
            raise RuntimeError("Luma did not record launch phases") from None
        return None  # Older binaries can still run the fresh-profile benchmark.
    keys = {key for track in PHASE_TRACKS for key in track}
    if prepared:
        keys.add("prepared_launch")
    if not isinstance(values, dict) or set(values) != keys or not all(
        type(v) in (float, int) and math.isfinite(v) and v >= 0 for v in values.values()
    ):
        raise ValueError("Invalid Luma launch phases")
    for track in PHASE_TRACKS:
        if any(values[a] > values[b] for a, b in zip(track, track[1:])):
            raise ValueError("Invalid Luma launch phase order")
    return values


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def handle_one_request(self):
        # A browser can close a speculative socket without sending an HTTP
        # request. Preserve errors on any actual request or response.
        try:
            super().handle_one_request()
        except ConnectionResetError:
            if getattr(self, "raw_requestline", None):
                raise
            self.close_connection = True

    def reply(self, body=b"", *, cache="no-store"):
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Cache-Control", cache)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        received = time.perf_counter()  # Dispatch after parsing the request headers.
        if self.headers.get("Host") != self.server.host:
            return self.send_error(403)
        if self.path == "/":
            self.server.root_gets.append((received - self.server.start) * 1000)
            return self.reply(WINDOWED_PAGE if getattr(self.server, "windowed", False) is True else PAGE)
        if self.path == "/finish" and self.server.result:
            # Luma exits on navigation completion. Headless Chrome has one tab.
            self.reply(b"<!doctype html><title>Done</title><script>window.close()</script>")
            self.server.finished.set()
            return
        self.send_error(404)

    def do_POST(self):
        server = self.server
        if self.headers.get("Origin") != "http://" + server.host:
            return self.send_error(403)
        if self.path == "/ready":
            server.page_ms = (time.perf_counter() - server.start) * 1000
            server.visibility = self.headers.get("X-Page-Visibility")
            server.page_ready.set()
            # Keep the page idle until the host has observed all required signals.
            if not server.release.wait(35):
                return self.send_error(504)
            return self.reply()
        length = self.headers.get("Content-Length", "")
        if self.path not in ("/result", "/paint") or not length.isdecimal() or not 0 < int(length) < 512:
            return self.send_error(400)
        data = json.loads(self.rfile.read(int(length)))
        if self.path == "/paint":
            if not server.measured.is_set() or type(data) not in (int, float) or not math.isfinite(data) or data < 0:
                return self.send_error(400)
            server.result["fcpMs"] = data
            return self.reply()
        server.result = data
        # The document stays loaded while the main thread takes one memory sample.
        server.loaded.set()
        if server.measured.wait(10):
            self.reply()


def command(name, exe, folder, port):
    env = {**os.environ, "TMP": folder, "TEMP": folder}
    if name == "luma":
        env["WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS"] = subprocess.list2cmdline(FLAGS)
        env.pop("WEBVIEW2_USER_DATA_FOLDER", None)
        return [exe, "--self-test", f"--benchmark-port={port}"], env
    return [
        exe, "--headless=new", "--no-first-run", "--no-default-browser-check",
        f"--user-data-dir={folder}/profile", *FLAGS, f"http://127.0.0.1:{port}/",
    ], env


def select_launcher(desktop, name, args, env, default):
    env.pop("LUMA_WINDOW_TEST", None)
    if desktop is None:
        return default
    # Both windows live on a separate desktop. Avoid classifying every
    # selected page as occluded, but keep checking document.visibilityState.
    flag = "--disable-backgrounding-occluded-windows"
    if name == "luma":
        env["LUMA_WINDOW_TEST"] = desktop.name
        env["WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS"] += " " + flag
    else:
        args[args.index("--headless=new")] = flag
    return desktop.launch


def measure(server, root, name, folder, slot=None, desktop=None):
    deadline = server.start + 35
    if not server.page_ready.wait(max(0, deadline - time.perf_counter())):
        raise TimeoutError(f"{name} did not report page layout")
    page = startup = server.page_ms
    if name == "luma":
        # No polling during page startup. The marker is new for each launch.
        marker = Path(folder) / f"LumaCheck-{slot or root.pid}" / SHELL
        while not marker.is_file():
            if time.perf_counter() >= deadline or not root.is_running():
                raise TimeoutError("Luma did not confirm shell layout. Check the executable version.")
            time.sleep(0.002)
        startup = (time.perf_counter() - server.start) * 1000
    if desktop:
        if server.visibility != "visible":
            raise ValueError(f"{name} did not confirm a visible document at layout")
        bounds = desktop.wait_window(root, name, deadline)
        startup = (time.perf_counter() - server.start) * 1000
    server.release.set()
    if not server.loaded.wait(max(0, deadline - time.perf_counter())):
        raise TimeoutError(f"{name} did not return page measurements")
    result = server.result
    if result["state"] != 2331320849 or result["geometry"] != 31440:
        raise ValueError(f"{name} returned incorrect computation or layout")
    values = [startup, page, result["scriptMs"], result["domMs"]]
    if not all(math.isfinite(v) and v > 0 for v in values):
        raise ValueError(f"{name} returned invalid timings")
    time.sleep(0.5)
    tree = [root, *root.children(recursive=True)]
    engine = "msedgewebview2.exe" if name == "luma" else "chrome.exe"
    if not any(p.name().lower() == engine for p in tree[1:]):
        raise RuntimeError(f"{name} child processes not found")
    private = sum(p.memory_info().private for p in tree) / 2**20
    server.measured.set()
    if not server.finished.wait(5):
        raise TimeoutError(f"{name} did not finish")
    sample = dict(zip(METRICS, (round(v, 1) for v in (*values, private)), strict=True))
    # Request threads can finish out of order. Split the unrounded layout
    # interval on the host clock, independent of Luma's shell readiness.
    first = min(server.root_gets, default=0)
    if not 0 < first <= page <= startup:
        raise ValueError(f"{name} returned invalid first GET timing")
    if desktop:
        sample["window_size"] = bounds
        sample["visibility"] = server.visibility
        sample["backgrounding_occluded_windows"] = False
    sample["first_get_ms"] = first
    sample["first_get_to_page_ms"] = page - first
    # Optional renderer clock, measured from navigation. Never substitute this for launch time.
    sample["page_fcp_from_navigation_ms"] = result.get("fcpMs")
    return sample, tree[1:]


def run(name, exe, profile=None, *, prepared=False, desktop=None):
    if prepared and (name != "luma" or not profile or not profile.slot):
        raise ValueError("Preparation requires a Luma relaunch slot")
    slot = profile.slot if profile else None
    if profile:
        profile.prepare()
    with (
        (nullcontext(profile.folder) if profile else isolated_profile("luma-bench-")) as folder,
        ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server,
    ):
        server.host = f"127.0.0.1:{server.server_port}"
        server.windowed = desktop is not None
        server.root_gets = []
        server.page_ready, server.release = Event(), Event()
        server.loaded, server.measured, server.finished = Event(), Event(), Event()
        server.result = None
        args, env = command(name, exe, folder, server.server_port)
        if slot:
            args.append(f"--benchmark-slot={slot}")
            if prepared:
                args.append("--benchmark-prepared-launch")
        startup = subprocess.STARTUPINFO()
        startup.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        startup.wShowWindow = subprocess.SW_HIDE
        launch = select_launcher(desktop, name, args, env, subprocess.Popen)
        Thread(target=server.serve_forever, args=(0.05,), daemon=True).start()
        server.start = time.perf_counter()
        with launch(
            args, env=env, startupinfo=startup,
            creationflags=subprocess.CREATE_NO_WINDOW | subprocess.BELOW_NORMAL_PRIORITY_CLASS,
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        ) as process:
            try:
                sample, children = measure(server, psutil.Process(process.pid), name, folder, slot, desktop)
                # The sample is complete. Allow slow hosts time to flush the profile.
                try:
                    status = process.wait(timeout=SHUTDOWN_TIMEOUT)
                except subprocess.TimeoutExpired:
                    # TimeoutExpired includes the entire command and local paths.
                    raise TimeoutError(f"{name} did not exit within {SHUTDOWN_TIMEOUT}s after /finish") from None
                if status != 0:
                    raise RuntimeError(f"{name} failed during shutdown")
            finally:
                server.release.set()
                server.measured.set()
                if process.poll() is None:
                    process.kill()
                    process.wait()
                server.shutdown()
                # Give WebView2 time to release its temporary files after Luma exits.
                time.sleep(0.6)
        if profile:
            # Only wait for descendants observed in this run's memory sample.
            if psutil.wait_procs(children, timeout=10)[1]:
                raise RuntimeError(f"{name} child processes survived shutdown")
            profile.check()
        if name == "luma":
            path = Path(folder) / f"LumaCheck-{slot or process.pid}"
            phases = read_phases(path, required=profile is not None, prepared=prepared)
            if phases is not None:
                sample["phases_ms"] = phases
        return sample


def compare(browsers, pairs, reuse_profiles, *, prepared=False, windowed=False):
    if prepared and not reuse_profiles:
        raise ValueError("Preparation requires reused test profiles")
    samples = []
    with ExitStack() as stack:
        kwargs = {}
        if windowed:
            from windowed import Desktop
            kwargs['desktop'] = stack.enter_context(Desktop())
        profiles = {name: ReusedProfile(name, stack) for name in browsers} if reuse_profiles else {}
        for pair in range(pairs + 1):
            order = list(browsers) if pair % 2 else list(reversed(browsers))
            for name in order:
                result = run(name, browsers[name], profiles.get(name), prepared=prepared and name == "luma", **kwargs)
                if name == "luma":
                    if not pair:
                        has_phases = "phases_ms" in result
                    elif ("phases_ms" in result) != has_phases:
                        raise RuntimeError("Inconsistent Luma phase reporting across launches")
                print(pair or "warm-up", name, result, flush=True)
                if pair:
                    samples.append(dict(pair=pair, browser=name, **result))
    return samples


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--luma", type=Path, default=HERE.parent / "Luma.exe")
    default_chrome = Path(os.environ.get("ProgramFiles", "")) / "Google/Chrome/Application/chrome.exe"
    parser.add_argument("--chrome", type=Path, default=default_chrome)
    parser.add_argument("--pairs", type=int, default=6, help="Recorded pairs after warm-up (default 6)")
    parser.add_argument("--reuse-profiles", action="store_true",
                        help="Restart each browser using its own temporary profile initialized by warm-up")
    parser.add_argument("--prepared", action="store_true",
                        help="Enable Keep a new tab ready for Luma with --reuse-profiles")
    parser.add_argument("--windowed", action="store_true", help="Verify both window frames on a separate Windows desktop (requires pywin32)")
    parser.add_argument("--output", type=Path, help="Save measured samples as JSON")
    args = parser.parse_args()
    if os.name != "nt":
        parser.error("This benchmark requires Windows")
    browsers = {"luma": args.luma.resolve(), "chrome": args.chrome.resolve()}
    if args.pairs < 1 or not all(exe.is_file() for exe in browsers.values()):
        parser.error("Provide both browser executables and a positive number of pairs")
    if args.prepared and not args.reuse_profiles:
        parser.error("--prepared requires --reuse-profiles")
    samples = compare(browsers, args.pairs, args.reuse_profiles, prepared=args.prepared, windowed=args.windowed)
    for name in browsers:
        for metric in (*METRICS, "first_get_ms", "first_get_to_page_ms"):
            values = [s[metric] for s in samples if s["browser"] == name]
            print(f"{name} {metric}: {median(values):.2f} ({min(values)} to {max(values)})")
    if args.output:
        args.output.write_text(json.dumps(samples, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
