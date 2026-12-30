"""Time eight same-tab loopback links per isolated Windows browser process."""
import argparse
from http.server import ThreadingHTTPServer
import json
import math
import os
from pathlib import Path
import secrets
from statistics import median
import subprocess
from threading import Event, Lock, Thread
import time

from compare import Handler as LocalHandler, command, isolated_profile


HERE = Path(__file__).resolve().parent
PAGE = (HERE / "navigation.html").read_bytes()
PATHS = ["/", *(f"/step/{i}" for i in range(1, 9)), "/finish"]
SETTLE_MS = 220
GRACE_MS = 2000
LIMITS = (
    "Programmatic same-tab anchor click to load, font readiness and verified link layout. "
    "Includes passing the timestamp in window.name. Excludes startup, layout reporting "
    "and settling. Hidden Luma and headless Chrome do not measure visible presentation. "
    "Each process has a fresh profile. The eight navigations share that profile and "
    "are correlated. Summaries use one median per process."
)


class Sequence:
    def __init__(self):
        self.token = secrets.token_hex(16)
        self.expected = "GET /"
        self.step = 0
        self.lock = Lock()
        self.done = Event()
        self.error = None
        self.profile = None
        self.timings = []
        self.extra_waits = []

    def claim(self, request):
        with self.lock:
            if request != self.expected or self.done.is_set():
                raise ValueError("Unexpected, overlapping or duplicate request")
            self.expected = None

    def layout(self, data, received):
        step = self.step
        if (data.get("run") != self.token or data.get("step") != step or
                data.get("valid") is not True or data.get("type") != "navigate"):
            raise ValueError("Wrong launch, page, navigation type or layout")
        origin, elapsed, loaded = data["origin"], data["elapsed"], data["loaded"]
        if not all(type(v) in (int, float) and math.isfinite(v) for v in (origin, elapsed, loaded)):
            raise ValueError("Invalid page clock")
        if not (origin > 0 and 0 < loaded <= elapsed):
            raise ValueError("Layout reported before load")
        end = origin + elapsed
        if step == 0:
            if data["prior"] != "":
                raise ValueError("Expected a fresh browsing context")
        else:
            parts = data["prior"].split(":")
            if len(parts) != 3 or parts[:2] != [self.token, str(step)]:
                raise ValueError("Lost same-tab handoff or incorrect click sequence")
            click = float(parts[2])
            duration = end - click
            # Browser times share a high-resolution origin across same-origin documents.
            # The Python release-to-report interval independently encloses the click.
            # Allow 1 ms for timestamp precision, never subtract across clock domains.
            bound = (received - self.released) * 1000
            if not (self.previous + SETTLE_MS - 1 <= click <= origin + 1 and 0 < duration <= bound + 1):
                raise ValueError("Inconsistent navigation timing or overlapping steps")
            self.timings.append(round(duration, 3))
        self.previous = end

    def settle(self, paths=PATHS):
        if self.done.wait(SETTLE_MS / 1000):
            raise ValueError("Launch interrupted")
        extra = 0
        if self.profile is not None:
            start = time.perf_counter()
            visit = self.profile / f"benchmark-visit-{self.step}"
            shell = self.profile / "benchmark-shell-ready"
            while not (visit.is_file() and shell.is_file()):
                if self.done.wait(0.005):
                    raise ValueError("Launch interrupted")
                extra = (time.perf_counter() - start) * 1000
                if extra >= GRACE_MS:
                    raise ValueError("Missing Luma shell or visit confirmation")
            if (self.profile / f"benchmark-visit-{self.step + 1}").exists():
                raise ValueError("Premature visit confirmation")
        self.extra_waits.append(round(extra, 3))
        self.step += 1
        self.released = time.perf_counter()
        self.expected = "GET " + paths[self.step]


class Handler(LocalHandler):
    def do_GET(self):
        self.respond()

    def do_POST(self):
        self.respond()

    def respond(self):
        received = time.perf_counter()
        seq = self.server.seq
        if self.headers.get("Host") != self.server.host or (
            self.command == "POST" and self.headers.get("Origin") != "http://" + self.server.host
        ):
            return self.send_error(403)
        try:
            seq.claim(self.command + " " + self.path)
            if self.path == "/finish":
                if len(seq.timings) != 8 or len(seq.extra_waits) != 9:
                    raise ValueError("Incomplete navigation sequence")
                self.reply(b"<!doctype html><title>Done</title><script>window.close()</script>")
                seq.done.set()
            elif self.path == "/layout":
                size = int(self.headers.get("Content-Length", "0"))
                if not 0 < size < 1024:
                    raise ValueError("Invalid report size")
                seq.layout(json.loads(self.rfile.read(size)), received)
                seq.settle()
                self.reply()
            else:
                body = PAGE.replace(b"RUN_TOKEN", seq.token.encode("ascii"))
                body = body.replace(b"STEP_NUMBER", str(seq.step).encode("ascii"))
                seq.expected = "POST /layout"
                self.reply(body.replace(b"NEXT_PATH", PATHS[seq.step + 1].encode("ascii")))
        except (ValueError, AttributeError, KeyError, TypeError, OverflowError, OSError) as exc:
            if not seq.done.is_set():
                seq.error = str(exc) if type(exc) is ValueError else "Invalid or interrupted request"
                seq.done.set()
            self.send_error(400)


def run(name, exe, sample):
    seq = Sequence()
    sample.update(navigation_ms=seq.timings, extra_wait_ms=seq.extra_waits)
    launch(name, exe, sample, seq, Handler, "--benchmark-visits")
    sample["median_ms"] = median(seq.timings)


def launch(name, exe, sample, seq, handler, flag, *, cache_trial=False):
    if cache_trial and (name != "luma" or flag != "--benchmark-traversal"):
        raise ValueError("Cache experiment requires a Luma traversal test")
    with (
        isolated_profile("luma-navigation-") as folder,
        ThreadingHTTPServer(("127.0.0.1", 0), handler) as server,
    ):
        server.host = f"127.0.0.1:{server.server_port}"
        server.seq = seq
        args, env = command(name, exe, folder, server.server_port)
        if name == "luma":
            args.append(flag)
            if cache_trial:
                # This copy belongs to one disposable child, never to the app or OS.
                env["WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS"] += " --enable-features=BackForwardCache"
        startup = subprocess.STARTUPINFO()
        startup.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        startup.wShowWindow = subprocess.SW_HIDE
        with subprocess.Popen(
            args, env=env, startupinfo=startup,
            creationflags=subprocess.CREATE_NO_WINDOW | subprocess.BELOW_NORMAL_PRIORITY_CLASS,
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        ) as process:
            if name == "luma":
                seq.profile = Path(folder) / f"LumaCheck-{process.pid}"
            Thread(target=server.serve_forever, args=(0.05,), daemon=True).start()
            try:
                deadline = time.perf_counter() + 35
                while not seq.done.wait(0.05):
                    if process.poll() is not None or time.perf_counter() >= deadline:
                        raise RuntimeError("Browser exited early or timed out")
                if seq.error:
                    raise RuntimeError(seq.error)
                try:
                    if process.wait(timeout=5 if name == "luma" else 1) != 0:
                        raise RuntimeError("Browser shutdown failed")
                    sample["shutdown"] = "browser"
                except subprocess.TimeoutExpired:
                    if name != "chrome":
                        raise RuntimeError("Luma did not exit on /finish") from None
                    # Chrome may deny window.close() after multiple history entries.
                    # Only the isolated process is stopped, after validating /finish.
                    sample["shutdown"] = "runner"
            except RuntimeError as exc:
                raise RuntimeError(f"Step {seq.step}: {exc}") from None
            finally:
                seq.done.set()
                if process.poll() is None:
                    process.kill()
                    process.wait()
                server.shutdown()
                time.sleep(0.6)


def main():
    cli = argparse.ArgumentParser(description=__doc__, epilog=LIMITS)
    cli.add_argument("--luma", type=Path, default=HERE.parent / "Luma.exe")
    chrome = Path(os.environ.get("ProgramFiles", "")) / "Google/Chrome/Application/chrome.exe"
    cli.add_argument("--chrome", type=Path, default=chrome)
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--pairs", type=int, default=6, help="Measured pairs after one warm-up pair")
    mode.add_argument("--check", action="store_true", help="One validation launch each, no output file")
    cli.add_argument("--output", type=Path, help="Record raw samples, failures and summary as JSON")
    args = cli.parse_args()
    if os.name != "nt":
        cli.error("Windows is required")
    if args.check and args.output:
        cli.error("--check does not write results")
    browsers = {"luma": args.luma.resolve(), "chrome": args.chrome.resolve()}
    if args.pairs < 1 or not all(exe.is_file() for exe in browsers.values()):
        cli.error("Provide both browser executables and a positive number of pairs")

    print(LIMITS)
    report = dict(method=LIMITS, settle_ms=SETTLE_MS, marker_grace_ms=GRACE_MS,
                  warmup=[], samples=[], failures=[], summary={})
    try:
        for pair in range(1 if args.check else args.pairs + 1):
            order = list(browsers) if pair % 2 else list(reversed(browsers))
            for name in order:
                sample = dict(pair=pair, browser=name)
                try:
                    run(name, browsers[name], sample)
                except (RuntimeError, OSError) as exc:
                    error = str(exc) if isinstance(exc, RuntimeError) else type(exc).__name__
                    report["failures"].append(dict(sample, error=error))
                    raise SystemExit(f"{name} pair {pair} failed: {error}. Comparison aborted.") from None
                report["samples" if pair else "warmup"].append(sample)
                print("check" if args.check else pair or "warm-up", name, sample, flush=True)
                if any(sample["extra_wait_ms"]):
                    print("Warning: visit confirmation needed extra settling time.", flush=True)
        if args.check:
            print("Both launch sequences passed. No benchmark summary or output file.")
            return
        for name in browsers:
            values = [s["median_ms"] for s in report["samples"] if s["browser"] == name]
            summary = dict(median_ms=median(values), min_ms=min(values), max_ms=max(values))
            report["summary"][name] = summary
            print(name, "process medians", summary)
    finally:
        if args.output:
            args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
