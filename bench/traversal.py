"""Time four script-driven Back and four Forward traversals in each isolated Windows browser."""
import argparse
import json
import math
import os
from pathlib import Path
from statistics import median
import time

import navigation


HERE = Path(__file__).resolve().parent
# Only these top-frame codes may leave the document or enter a benchmark report.
REASON_CODES = (
    "back-forward-cache-disabled", "broadcastchannel", "cache-control-no-store",
    "cache-disabled", "cache-flushed", "cache-limit", "fetch", "internal-error",
    "lock", "masked", "navigation-failure", "non-trivial-browsing-context-group",
    "outstanding-network-request", "related-active-contents", "request-method-not-get",
    "response-cache-control-no-store", "serviceworker-added", "serviceworker-claimed",
    "serviceworker-messaged", "serviceworker-version-activated", "timeout",
    "unload-handler", "unload-listener", "unspecified", "websocket", "webtransport",
)
REASON_LIMIT = 4
PAGE = ((HERE / "traversal.html").read_bytes()
        .replace(b"REASON_CODES", json.dumps(REASON_CODES).encode("ascii"))
        .replace(b"REASON_LIMIT", str(REASON_LIMIT).encode("ascii")))
PAGES = [0, 1, 2, 3, 4, 3, 2, 1, 0, 1, 2, 3, 4]
PATHS = [f"/step/{i}" if i else "/" for i in PAGES] + ["/finish"]
LIMITS = (
    "Five untimed same-origin pages, then history.back() four times and history.forward() "
    "four times. Each interval includes a sessionStorage timestamp handoff and ends at "
    "verified layout after pageshow and font readiness. Documents allow private caching for two minutes. "
    "Restores use pageshow.persisted. Other traversals must report back_forward. "
    "After timing, misses record up to four top-frame notRestoredReasons codes "
    "(unknown codes become other). These diagnostics never determine restores. "
    "Settling, layout reporting and Luma shell/history confirmation waits are outside the timer. "
    "Hidden Luma and headless Chrome measure neither native button input nor presentation. "
    "Each process uses a fresh profile. Eight correlated timings give one median per process "
    "and one per direction. Restore counts sum measured launches only."
)


def restore_diagnostic(restored, value):
    # A restored document can retain the original navigation entry's stale reasons.
    reasons = []
    if restored:
        status = "restored"
    elif value == "unsupported":
        status = "unsupported"
    elif value is None:
        status = "null"
    elif isinstance(value, list):
        status = "reported" if value else "empty"
        reasons = [code if code in REASON_CODES else "other" for code in value[:REASON_LIMIT]]
    else:
        status = "unavailable"
    return dict(status=status, reasons=reasons)


class Sequence(navigation.Sequence):
    def __init__(self):
        super().__init__()
        self.keys = []
        self.origins = {}
        self.restored = []
        self.fetched = []
        self.types = []
        self.diagnostics = []

    def page(self, path):
        self.claim("GET " + path)
        page = PAGES[self.step]
        body = PAGE.replace(b"RUN_TOKEN", self.token.encode("ascii"))
        body = body.replace(b"PAGE_NUMBER", str(page).encode("ascii"))
        # Page 4 links to /finish, used only after the final Forward.
        link = PATHS[page + 1] if page < 4 else "/finish"
        self.expected = "POST /layout"
        return body.replace(b"NEXT_PATH", link.encode("ascii"))

    def layout(self, data, received):
        step = self.step
        if step >= len(PAGES):
            raise ValueError("Extra layout after the final traversal")
        # A history traversal can show an earlier document without a new GET.
        fetched = self.expected == "POST /layout"
        self.claim("POST /layout" if fetched or step < 5 else "GET " + PATHS[step])
        if (data.get("run") != self.token or data.get("path") != PATHS[step] or
                data.get("valid") is not True or type(data.get("restored")) is not bool):
            raise ValueError("Wrong launch, path, pageshow or layout")
        key, index, length = data["key"], data["index"], data["length"]
        if (not isinstance(key, str) or not 0 < len(key) <= 128 or type(index) is not int or
                type(length) is not int or not 0 <= index < length):
            raise ValueError("Missing or invalid browser entry identity")
        page, restored, kind = PAGES[step], data["restored"], data["type"]
        if step == 0:
            self.first_index, self.first_length = index, length
        if index != self.first_index + page or length != self.first_length + min(step, 4):
            raise ValueError(f"Unexpected browser entry index or history length, got {index}/{length}, "
                             f"expected {self.first_index + page}/{self.first_length + min(step, 4)}")
        if step < 5:
            if kind != "navigate" or restored or key in self.keys:
                raise ValueError("Expected a fresh history entry during setup")
        elif key != self.keys[page] or kind not in ("navigate", "back_forward"):
            raise ValueError("Wrong history entry or navigation type")
        elif restored and fetched or not restored and kind != "back_forward":
            raise ValueError("Expected a restored document or a back_forward navigation")

        origin, elapsed, loaded = data["origin"], data["elapsed"], data["loaded"]
        if not all(type(v) in (int, float) and math.isfinite(v) for v in (origin, elapsed, loaded)):
            raise ValueError("Invalid page clock")
        end = origin + elapsed
        if not (origin > 0 and 0 < loaded <= elapsed and math.isfinite(end)):
            raise ValueError("Layout reported before load")
        if step == 0:
            if data["prior"] is not None:
                raise ValueError("Expected a fresh tab")
        else:
            parts = data["prior"].split(":")
            if len(parts) != 3 or parts[:2] != [self.token, str(step)]:
                raise ValueError("Lost same-tab handoff or wrong traversal ordinal")
            start = float(parts[2])
            duration = end - start
            # A restored document retains its old time origin. Validate the interval
            # against the enclosing host interval without mixing clock domains.
            bound = (received - self.released) * 1000
            if (start < self.previous + navigation.SETTLE_MS - 1 or not 0 < duration <= bound + 1
                    or (restored and origin != self.origins[page]) or (not restored and start > origin + 1)):
                raise ValueError("Inconsistent document clock or overlapping traversals")
            if step >= 5:
                self.timings.append(round(duration, 3))
                self.restored.append(restored)
                self.fetched.append(fetched)
                self.types.append(kind)
                self.diagnostics.append(restore_diagnostic(restored, data.get("notRestoredReasons", "unavailable")))
        if step < 5:
            self.keys.append(key)
        self.origins[page] = origin
        self.previous = end

    def finish(self):
        self.claim("GET /finish")
        if len(self.timings) != 8 or len(self.extra_waits) != len(PAGES):
            raise ValueError("Incomplete traversal sequence")


class Handler(navigation.Handler):
    def respond(self):
        received = time.perf_counter()
        seq = self.server.seq
        if self.headers.get("Host") != self.server.host or (
            self.command == "POST" and self.headers.get("Origin") != "http://" + self.server.host
        ):
            return self.send_error(403)
        try:
            if self.command == "GET" and self.path == "/finish":
                seq.finish()
                self.reply(b"<!doctype html><title>Done</title><script>window.close()</script>")
                seq.done.set()
            elif self.command == "GET":
                self.reply(seq.page(self.path), cache="private, max-age=120")
            elif self.path == "/layout":
                size = int(self.headers.get("Content-Length", "0"))
                if not 0 < size < 1024:
                    raise ValueError("Invalid report size")
                seq.layout(json.loads(self.rfile.read(size)), received)
                seq.settle(PATHS)
                self.reply(str(seq.step).encode("ascii"))
            else:
                raise ValueError("Unexpected traversal endpoint")
        except (ValueError, AttributeError, KeyError, TypeError, OverflowError, OSError) as exc:
            if not seq.done.is_set():
                seq.error = str(exc) if type(exc) is ValueError else "Invalid or interrupted request"
                seq.done.set()
            self.send_error(400)


def run(name, exe, sample, *, cache_trial=False):
    seq = Sequence()
    sample.update(traversal_ms=seq.timings, restored=seq.restored, fetched=seq.fetched,
                  navigation_type=seq.types, extra_wait_ms=seq.extra_waits,
                  not_restored_reasons=seq.diagnostics)
    options = {"cache_trial": True} if cache_trial else {}
    navigation.launch(name, exe, sample, seq, Handler, "--benchmark-traversal", **options)
    sample.update(median_ms=median(seq.timings), back_median_ms=median(seq.timings[:4]),
                  forward_median_ms=median(seq.timings[4:]), restores=sum(seq.restored),
                  back_restores=sum(seq.restored[:4]), forward_restores=sum(seq.restored[4:]))


def summarize(samples, name):
    rows = [s for s in samples if s["browser"] == name]
    summary = {}
    for label, prefix in (("combined", ""), ("back", "back_"), ("forward", "forward_")):
        values = [s[prefix + "median_ms"] for s in rows]
        summary[label] = dict(median_ms=median(values), min_ms=min(values), max_ms=max(values),
                              restores=sum(s[prefix + "restores"] for s in rows))
    return summary


def main():
    cli = argparse.ArgumentParser(description=__doc__, epilog=LIMITS)
    cli.add_argument("--luma", type=Path, default=HERE.parent / "Luma.exe")
    default_chrome = Path(os.environ.get("ProgramFiles", "")) / "Google/Chrome/Application/chrome.exe"
    cli.add_argument("--chrome", type=Path, default=default_chrome)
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
    report = dict(method=LIMITS, pages=PAGES, settle_ms=navigation.SETTLE_MS,
                  marker_grace_ms=navigation.GRACE_MS, warmup=[], samples=[], failures=[], summary={})
    try:
        for pair in range(1 if args.check else args.pairs + 1):
            for name in (browsers if pair % 2 else reversed(browsers)):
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
            print("Both traversal sequences passed. No benchmark summary or output file.")
            return
        for name in browsers:
            report["summary"][name] = summarize(report["samples"], name)
            print(name, "process medians and restores", report["summary"][name], flush=True)
    finally:
        if args.output:
            args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
