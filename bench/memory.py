"""Compare private bytes for one and eight live tabs, then measure Luma's unload action."""
import argparse
from http.server import ThreadingHTTPServer
import json
import os
from pathlib import Path
import secrets
from statistics import median
import subprocess
from threading import Event, Lock, Thread
import time

import psutil

from compare import Handler as LocalHandler, command, isolated_profile


HERE = Path(__file__).resolve().parent
PAGE = (HERE / "memory.html").read_text(encoding="utf-8")
PATHS = ["/", *(f"/page/{i}" for i in range(1, 8))]
STAGES = ("one", "eight", "after", "finish")
OFFSETS = [500, 1000, 1500]


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


class MemoryServer(ThreadingHTTPServer):
    # Eight tabs can reply to the same broadcast together, alongside the
    # foreground hold request and speculative browser connections.
    request_queue_size = max(32, ThreadingHTTPServer.request_queue_size)


class Sequence:
    def __init__(self, browser):
        self.luma = browser == "luma"
        self.token = secrets.token_hex(16)
        self.lock = Lock()
        self.error = None
        self.requested = 0
        self.loaded = []
        self.verified = {stage: {} for stage in ("one", "eight", "finish")}
        self.held = set()
        self.release = {stage: Event() for stage in STAGES}
        self.ids = []

    def page(self, path):
        n = self.requested
        restore = n == 8
        if n:
            require(self.release["finish" if restore else "one"].is_set(), "Early navigation")
        require(n < 8 or (self.luma and restore), "Extra page")
        require(n == len(self.loaded) and path == PATHS[n % 8], "Unexpected page order")
        self.requested += 1
        config = dict(index=n % 8, token=self.token, chromeTest=not self.luma, restored=restore)
        return PAGE.replace("/*CONFIG*/", json.dumps(config)).encode()

    def receive(self, path, info):
        i = info["index"]
        require(type(i) is int and 0 <= i < 8, "Page index")
        require((info["rows"], info["height"], info["cell"]) == (1500, 30000, 400), "Page layout")
        visible = info["visibility"]
        require(visible in ("visible", "hidden"), "Unknown visibility")
        if path == "loaded":
            require(self.requested == len(self.loaded) + 1 and i == len(self.loaded) % 8, "Load order")
            self.loaded.append(i)
            return
        action, stage = path.split("/")
        require(stage in STAGES and len(self.loaded) == (1 if stage == "one" else 8), "Wrong tab count")
        active = 0 if stage == "one" else 7
        if action == "verify":
            group = self.verified[stage]
            require(i not in group and not self.release[stage].is_set(), "Duplicate tab report")
            require((i == active) == (visible == "visible"), f"Tab {i} was {visible} at {stage}")
            group[i] = visible
        else:
            require(action == "hold" and i == active and visible == "visible", "Wrong active page")
            require(len(self.held) < len(STAGES) and STAGES[len(self.held)] == stage, "Checkpoint order")
            self.held.add(stage)
            return self.release[stage]

    def complete(self, stage):
        if stage not in self.held:
            return False
        if stage == "after":
            return True
        required = {0} if stage == "one" else {7} if stage == "finish" and self.luma else set(range(8))
        return self.verified[stage].keys() == required

    def stopped(self, stage, waiting, running):
        # Keep failure reports limited to fixture indices. No URLs or paths.
        with self.lock:
            seen = sorted(self.verified.get(stage, {}))
            return (f"{'Deadline' if running else 'Browser exit'} at {stage} waiting for {waiting}, "
                    f"loads={len(self.loaded)}, held={stage in self.held}, verified={seen}")

    def checkpoint(self, folder, stage):
        path = folder / f"benchmark-memory-{stage}"
        if not path.is_file():
            return False
        ids = json.loads(path.read_bytes())
        require(len(ids) == len(set(ids)) == (1 if stage == "one" else 8), "Native tab count")
        require(ids[:len(self.ids)] == self.ids, "Native tab identity or order changed")
        self.ids = ids
        return True


class Handler(LocalHandler):
    def do_GET(self):
        seq = self.server.seq
        if self.headers.get("Host") != self.server.host:
            return self.send_error(403)
        try:
            with seq.lock:
                html = seq.page(self.path)
            self.reply(html)
        except RuntimeError as exc:
            seq.error = str(exc)
            self.send_error(400)

    def do_POST(self):
        seq = self.server.seq
        prefix = f"/{seq.token}/"
        size = self.headers.get("Content-Length", "")
        if (self.headers.get("Host") != self.server.host or
                self.headers.get("Origin") != "http://" + self.server.host or
                not self.path.startswith(prefix) or not size.isdecimal() or not 0 < int(size) < 512):
            return self.send_error(403)
        try:
            info = json.loads(self.rfile.read(int(size)))
            with seq.lock:
                gate = seq.receive(self.path[len(prefix):], info)
            if gate and not gate.wait(40):
                raise RuntimeError("Checkpoint timed out")
            self.reply()
        except (KeyError, RuntimeError, TypeError, ValueError) as exc:
            seq.error = str(exc)
            self.send_error(400)


def snapshots(root, engine, children):
    times, sizes, counts = [], [], []
    start = time.perf_counter()
    for offset in OFFSETS:
        time.sleep(max(0, start + offset / 1000 - time.perf_counter()))
        # A renderer can disappear during enumeration. Never publish a partial
        # sum. Re-enumerate within this time slot or fail the run.
        while True:
            elapsed = 1000 * (time.perf_counter() - start)
            require(elapsed <= offset + 200, "Missed the memory sampling interval")
            try:
                tree = [root, *root.children(recursive=True)]
                children.update(tree[1:])
                require(any(p.name().lower() == engine for p in tree[1:]), "Missing engine process")
                total = sum(p.memory_info().private for p in tree)
                break
            except psutil.NoSuchProcess:
                require(root.is_running(), "Browser exited during memory sampling")
                time.sleep(0.01)
        times.append(round(elapsed, 1))
        sizes.append(total)
        counts.append(len(tree))
    return dict(elapsed_ms=times, private_bytes=sizes, processes=counts)


def measure(seq, root, folder, children):
    deadline = time.monotonic() + 39
    profile = Path(folder) / f"LumaCheck-{root.pid}"

    def wait(stage, check, waiting="page reports"):
        while not check():
            require(not seq.error, seq.error)
            running = root.is_running()
            if not running or time.monotonic() >= deadline:
                raise RuntimeError(seq.stopped(stage, waiting, running))
            time.sleep(0.02)

    result = {}
    for stage in STAGES:
        wait(stage, lambda: seq.complete(stage))
        if stage != "finish":
            if seq.luma:
                name = "released" if stage == "after" else stage
                wait(name, lambda: seq.checkpoint(profile, name), "native checkpoint")
            engine = "msedgewebview2.exe" if seq.luma else "chrome.exe"
            result[stage] = snapshots(root, engine, children)
        seq.release[stage].set()
    if seq.luma:
        wait("reload", lambda: seq.checkpoint(profile, "restored"), "native checkpoint")
    require(not seq.error, seq.error)
    require(seq.loaded == list(range(8)) + ([0] if seq.luma else []), "Incomplete sequence")
    result.update(loads=seq.loaded, visible={
        stage: [group[i] for i in sorted(group)] for stage, group in seq.verified.items()})
    return result


def run(browser, exe):
    with (isolated_profile("luma-memory-") as folder,
          MemoryServer(("127.0.0.1", 0), Handler) as server):
        seq = server.seq = Sequence(browser)
        server.host = f"127.0.0.1:{server.server_port}"
        args, env = command(browser, exe, folder, server.server_port)
        if seq.luma:
            args.append("--benchmark-memory")
        else:
            # Only this disposable headless process opens the seven loopback links.
            args.insert(-1, "--disable-popup-blocking")
        startup = subprocess.STARTUPINFO()
        startup.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        startup.wShowWindow = subprocess.SW_HIDE
        children = set()
        with subprocess.Popen(
            args, env=env, startupinfo=startup,
            creationflags=subprocess.CREATE_NO_WINDOW | subprocess.BELOW_NORMAL_PRIORITY_CLASS,
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        ) as process:
            root = psutil.Process(process.pid)
            Thread(target=server.serve_forever, args=(0.05,), daemon=True).start()
            try:
                result = measure(seq, root, folder, children)
                try:
                    require(process.wait(timeout=5) == 0, "Browser shutdown failed")
                    result["shutdown"] = "browser"
                except subprocess.TimeoutExpired:
                    require(not seq.luma, "Luma did not exit after reload")
                    result["shutdown"] = "runner"
            finally:
                for gate in seq.release.values():
                    gate.set()
                if process.poll() is None:
                    process.kill()
                    process.wait()
                server.shutdown()
                time.sleep(0.6)
            require(not seq.error, seq.error)
            require(not psutil.wait_procs(list(children), timeout=10)[1], "Children survived shutdown")
            return result


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--luma", type=Path, default=HERE.parent / "Luma.exe")
    chrome = Path(os.environ.get("ProgramFiles", "")) / "Google/Chrome/Application/chrome.exe"
    cli.add_argument("--chrome", type=Path, default=chrome)
    cli.add_argument("--pairs", type=int, default=6)
    cli.add_argument("--output", type=Path)
    args = cli.parse_args()
    browsers = {"luma": args.luma.resolve(), "chrome": args.chrome.resolve()}
    if os.name != "nt" or args.pairs < 1 or not all(exe.is_file() for exe in browsers.values()):
        cli.error("Provide two Windows executables and a positive pair count")
    report = dict(offsets_ms=OFFSETS, rows_per_tab=1500, warmup=[], samples=[], failures=[])
    try:
        for pair in range(args.pairs + 1):
            for name in list(browsers) if pair % 2 else list(reversed(browsers)):
                try:
                    sample = dict(pair=pair, browser=name, **run(name, browsers[name]))
                except (OSError, RuntimeError, psutil.Error) as exc:
                    reason = str(exc) if isinstance(exc, RuntimeError) else type(exc).__name__
                    report["failures"].append(dict(pair=pair, browser=name, error=reason))
                    raise SystemExit(f"Pair {pair} {name} failed: {reason}") from None
                report["samples" if pair else "warmup"].append(sample)
                print(pair or "warm-up", name, "private MiB", {
                    k: round(median(sample[k]["private_bytes"]) / 2**20, 2) for k in STAGES[:-1]
                }, flush=True)
    finally:
        if args.output:
            args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
