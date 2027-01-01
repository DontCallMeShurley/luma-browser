"""Compare private bytes and working sets for one and eight tabs, then test Luma's unload action."""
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

import psutil

import windows_memory
from compare import Handler as LocalHandler, command, isolated_profile, select_launcher


HERE = Path(__file__).resolve().parent
PAGE = (HERE / "memory.html").read_text(encoding="utf-8")
PATHS = ["/", *(f"/page/{i}" for i in range(1, 8))]
STAGES = ("one", "eight", "after", "finish")
OFFSETS = [500, 1000, 1500]
METRICS = ("private_bytes", "working_set_bytes")
EX2_METRICS = (*METRICS, "private_working_set_bytes")
TYPING_FLAGS = {
    "cold": "--benchmark-typing",
    "warm": "--benchmark-typing-warm",
    "paste-cold": "--benchmark-paste",
    "paste-warm": "--benchmark-paste-warm",
    "paste-home-cold": "--benchmark-home-paste",
    "paste-home-warm": "--benchmark-home-paste-warm",
}
SAMPLING = "At each offset, the runner reads the browser and its enumerated descendants sequentially. "
PSUTIL = "One psutil memory_info() call per process provides both private_bytes (private commit) and working_set_bytes (rss). "
EX2 = (
    "One Windows K32GetProcessMemoryInfo EX2 call per process provides private_bytes (private commit), "
    "working_set_bytes (rss) and private_working_set_bytes (resident private pages, excluding shared pages). "
)
WORKLOAD = (
    "Each array entry sums the same process set. Working sets "
    "include shared resident pages, so summing across processes can count a page more than "
    "once. The working set total does not measure private memory or unique RAM use. "
    "The after stage follows unloading seven background tabs in Luma. Chrome retains all eight. "
    "one_to_eight_ms uses the server's monotonic clock from the first page's hold resuming "
    "after the one-tab samples, before its HTTP reply, through validation of the eighth "
    "page's loaded layout report. tab_layout_ms gives the seven cumulative offsets and "
    "tab_step_ms the consecutive intervals, including loopback traffic. For each new tab, "
    "tab_trace.get_ms is the cumulative offset at the validated page GET, before building "
    "the response. before_get_ms and after_get_ms split each step at that point. visibility "
    "records document visibility at each loaded report, separately from the later eight-tab check. "
    "Luma's test shell "
    "opens each tab on a page-title signal. Chrome clicks a local noopener _blank link with "
    "popup blocking disabled in its isolated process. The interval excludes startup, later "
    "all-tab visibility checks and memory sampling. It does not measure native click or paint latency."
)
METHOD = SAMPLING + PSUTIL + WORKLOAD
PAGE_CLOCKS = (
    " page_phases_ms contains seven sets of offsets from each document's own navigation start. "
    "response_end marks the main response end, load_start the load event, dom_start font readiness, "
    "and layout follows construction and forced layout of 1,500 rows, before the report POST. "
    "Compare differences within a page. These offsets do not share the server clock."
)


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


class MemoryServer(ThreadingHTTPServer):
    # Eight tabs can reply to the same broadcast together, alongside the
    # foreground hold request and speculative browser connections.
    request_queue_size = max(32, ThreadingHTTPServer.request_queue_size)


class Sequence:
    def __init__(self, browser, switch_test=False, *, measure_pages=False):
        self.luma = browser == "luma"
        self.switch_test = switch_test
        if switch_test and not self.luma:
            raise ValueError("Switch timing requires Luma's native tab bridge")
        self.token = secrets.token_hex(16)
        self.lock = Lock()
        self.error = None
        self.requested = 0
        self.loaded = []
        self.open_ticks = []
        self.get_ticks = []
        self.open_visibility = []
        self.page_phases = [] if measure_pages else None
        self.verified = {stage: {} for stage in ("one", "eight", "finish")}
        self.eight_verified = Event()
        self.held = set()
        self.release = {stage: Event() for stage in STAGES}
        self.ids = []

    def start_opening(self):
        start = time.perf_counter_ns()
        with self.lock:
            require(not self.open_ticks and self.release["one"].is_set() and self.complete("one"),
                    "Unexpected one-tab release")
            self.open_ticks.append(start)

    def opening_times(self):
        ticks, gets = self.open_ticks, self.get_ticks
        require(len(ticks) == 8 and len(gets) == len(self.open_visibility) == 7, "Incomplete tab timings")
        elapsed = [(tick - ticks[0]) / 1_000_000 for tick in ticks[1:]]
        steps = [(end - start) / 1_000_000 for start, end in zip(ticks, ticks[1:])]
        trace = dict(get_ms=[(tick - ticks[0]) / 1_000_000 for tick in gets],
                     before_get_ms=[(get - start) / 1_000_000 for start, get in zip(ticks, gets)],
                     after_get_ms=[(end - get) / 1_000_000 for get, end in zip(gets, ticks[1:])],
                     visibility=self.open_visibility.copy())
        result = dict(one_to_eight_ms=elapsed[-1], tab_layout_ms=elapsed, tab_step_ms=steps, tab_trace=trace)
        if self.page_phases is not None:
            require(len(self.page_phases) == 7, "Incomplete page phases")
            result["page_phases_ms"] = self.page_phases
        return result

    def page(self, path):
        n = self.requested
        restore = n == 8
        if n:
            require(self.release["finish" if restore else "one"].is_set(), "Early navigation")
            require(self.open_ticks, "Navigation before one-tab release")
        require(n < 8 or (self.luma and restore), "Extra page")
        require(n == len(self.loaded) and path == PATHS[n % 8], "Unexpected page order")
        if n and not restore:
            tick = time.perf_counter_ns()
            require(len(self.get_ticks) == n - 1 and len(self.open_ticks) == n and tick > self.open_ticks[-1],
                    "Invalid tab GET timing")
            self.get_ticks.append(tick)
        self.requested += 1
        config = dict(index=n % 8, token=self.token, chromeTest=not self.luma, restored=restore)
        config["switchTest"] = self.switch_test
        config["measurePage"] = self.page_phases is not None and 0 < n < 8
        return PAGE.replace("/*CONFIG*/", json.dumps(config)).encode()

    def receive(self, path, info):
        i = info["index"]
        require(type(i) is int and 0 <= i < 8, "Page index")
        require((info["rows"], info["height"], info["cell"]) == (1500, 30000, 400), "Page layout")
        visible = info["visibility"]
        require(visible in ("visible", "hidden"), "Unknown visibility")
        timed = path == "loaded" and i != 0 and self.page_phases is not None
        require(("phases" in info) == timed, "Missing or unexpected page phases")
        if path == "loaded":
            require(self.requested == len(self.loaded) + 1 and i == len(self.loaded) % 8, "Load order")
            if i:  # Exclude the initial layout and Luma's separate restoration of index zero.
                tick = time.perf_counter_ns()
                require(len(self.open_ticks) == len(self.get_ticks) == i and tick > self.get_ticks[-1],
                        "Invalid tab timing")
                if timed:
                    phases = info["phases"]
                    require(isinstance(phases, dict) and phases.keys() == {"response_end", "load_start", "dom_start", "layout"}
                            and all(type(t) in (int, float) and 0 < t < 39000 for t in phases.values())
                            and phases["response_end"] <= phases["load_start"]
                            <= phases["dom_start"] < phases["layout"],
                            "Invalid page phases")
                    # Only compare durations. Allow 1 ms for browser clock precision.
                    require(phases["layout"] - phases["response_end"] <= (tick - self.get_ticks[-1]) / 1e6 + 1,
                            "Page phases exceed the GET interval")
                    self.page_phases.append(phases)
                self.open_ticks.append(tick)
                self.open_visibility.append(visible)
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
            if self.switch_test and stage == "eight":
                if len(group) == 8:
                    self.eight_verified.set()
                if i == active:
                    return self.eight_verified
        else:
            require(action == "hold" and i == active and visible == "visible", "Wrong active page")
            require(len(self.held) < len(STAGES) and STAGES[len(self.held)] == stage, "Checkpoint order")
            require(not (self.switch_test and stage == "eight"), "Unexpected separate switch request")
            self.held.add(stage)
            return self.release[stage]

    def complete(self, stage):
        if stage not in self.held:
            return False
        if stage == "after":
            return True
        required = {0} if stage == "one" else {7} if stage == "finish" and self.luma else set(range(8))
        return self.verified[stage].keys() == required

    def hold_switch(self):
        with self.lock:
            require(self.switch_test and self.eight_verified.is_set() and self.held == {"one"}
                    and len(self.verified["eight"]) == 8, "Unexpected switch measurement")
            self.held.add("eight")
            return self.release["eight"]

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
        # Windows can expose the destination of the native rename before
        # the publishing handle closes. Retry only the read, never a sample.
        for attempt in range(4):
            try:
                raw = path.read_bytes()
                break
            except PermissionError:
                if attempt == 3:
                    raise
                time.sleep(0.01)
        ids = json.loads(raw)
        require(len(ids) == len(set(ids)) == (1 if stage == "one" else 8), "Native tab count")
        require(ids[:len(self.ids)] == self.ids, "Native tab identity or order changed")
        self.ids = ids
        return True


class Handler(LocalHandler):
    def hold_switch(self, seq):
        # Keep a single request for the foreground page. Opening a separate
        # connection after eight simultaneous reports can stall the workload.
        release = seq.hold_switch()
        phase = "ready"
        try:
            self.send_response(200)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(b"ready\nresume\n")))
            self.end_headers()
            self.wfile.write(b"ready\n")
            self.wfile.flush()
            if not release.wait(40):
                seq.error = "Timed out during the eight-tab switch checkpoint"
                return
            phase = "resume"
            self.wfile.write(b"resume\n")
        except OSError as exc:
            # Only this foreground response must stay open across the readings.
            # Report the failed phase without exposing the path or request token.
            self.close_connection = True
            with seq.lock:
                if seq.error is None:
                    seq.error = f"Eight-tab verification response failed at {phase} ({type(exc).__name__})"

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
            if gate is seq.eight_verified:
                return self.hold_switch(seq)
            if gate is seq.release["one"]:
                seq.start_opening()
            self.reply()
        except (KeyError, RuntimeError, TypeError, ValueError) as exc:
            seq.error = str(exc)
            self.send_error(400)


def tree_totals(tree, reader=None):
    """Read all counters together. A failed process read invalidates the entire sample."""
    private = working_set = private_working_set = 0
    for process in tree:
        if reader is None:
            info = process.memory_info()
            private += info.private
            working_set += info.rss
        else:
            commit, rss, resident = reader(process)
            private += commit
            working_set += rss
            private_working_set += resident
    if reader is not None:
        require(private_working_set > 0, "Missing private working set for the browser process tree")
        return private, working_set, private_working_set
    return private, working_set


def children_exited(children, timeout=10):
    """Wait only for the process identities captured by this run, within one deadline."""
    deadline = time.monotonic() + timeout
    try:
        return not psutil.wait_procs(list(children), timeout=timeout)[1]
    except psutil.AccessDenied:
        # Windows can refuse OpenProcess during teardown. Check the original
        # identities again without restarting the browser or taking new samples.
        pending = list(children)
        while pending:
            live = []
            for proc in pending:
                try:
                    if proc.is_running():
                        live.append(proc)
                except psutil.NoSuchProcess:
                    continue
                except psutil.AccessDenied:
                    live.append(proc)
            if not live:
                return True
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return False
            time.sleep(min(remaining, 0.05))
            pending = live
        return True


def snapshots(root, engine, children, reader=None):
    metrics = EX2_METRICS if reader is not None else METRICS
    readings = {metric: [] for metric in metrics}
    times, counts = [], []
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
                totals = tree_totals(tree, reader)
                break
            except psutil.NoSuchProcess:
                require(root.is_running(), "Browser exited during memory sampling")
                time.sleep(0.01)
        times.append(round(elapsed, 1))
        for key, value in zip(metrics, totals, strict=True):
            readings[key].append(value)
        counts.append(len(tree))
    return dict(elapsed_ms=times, **readings, processes=counts)


def stage_medians(sample, metric="private_bytes"):
    """Return one median in bytes per stage of a run, including older private-only runs."""
    if metric not in EX2_METRICS:
        raise ValueError(f"Unknown memory metric: {metric}")
    return {stage: median(sample[stage][metric]) for stage in STAGES[:-1]}


def sample_draft(seq, root, children):
    # One sample during the first draft. Never include the subsequent page load.
    seen = time.perf_counter()
    time.sleep(0.14)
    while True:
        require(time.perf_counter() - seen < 0.23, "Missed the draft sampling interval")
        try:
            tree = [root, *root.children(recursive=True)]
            children.update(tree[1:])
            require(any(p.name().lower() == "msedgewebview2.exe" for p in tree[1:]), "Missing engine process")
            private, resident = tree_totals(tree)
            break
        except psutil.NoSuchProcess:
            require(root.is_running(), "Browser exited during draft sampling")
            time.sleep(0.01)
    elapsed_ms = (time.perf_counter() - seen) * 1000
    with seq.lock:
        require(130 <= elapsed_ms < 245 and seq.requested == 1 and seq.loaded == [0],
                "Navigation overlapped the draft sample")
    return dict(after_marker_ms=round(elapsed_ms, 2), private_bytes=private,
                working_set_bytes=resident, processes=len(tree))


def measure(seq, root, folder, children, *, typing=None, reader=None, wake=False, desktop=None):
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
                if wake and stage == "one":
                    wait("one", lambda: seq.checkpoint(profile, "queued"), "seven sleeping tabs")
                    result["queued_ids"] = seq.ids.copy()
            engine = "msedgewebview2.exe" if seq.luma else "chrome.exe"
            if desktop and stage in ("one", "eight"):
                browser = "luma" if seq.luma else "chrome"
                bounds = desktop.wait_window(root, browser, time.perf_counter() + 2)
                result.setdefault("window_size", {})[stage] = bounds
            result[stage] = snapshots(root, engine, children, reader)
        seq.release[stage].set()
        # Synchronous paste and Enter leave no draft interval to sample.
        if stage == "one" and typing in ("cold", "warm"):
            wait("one", (profile / "benchmark-first-draft").is_file, "first address draft")
            result["first_draft"] = sample_draft(seq, root, children)
    if seq.luma:
        wait("reload", lambda: seq.checkpoint(profile, "restored"), "native checkpoint")
    require(not seq.error, seq.error)
    require(seq.loaded == list(range(8)) + ([0] if seq.luma else []), "Incomplete sequence")
    if typing is None:
        result.update(seq.opening_times())
    if seq.switch_test:
        timings = json.loads((profile / "benchmark-switches.json").read_bytes())
        require(len(timings) == 14 and all(0 < t < 39000 for t in timings), "Switch durations")
        result["switch_ms"] = timings
    result.update(loads=seq.loaded, visible={
        stage: [group[i] for i in sorted(group)] for stage, group in seq.verified.items()})
    return result


def luma_flags(browser, reduce_background, *, typing=None, switch_test=False, idle=False, next_view=None, wake=False,
               spare_renderer=False):
    if type(spare_renderer) is not bool or (spare_renderer and (next_view is not True or wake)):
        raise ValueError("Spare renderer requires the prepared tab workload")
    if type(wake) is not bool or (wake and next_view is None):
        raise ValueError("Wake timing requires the paired Luma next-view workload")
    if next_view is not None and (type(next_view) is not bool or browser != "luma" or
                                  reduce_background or switch_test or idle or typing is not None):
        raise ValueError("Next-view comparison requires the ordinary Luma memory workload")
    if idle and (browser != "luma" or not switch_test or reduce_background or typing is not None):
        raise ValueError("Idle pause requires the Luma switch test without memory reduction or typing")
    if typing is not None:
        if (browser != "luma" or not isinstance(typing, str) or typing not in TYPING_FLAGS or
                reduce_background or switch_test):
            raise ValueError("Choose one cold or warm typing or paste mode in the Luma memory workload")
        return ["--benchmark-memory", TYPING_FLAGS[typing]]
    if browser != "luma":
        if reduce_background:
            raise ValueError("Reduced background memory is a Luma-only experiment")
        return []
    flags = ["--benchmark-memory"]
    if reduce_background:
        flags.append("--benchmark-memory-low")
    if idle:
        flags.append("--benchmark-memory-idle")
    if wake:
        flags.append("--benchmark-wake-warm" if next_view else "--benchmark-wake")
    elif next_view:
        flags.append("--benchmark-next-renderer" if spare_renderer else "--benchmark-next-view")
    return flags


def native_tab_phases(rows, ids):
    """Attribute controller setup separately. Navigation completion is not the page layout signal."""
    phases = ("request", "controller", "navigate", "complete")
    require(len(rows) == 28 and len(ids) == 8 and len(set(ids)) == 8, "Native tab timing count")
    result, previous = [], 0
    for i, tab in enumerate(ids[1:]):
        times = {}
        for j, phase in enumerate(phases):
            key, label, stamp = rows[i * 4 + j]
            require(key == tab and label == phase and math.isfinite(stamp) and previous <= stamp,
                    "Unexpected native tab timing")
            times[phase] = previous = stamp
        result.append(times)
    return result


def typed_tab_times(profile, ids, mode):
    """Require seven timed submissions to the same tabs observed at the native checkpoints."""
    require(isinstance(mode, str) and mode in TYPING_FLAGS, "Unknown typing mode")
    paste = mode.startswith("paste-")
    home = mode.startswith("paste-home-")
    warm = mode.endswith("warm")
    try:
        trace = json.loads((profile / "benchmark-typing.json").read_bytes())
    except (OSError, ValueError):
        raise RuntimeError("Missing or invalid typing trace") from None
    vectors = {"times", "delays", "ids", "prepared", "pending"}
    if home:
        vectors.update(("lead", "opening"))
    require(isinstance(trace, dict) and set(trace) == vectors | {"paste"} and
            all(isinstance(trace[k], list) and len(trace[k]) == 7 for k in vectors), "Typing trace shape")
    require(trace["paste"] is paste, "Unexpected typing mode")
    require(len(ids) == 8 and all(type(i) is int and 0 < i < 2**53 for i in ids + trace["ids"]) and
            len(set(ids)) == 8 and trace["ids"] == ids[1:], "Typed tab identity or order changed")
    require(all(type(t) in (int, float) and 0 < t < 39000 for t in trace["times"]), "Typing durations")
    minimum = 0 if paste else 250
    require(all(type(t) in (int, float) and minimum <= t < 5000 for t in trace["delays"]), "Draft delays")
    require(all(type(ready) is bool and type(pending) is bool and not (ready and pending) and
                (warm or not (ready or pending)) for ready, pending in zip(trace["prepared"], trace["pending"])),
            "Unexpected controller preparation")
    result = dict(typing_ms=trace["times"], draft_ms=trace["delays"],
                  typed_ids=trace["ids"], prepared=trace["prepared"], pending=trace["pending"], paste=paste)
    if home:
        # All three intervals are inside the new-tab clock. Allow 1 µs for rounding.
        require(all(type(lead) in (int, float) and 110 <= lead < 2000
                    and type(total) in (int, float) and 0 < total < 39000
                    and total + 0.001 >= lead + draft + typing
                    for lead, total, draft, typing in zip(trace["lead"], trace["opening"],
                                                          trace["delays"], trace["times"])),
                "Home paste lead or new-tab duration")
        result.update(lead_ms=trace["lead"], opening_ms=trace["opening"])
    return result


def run(browser, exe, *, reduce_background=False, switch_test=False, typing=None, idle=False,
        next_view=None, wake=False, prepared=False, spare_renderer=False, desktop=None):
    if spare_renderer and not prepared:
        raise ValueError("A spare renderer requires prepared browsing")
    ordinary = typing is None and not switch_test and not reduce_background and next_view is None
    if prepared:
        # Keep EX2 and browser phase probes identical to the Chrome comparison.
        if not ordinary or wake or idle or browser != "luma":
            raise ValueError("Prepared browsing requires the ordinary Luma workload")
        next_view = True
    flags = luma_flags(browser, reduce_background, typing=typing, switch_test=switch_test, idle=idle,
                       next_view=next_view, wake=wake, spare_renderer=spare_renderer)
    reader = windows_memory.reader() if ordinary or wake else None
    if wake:
        require(reader is not None, "The wake comparison requires private working set counters")
    with (isolated_profile("luma-memory-") as folder,
          MemoryServer(("127.0.0.1", 0), Handler) as server):
        seq = server.seq = Sequence(browser, switch_test, measure_pages=ordinary)
        server.host = f"127.0.0.1:{server.server_port}"
        args, env = command(browser, exe, folder, server.server_port)
        if seq.luma:
            args.extend(flags)
        else:
            # Only this disposable process opens the seven loopback links.
            args.insert(-1, "--disable-popup-blocking")
        startup = subprocess.STARTUPINFO()
        startup.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        startup.wShowWindow = subprocess.SW_HIDE
        children = set()
        launch = select_launcher(desktop, browser, args, env, subprocess.Popen)
        with launch(
            args, env=env, startupinfo=startup,
            creationflags=subprocess.CREATE_NO_WINDOW | subprocess.BELOW_NORMAL_PRIORITY_CLASS,
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        ) as process:
            root = psutil.Process(process.pid)
            Thread(target=server.serve_forever, args=(0.05,), daemon=True).start()
            try:
                result = measure(seq, root, folder, children, typing=typing, reader=reader, wake=wake, desktop=desktop)
                try:
                    require(process.wait(timeout=5) == 0, "Browser shutdown failed")
                    result["shutdown"] = "browser"
                except subprocess.TimeoutExpired:
                    require(not seq.luma, "Luma did not exit after reload")
                    result["shutdown"] = "runner"
            finally:
                seq.eight_verified.set()
                for gate in seq.release.values():
                    gate.set()
                if process.poll() is None:
                    process.kill()
                    process.wait()
                server.shutdown()
                time.sleep(0.6)
            require(not seq.error, seq.error)
            require(children_exited(children), "Children survived shutdown")
            profile = Path(folder) / f"LumaCheck-{root.pid}"
            trace = profile / "benchmark-open-tabs.json"
            if typing is not None:
                result.update(typed_tab_times(profile, seq.ids, typing))
            elif seq.luma and trace.is_file():
                result["native_tab_phases_ms"] = native_tab_phases(json.loads(trace.read_bytes()), seq.ids)
            # Only the local paired trial checks for a receipt in either arm.
            if next_view is not None:
                receipt = profile / "benchmark-next-view.json"
                require(receipt.is_file() == next_view, "Unexpected next-view activation")
                if next_view:
                    result["next_view"] = json.loads(receipt.read_bytes())
            return result


def opening_summary(samples):
    summary = {}
    for name in ("luma", "chrome"):
        times = [s["one_to_eight_ms"] for s in samples if s["browser"] == name]
        summary[name] = dict(one_to_eight_ms=dict(median=median(times), min=min(times), max=max(times)))
    return summary


def main():
    cli = argparse.ArgumentParser(description=__doc__, epilog=SAMPLING + EX2 + WORKLOAD + PAGE_CLOCKS)
    cli.add_argument("--luma", type=Path, default=HERE.parent / "Luma.exe")
    chrome = Path(os.environ.get("ProgramFiles", "")) / "Google/Chrome/Application/chrome.exe"
    cli.add_argument("--chrome", type=Path, default=chrome)
    cli.add_argument("--pairs", type=int, default=6)
    cli.add_argument("--output", type=Path)
    cli.add_argument("--prepare-next-view", action="store_true",
                     help="Enable Keep a new tab ready for the Luma arm of the Chrome comparison")
    cli.add_argument("--require-private-working-set", action="store_true",
                     help="Fail before launch if Windows EX2 private resident counters are unavailable")
    args = cli.parse_args()
    browsers = {"luma": args.luma.resolve(), "chrome": args.chrome.resolve()}
    if os.name != "nt" or args.pairs < 1 or not all(exe.is_file() for exe in browsers.values()):
        cli.error("Provide two Windows executables and a positive pair count")
    extended = windows_memory.reader() is not None
    if not extended:
        if args.require_private_working_set:
            cli.error("Windows EX2 private working set counters are unavailable")
        print("Windows EX2 unavailable. Reporting only private commit and summed working sets.", flush=True)
    method = SAMPLING + (EX2 if extended else PSUTIL) + WORKLOAD + PAGE_CLOCKS
    if args.prepare_next_view:
        method += " Luma keeps one blank controller ready for up to ten seconds. The first reservation can start before timing."
    report = dict(method=method, offsets_ms=OFFSETS, rows_per_tab=1500, warmup=[], samples=[], failures=[])
    try:
        for pair in range(args.pairs + 1):
            for name in list(browsers) if pair % 2 else list(reversed(browsers)):
                try:
                    options = {"prepared": True} if name == "luma" and args.prepare_next_view else {}
                    sample = dict(pair=pair, browser=name, **run(name, browsers[name], **options))
                except (OSError, RuntimeError, psutil.Error) as exc:
                    reason = str(exc) if isinstance(exc, RuntimeError) else type(exc).__name__
                    report["failures"].append(dict(pair=pair, browser=name, error=reason))
                    raise SystemExit(f"Pair {pair} {name} failed: {reason}") from None
                report["samples" if pair else "warmup"].append(sample)
                print(pair or "warm-up", name, "one to eight tabs (ms)", sample["one_to_eight_ms"], flush=True)
                metrics = EX2_METRICS if extended else METRICS
                for metric, label in zip(metrics, ("private commit MiB", "summed working set MiB", "private resident MiB")):
                    values = stage_medians(sample, metric)
                    print(pair or "warm-up", name, label,
                          {k: round(v / 2**20, 2) for k, v in values.items()}, flush=True)
        report["summary"] = opening_summary(report["samples"])
    finally:
        if args.output:
            args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
