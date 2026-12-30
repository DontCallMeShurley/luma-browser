# Luma 0.5.1 and Chrome on Windows

Luma took 12% longer to reach the local page load signal and used about
23% less private memory at the median. The JavaScript and DOM timing ranges overlapped.
These results describe one synthetic page on one PC. Hidden Luma and headless
Chrome can schedule work differently.

Each cell shows the median followed by the minimum and maximum across six runs.

| Measurement | Luma 0.5.1 (hidden) | Chrome 159 (headless) |
| --- | ---: | ---: |
| Launch to page load signal, ms | 456.60 (430.7–470.5) | 407.75 (386.6–421.3) |
| JavaScript integer loop, ms | 8.55 (8.0–9.0) | 9.25 (8.8–11.3) |
| DOM creation and layout, ms | 102.10 (91.0–107.6) | 106.10 (96.3–120.1) |
| Process tree private memory, MiB | 288.30 (286.6–292.6) | 373.10 (365.0–378.0) |

[All 12 samples in launch order](../bench/windows-0.5.1.json) ·
[Original runner](https://github.com/DontCallMeShurley/luma-browser/blob/fe9d84e375a9ef3bb25977c80d81f219cad97811/bench/compare.py) · [Original test page](https://github.com/DontCallMeShurley/luma-browser/blob/fe9d84e375a9ef3bb25977c80d81f219cad97811/bench/workload.html)

## What the test measures

The PC ran Windows 11 x64 build 26300 with 6 physical cores, 12 logical
processors and 32 GiB of RAM. The test used the locally packaged 0.5.1 build with
WebView2 159.0.4402.78 and Google Chrome 159.0.8154.113.

The runner discarded one warm-up pair, then alternated which browser launched
first in each measured pair. Each launch started a new process at below-normal
priority with a fresh temporary profile. The runner left Windows file caches intact.
Both browsers loaded the same page from a local loopback server.
Luma used its hidden test window and the normal controller setup for a restored
active page. Chrome used its new headless mode. The browser engines, process
models and command-line flags differ. No main browser profile was used.

- **Launch** runs from the Python launch call to receipt of a local request
  sent by the page's `load` handler. This includes profile setup and excludes
  the two timed page tasks. It does not measure when a visible window is usable.
- **Page tasks** use `performance.now()` to time four million integer updates,
  then creation of 1,500 two-column rows and five forced layouts. The runner
  checks the calculation and final geometry before accepting a run.
- **Memory** sums Windows private bytes for the launched process and its
  descendants about 500 ms after the server receives the page results. This
  measures committed private memory at one instant. It excludes shared pages
  and says little about peak usage or physical RAM in use.

Background activity, browser updates and hardware can change these numbers.
The test does not cover real sites, network latency, visible rendering,
scrolling, tab restoration or memory use over a longer session.

## Run the current Windows comparison

The [current runner](../bench/compare.py) and [test page](../bench/workload.html)
use a stricter threshold than the 0.5.1 table above. Build Luma from this checkout.
Older binaries cannot signal shell readiness. Compare fresh pairs only.

- `page_ms` measures launch through the same page signal in both browsers.
  After load and font readiness, the page checks for a nonempty text box
  intersecting the viewport. This forces layout before contacting the server.
- `startup_ms` also waits for Luma's shell to confirm its selected tab,
  address and layout after receiving startup state. The runner checks a file in
  the fresh test profile, polling every 2 ms if needed. This includes signaling
  and scheduling overhead. Chrome headless has no comparable toolbar signal,
  so its startup value equals its page value. Both page tasks wait for release.
- `page_fcp_from_navigation_ms` is an optional first contentful paint timestamp
  relative to page navigation. It is null if unavailable after the memory sample.
  Neither hidden mode measures a visible, interactive browser window.

Use Windows x64, Python 3.11 or newer, Chrome, WebView2 and a [release build
of Luma](../CONTRIBUTING.md). Run from the repository root.

```powershell
python -m pip install psutil==7.2.2
python bench/compare.py --output local-results.json
```

The runner looks for `Luma.exe` at the repository root and Chrome in Program
Files. Use `--luma` and `--chrome` to select other executable paths. Omit
`--output` to print results without writing a file.

## Bookmark bar in Luma 0.5.0 and 0.5.1

This separate test compares two versions of Luma's Windows interface in the
same headless Chromium 145.0.7632.6. It measures synchronous JavaScript and
layout with 1,000 synthetic bookmarks. It excludes painting, startup, the
native message bridge and the time to open the overflow menu.

| Operation, median in ms | Luma 0.5.0 | Luma 0.5.1 |
| --- | ---: | ---: |
| Apply the library and lay out the bar | 27.55 | 6.75 |
| Handle four window resizes in total | 68.10 | 4.05 |
| Show suggestions for eight inputs in total | 6.50 | 5.40 |

After a warm-up pair, the test recorded six alternating pairs in fresh offline
contexts. Each run started at 1280 CSS pixels and resized to 840, 1600, 1080
and 1280. Both versions showed the same links in order at all five widths.
The fixture also checks folders, overflow, empty lists and search results.

Use a Git checkout with the [0.5.0 source commit](https://github.com/DontCallMeShurley/luma-browser/commit/c1f417012e95c76e157f5a2da5a9290d5e76d33c)
in its history. The runner compares that commit with the working tree.

```powershell
python -m pip install psutil==7.2.2 playwright==1.58.0
python -m playwright install chromium
python bench/bookmarks.py --output local-bookmarks.json
```

[Bookmark samples](../bench/bookmarks-0.5.1.json) · [Runner](../bench/bookmarks.py) · [Fixture](../bench/bookmarks.js) · [Previous Chrome comparison](../bench/windows-0.5.0.json)
