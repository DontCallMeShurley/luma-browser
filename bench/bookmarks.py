"""Compare the bookmark bar with Luma 0.5.0 in offline Playwright Chromium."""
import argparse
import base64
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
from statistics import median
import subprocess
import tomllib

import psutil
from playwright.sync_api import sync_playwright

BASELINE = "c1f417012e95c76e157f5a2da5a9290d5e76d33c"
HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
FIXTURE = (HERE / "bookmarks.js").read_text(encoding="utf-8")
WIDTHS = (1280, 840, 1600, 1080, 1280)
METRICS = ("render_ms", "resize4_ms", "suggestions8_ms")


def shell(revision):
    def read(name):
        if revision:
            return subprocess.check_output(
                ["git", "show", revision + ":" + name], cwd=ROOT,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        return (ROOT / name).read_bytes()

    def text(name):
        return read(name).decode("utf-8").replace("\r\n", "\n")

    images = {}
    for key in ("app", "g", "google", "yt", "chatgpt", "github", "maps", "vk", "wiki"):
        extension = {"app": "svg", "chatgpt": "svg", "wiki": "ico"}.get(key, "png")
        mime = {"svg": "svg+xml", "ico": "x-icon"}.get(extension, "png")
        data = base64.b64encode(read(f"ui/marks/{key}.{extension}")).decode("ascii")
        images[key] = f"data:image/{mime};base64,{data}"
    html = text("ui/shell.html")
    for marker, value in [
        ("/*STYLE*/", text("ui/style.css")), ("/*SCRIPT*/", text("ui/app.js")),
        ("LUMA_BUILD_VERSION", tomllib.loads(text("Cargo.toml"))["package"]["version"]),
        ("LUMA_TARGET_OS", "windows"),
        ("LUMA_BUILTIN_MARKS", json.dumps(images, sort_keys=True, separators=(",", ":"))),
    ]:
        if marker not in html:
            raise RuntimeError(f"Shell template no longer includes {marker}")
        html = html.replace(marker, value)
    return html


def sample(browser, html):
    context = browser.new_context(
        viewport={"width": WIDTHS[0], "height": 900}, device_scale_factor=1,
        offline=True, service_workers="block", locale="en-US",
    )
    problems = []
    try:
        context.route("**/*", lambda route: route.abort())
        page = context.new_page()
        page.set_default_timeout(5000)
        page.on("pageerror", lambda exc: problems.append(str(exc)))
        page.on("request", lambda req: problems.append("unexpected network request"))
        # Window listeners run in registration order. Start before Luma's resize
        # listeners and finish in the fixture immediately after the app handlers.
        marker = '<script>window.addEventListener("resize", () => window.qaResizeStart = performance.now())</script>'
        page.set_content(html.replace("<script>", marker + "<script>", 1), wait_until="load")
        page.evaluate(FIXTURE)
        for width in WIDTHS[1:]:
            page.set_viewport_size({"width": width, "height": 900})
            page.wait_for_function("w => window.qa.lastWidth === w", arg=width)
            page.evaluate("() => qa.checkResize()")
        result = page.evaluate("() => qa.finish()")
        if problems:
            raise RuntimeError(problems)
        if any(result[key] <= 0 for key in METRICS):
            raise RuntimeError("Non-positive measurement")
        return {key: [round(v, 3) for v in value] if isinstance(value, list) else round(value, 3)
                for key, value in result.items()}
    finally:
        context.close()


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--smoke", action="store_true", help="One untuned baseline check only")
    cli.add_argument("--pairs", type=int, default=6, help="Even number of recorded pairs")
    cli.add_argument("--output", type=Path, help="Save measured samples as JSON")
    args = cli.parse_args()
    if args.pairs < 2 or args.pairs % 2:
        cli.error("Provide a positive even number of pairs (at least 2)")
    if os.name == "nt":
        psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    pages = {"baseline": shell(BASELINE)}
    if not args.smoke:
        pages["candidate"] = shell(None)
        if pages["baseline"] == pages["candidate"]:
            cli.error("The two Luma shells are identical")
    samples = []
    report = {
        "baseline": BASELINE, "playwright": importlib.metadata.version("playwright"),
        "html_sha256": {k: hashlib.sha256(v.encode()).hexdigest() for k, v in pages.items()},
        "widths": WIDTHS, "samples": samples,
    }
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=[
            "--disable-background-networking", "--disable-component-update",
            "--disable-sync", "--no-proxy-server", "--host-resolver-rules=MAP * ~NOTFOUND",
        ])
        report["chromium"] = browser.version
        print("Chromium", browser.version, flush=True)
        try:
            counts = None
            for pair in range(1 if args.smoke else args.pairs + 1):
                order = list(pages) if pair % 2 or args.smoke else list(reversed(pages))
                for name in order:
                    stats = sample(browser, pages[name])
                    print(pair or ("smoke" if args.smoke else "warm-up"), name, stats, flush=True)
                    if counts is not None and stats["visible"] != counts:
                        raise RuntimeError("Visible bookmark counts differ from the other run")
                    counts = stats["visible"]
                    if pair:
                        samples.append(dict(pair=pair, variant=name, **stats))
        finally:
            browser.close()
    if args.smoke:
        print("Baseline smoke passed. No comparison was run.")
        return
    for metric in METRICS:
        baseline, candidate = [[r[metric] for r in samples if r["variant"] == variant]
                               for variant in ("baseline", "candidate")]
        for label, values in [("baseline", baseline), ("candidate", candidate)]:
            print(f"{metric} {label}: median {median(values):.2f} ms, range {min(values):.2f} to {max(values):.2f}")
        print(f"Ratio of medians for this operation: {median(baseline) / median(candidate):.2f}x")
    if args.output:
        args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
