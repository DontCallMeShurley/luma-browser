"""Compare isolated Windows launches of Luma and Chrome on a loopback page."""

import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from itertools import permutations
import json
import math
import os
from pathlib import Path
from statistics import median
import subprocess
import tempfile
from threading import Event, Thread
import time

import psutil


HERE = Path(__file__).resolve().parent
PAGE = (HERE / "workload.html").read_bytes()
FLAGS = [
    "--disable-background-networking", "--disable-component-update", "--disable-sync",
    "--no-proxy-server", "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1",
]
METRICS = ("startup_ms", "page_ms", "script_ms", "dom_ms", "private_mib")


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, body=b""):
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.headers.get("Host") != self.server.host:
            return self.send_error(403)
        if self.path == "/":
            return self.reply(PAGE)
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


def measure(server, root, name, folder):
    deadline = server.start + 35
    if not server.page_ready.wait(max(0, deadline - time.perf_counter())):
        raise TimeoutError(f"{name} did not report page layout")
    startup = server.page_ms
    if name == "luma":
        # Each launch has its own TMP directory. No polling during page startup.
        marker = Path(folder) / f"LumaCheck-{root.pid}" / "benchmark-shell-ready"
        while not marker.is_file():
            if time.perf_counter() >= deadline or not root.is_running():
                raise TimeoutError("Luma did not confirm shell layout. Check the executable version.")
            time.sleep(0.002)
        startup = (time.perf_counter() - server.start) * 1000
    server.release.set()
    if not server.loaded.wait(max(0, deadline - time.perf_counter())):
        raise TimeoutError(f"{name} did not return page measurements")
    result = server.result
    if result["state"] != 2331320849 or result["geometry"] != 31440:
        raise ValueError(f"{name} returned incorrect computation or layout")
    values = [startup, server.page_ms, result["scriptMs"], result["domMs"]]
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
    # Optional renderer clock, measured from navigation. Never substitute this for launch time.
    sample["page_fcp_from_navigation_ms"] = result.get("fcpMs")
    return sample


def run(name, exe, *, serial=False):
    with (
        tempfile.TemporaryDirectory(prefix="luma-bench-") as folder,
        ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server,
    ):
        server.host = f"127.0.0.1:{server.server_port}"
        server.page_ready, server.release = Event(), Event()
        server.loaded, server.measured, server.finished = Event(), Event(), Event()
        server.result = None
        args, env = command(name, exe, folder, server.server_port)
        if serial:
            if name != "luma":
                raise ValueError("Only Luma has a serial control")
            args.append("--benchmark-serial")
        startup = subprocess.STARTUPINFO()
        startup.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        startup.wShowWindow = subprocess.SW_HIDE
        Thread(target=server.serve_forever, args=(0.05,), daemon=True).start()
        server.start = time.perf_counter()
        with subprocess.Popen(
            args, env=env, startupinfo=startup,
            creationflags=subprocess.CREATE_NO_WINDOW | subprocess.BELOW_NORMAL_PRIORITY_CLASS,
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        ) as process:
            try:
                sample = measure(server, psutil.Process(process.pid), name, folder)
                if process.wait(timeout=5) != 0:
                    raise RuntimeError(f"{name} failed during shutdown")
                return sample
            finally:
                server.release.set()
                server.measured.set()
                if process.poll() is None:
                    process.kill()
                    process.wait()
                server.shutdown()
                # Give WebView2 time to release its temporary files after Luma exits.
                time.sleep(0.6)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--luma", type=Path, default=HERE.parent / "Luma.exe")
    default_chrome = Path(os.environ.get("ProgramFiles", "")) / "Google/Chrome/Application/chrome.exe"
    parser.add_argument("--chrome", type=Path, default=default_chrome)
    parser.add_argument("--pairs", type=int, default=6, help="Recorded pairs after warm-up (default 6)")
    parser.add_argument("--output", type=Path, help="Save measured samples as JSON")
    parser.add_argument("--serial-control", action="store_true",
                        help="Add a matched Luma control that waits for the shell before navigation")
    args = parser.parse_args()
    if os.name != "nt":
        parser.error("This benchmark requires Windows")
    browsers = {"luma": args.luma.resolve(), "chrome": args.chrome.resolve()}
    if args.pairs < 1 or not all(exe.is_file() for exe in browsers.values()):
        parser.error("Provide both browser executables and a positive number of pairs")
    if args.serial_control:
        browsers["serial"] = browsers["luma"]
    orders = list(permutations(browsers))
    if args.pairs % len(orders):
        parser.error(f"Use a multiple of {len(orders)} rounds to balance all launch orders")
    samples = []
    for pair in range(args.pairs + 1):
        for name in orders[(pair - 1) % len(orders)]:
            serial = name == "serial"
            result = run("luma" if serial else name, browsers[name], serial=serial)
            print(pair or "warm-up", name, result, flush=True)
            if pair:
                samples.append(dict(pair=pair, browser=name, **result))
    for name in browsers:
        for metric in METRICS:
            values = [s[metric] for s in samples if s["browser"] == name]
            print(f"{name} {metric}: {median(values):.2f} ({min(values)} to {max(values)})")
    if args.output:
        args.output.write_text(json.dumps(samples, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
