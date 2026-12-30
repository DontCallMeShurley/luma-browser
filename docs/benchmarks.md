# Luma 0.5.0 and Chrome on Windows

Chrome reached the page load signal sooner at the median. Luma used about
23% less private memory. **All three timing ranges overlapped.**
These results describe one synthetic page on one PC. Hidden Luma and headless
Chrome can schedule work differently.

Each cell shows the median followed by the minimum and maximum across six runs.

| Measurement | Luma 0.5.0 (hidden) | Chrome 159 (headless) |
| --- | ---: | ---: |
| Launch to page load signal, ms | 475.45 (437.1–527.8) | 434.15 (388.3–497.5) |
| JavaScript integer loop, ms | 8.50 (7.9–9.4) | 9.20 (8.7–10.3) |
| DOM creation and layout, ms | 108.90 (96.4–115.3) | 108.60 (92.3–119.6) |
| Process tree private memory, MiB | 287.00 (286.2–292.6) | 372.80 (365.5–382.1) |

[All 12 samples in launch order](../bench/windows-0.5.0.json) ·
[Runner](../bench/compare.py) · [Test page](../bench/workload.html)

## What the test measures

The PC ran Windows 11 x64 build 26300 with 6 physical cores, 12 logical
processors and 32 GiB of RAM. The test used the locally packaged 0.5.0 build with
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

## Run it locally

Use Windows x64, Python 3.11 or newer, Chrome, WebView2 and a [release build
of Luma](../CONTRIBUTING.md). Run from the repository root.

```powershell
python -m pip install psutil==7.2.2
python bench/compare.py --output local-results.json
```

The runner looks for `Luma.exe` at the repository root and Chrome in Program
Files. Use `--luma` and `--chrome` to select other executable paths. Omit
`--output` to print results without writing a file.
