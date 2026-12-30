# Luma performance

## Luma 0.11.0 and Chrome on Windows

Luma used 21% less time to reach layout after a link click and 24% less private memory at the median. It took 8% longer to launch. Luma reached layout sooner in all six navigation pairs and four of twelve launch pairs. It used less private memory in all twelve launch pairs. Startup varied widely on this VM. The table includes both browsers’ slowest launches. These synthetic results cannot establish a speedup on live sites.

| Median (minimum–maximum) | Luma 0.11.0 | Chrome 159 |
| --- | ---: | ---: |
| Launch to local page layout, ms | 1548.05 (1273.40–2833.70) | 1432.00 (1166.40–5852.50) |
| Same-tab link to layout, ms | 12.18 (11.80–13.05) | 15.38 (15.25–15.50) |
| JavaScript integer loop, ms | 9.00 (8.20–9.40) | 8.60 (8.20–9.60) |
| DOM creation and layout, ms | 84.90 (82.50–94.00) | 85.55 (82.70–100.00) |
| Private memory, MiB | 208.30 (206.20–213.70) | 273.85 (271.30–277.90) |

[Windows samples and machine details](../bench/windows-0.11.0.json) · [Performance run](https://github.com/DontCallMeShurley/luma-browser/actions/runs/52662526314) · [Tested source](https://github.com/DontCallMeShurley/luma-browser/tree/dc710a03922cfa3af123907123caa531e7a2ec74)

The GitHub-hosted Microsoft Windows Server 2025 Datacenter VM used build 26100, AMD EPYC 9V74 80-Core Processor, 4 logical processors and 16,379 MiB RAM. The runner reported installed WebView2 158.0.4370.61 and Chrome 159.0.8154.59. The final build also adjusts the tab menu height in short windows. That menu stays closed during these tests. Compare browsers within each run. The hosted hardware can change between runs.

The launch test alternated the order of hidden Luma and headless Chrome across 12 pairs after a warm-up pair. Both used fresh profiles and the same loopback page. The runner did not clear Windows file caches. Luma's launch harness supplies a synthetic startup URL and skips normal visit persistence. The table uses the common page signal. Waiting for Luma's toolbar as well took 1548.25 ms at the median.

After readiness, the page ran four million integer updates, created 1,500 two-column rows and forced five layouts. The runner verified the results and sampled process-tree private bytes after 500 ms. This single sample excludes shared memory and cannot establish peak usage.

## Following links in one tab

The [navigation runner](../bench/navigation.py) starts a fresh process and profile for each browser. After one warm-up pair it alternates the launch order across six pairs. In each process a [loopback page](../bench/navigation.html) follows eight same-origin links in the same tab. The clock starts just before the script passes a timestamp through `window.name` and clicks a link. It stops after load, font readiness and a layout check on the next link. Each observation is the median of the eight correlated transitions in one process. The table gives the median and range of those six observations per browser.

The runner waits at least 220 ms between reports and the next click. Luma takes its normal visit path, including zoom and history updates. Before the next click the runner requires confirmation of the selected tab, address and history. These checks can finish outside the timed interval. Chrome has no equivalent toolbar check. The test excludes startup, settling, network latency to remote sites and visible presentation. The measured runs required no extra waiting. All six Luma processes exited themselves. The runner closed all six isolated Chrome processes after successful completion because they stayed open after the final page.

## Switching between loaded tabs

Selecting another loaded tab now updates the two affected tab controls in place. Luma still rebuilds the strip when a tab is added, moved or removed, or when a title, icon or other tab property changes.

| Time for 24 switches, median (minimum–maximum) | Luma 0.10.0 | Luma 0.11.0 |
| --- | ---: | ---: |
| Chromium 145 | 58.9 ms (55.3–62.8) | 8.2 ms (7.9–8.7) |
| WebKit 26 | 89 ms (85–92) | 18 ms (18–22) |

The [offline benchmark](../bench/tab_switch.py) compared the [0.10.0 interface](https://github.com/DontCallMeShurley/luma-browser/tree/8c20699d5f53fd762acf1b36fa688d19837dfe85) with [0.11.0](https://github.com/DontCallMeShurley/luma-browser/tree/dc710a03922cfa3af123907123caa531e7a2ec74) on Ubuntu 24.04 using Playwright 1.58.0. After one warm-up pair, each engine ran six alternating pairs at 1280 × 900. Each batch selected 24 positions across 64 simulated loaded tabs, including two pinned tabs and two muted tabs. The test checks the active tab, address and visibility after each switch. It also checks keyboard focus targets and node reuse during warm-up.

Timings include JSON decoding, dispatch, address and selection readback and forced layout. They exclude the native process, actual page activation, transport, disk access, network and paint. Both columns measure Luma's interface. [Raw samples and tab sequence](../bench/tab-switch-0.11.0.json)

To reproduce, [install Playwright](../CONTRIBUTING.md#feature-comparison) and run `python bench/tab_switch.py --pairs 6 --output tab-switch.json` with the 0.10.0 commit available locally.

## Run the current Windows comparison

The [current runner](../bench/compare.py) and [test page](../bench/workload.html)
use a stricter threshold than the archived 0.5.1 test. Build Luma from this checkout.
Older binaries cannot signal shell readiness. Compare fresh pairs only. The [Performance workflow](../.github/workflows/performance.yml) runs on demand and on selected changes to desktop test branches. It has read-only repository access.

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
  These hidden tests cannot establish when a visible browser window becomes interactive.

Use Windows x64, Python 3.11 or newer, Chrome, WebView2 and a [release build
of Luma](../CONTRIBUTING.md). Run from the repository root.

```powershell
python -m pip install psutil==7.2.2
python bench/compare.py --luma dist/Luma.exe --pairs 12 --output local-results.json
python bench/navigation.py --luma dist/Luma.exe --pairs 6 --output local-navigation.json
```

The runner looks for `Luma.exe` at the repository root and Chrome in Program
Files. Use `--luma` and `--chrome` to select other executable paths. Omit
`--output` to print results without writing a file. Use `--check` with the navigation runner for one validation launch per browser.

After [setting up Playwright](../CONTRIBUTING.md#feature-comparison), run `python bench/history_filters.py` and `python bench/history_delta.py --pairs 6` with the baseline commit available locally. On Windows, `.\build.ps1 -Package -MeasureBackups` reproduces the backup test.

## Archive · Luma 0.10.0 and Chrome on Windows

On one virtual machine Luma reached layout after a link click in 20% less time at the median and used 24% less private memory. It took 3% longer to launch. Luma reached layout sooner in all six navigation pairs and six of twelve launch pairs. It used less private memory in every launch pair. These synthetic results do not establish a speedup on live websites.

| Median (minimum–maximum) | Luma 0.10.0 | Chrome 159 |
| --- | ---: | ---: |
| Launch to local page layout, ms | 1320.35 (1258.3–1432.5) | 1282.80 (1125.1–1455.8) |
| Same-tab link to layout, ms | 14.30 (13.25–15.05) | 17.90 (16.70–19.95) |
| JavaScript integer loop, ms | 11.65 (10.3–12.0) | 11.15 (9.9–11.9) |
| DOM creation and layout, ms | 101.25 (96.9–108.6) | 102.75 (96.9–122.0) |
| Private memory, MiB | 210.70 (208.6–214.1) | 277.20 (269.5–282.3) |

[Windows samples and machine details](../bench/windows-0.10.0.json) · [Performance run](https://github.com/DontCallMeShurley/luma-browser/actions/runs/52660561056) · [Tested source](https://github.com/DontCallMeShurley/luma-browser/tree/0cf7b01cf16c05b8d7cc6f22147995f67ae818f4)

The GitHub-hosted Windows Server 2025 Datacenter VM used build 26100, an Intel Xeon Platinum 8573C, four logical processors and 16,379 MiB RAM. The runner reported installed WebView2 158.0.4370.61 and Chrome 159.0.8154.59. The previous 0.9.0 run used a different CPU. Compare browsers within each run.

The launch test alternated the order of hidden Luma and headless Chrome across 12 pairs after a warm-up pair. Both used fresh profiles and the same loopback page. Windows file caches remained warm between trials. Luma's launch harness supplies a synthetic startup URL and skips normal visit persistence. The table uses the common page signal. Waiting for Luma's toolbar as well took 1320.50 ms at the median.

After readiness, the page ran four million integer updates, created 1,500 two-column rows and forced five layouts. The runner verified the results and sampled process-tree private bytes after 500 ms. This single sample excludes shared memory and cannot establish peak usage.

### Link test for 0.10.0

The [navigation runner](../bench/navigation.py) starts a fresh process and profile for each browser. After one warm-up pair it alternates the launch order across six pairs. In each process a [loopback page](../bench/navigation.html) follows eight same-origin links in the same tab. The clock starts just before the script passes a timestamp through `window.name` and clicks a link. It stops after load, font readiness and a layout check on the next link. Each observation is the median of the eight correlated transitions in one process. The table gives the median and range of those six observations per browser.

The runner waits at least 220 ms between reports and the next click. Luma takes its normal visit path, including zoom and history updates. Before the next click the runner requires confirmation of the selected tab, address and history. These checks can finish outside the timed interval. Chrome has no equivalent toolbar check. The test excludes startup, settling, network latency to remote sites and visible presentation. No visit needed extra time beyond the settling period. All six measured Luma processes exited themselves. The runner stopped all six isolated Chrome processes after successful completion because they stayed open after the final page.

## Updating history in Luma

With 5,000 bookmarks and 400 history entries, an ordinary visit now sends history without resending bookmarks. The [offline test](../bench/history_delta.py) compared the [0.9.0 shell](https://github.com/DontCallMeShurley/luma-browser/tree/2d4dd23fd5bc0f919cbb4eccb7fb46000d48f7b2) with 0.10.0 in Playwright 1.58.0 on Ubuntu 24.04. Each batch contains 16 visits with the bookmark bar visible. The total size of the simulated messages fell from 8,410,246 to 474,134 bytes.

| Median per batch | Luma 0.9.0 | Luma 0.10.0 |
| --- | ---: | ---: |
| Chromium 145 | 43.9 ms | 9.3 ms |
| WebKit 26 | 70.5 ms | 27.0 ms |

The [six alternating pairs](../bench/history-updates-0.10.0.json) per engine follow a warm-up pair. Timings include JSON decoding, dispatch and forced layout. They exclude native serialization, transport, storage, network and paint. Both columns measure Luma code.

On the Windows runner a [Rust test](../src/profile.rs) compared preparing an unchanged bookmark backup using the same library size. The median fell from 7.137 ms to 0.861 ms. Both paths serialize the primary library and compare the backup with prior bytes. The new path reuses serialized fields after the history array. The test verifies that both backups restore the same data with empty history. The `backup` object in the Windows samples contains 20 alternating pairs after two warm-ups in nanoseconds. File I/O is excluded.

## Archive · Luma 0.9.0 and Chrome on Windows

Luma took 1% longer to reach local page layout and used 24% less private memory at the median. Luma reached page layout sooner in 6 of 12 pairs and used less private memory in 12 of 12. This is a synthetic page on a single virtual machine.

| Median (minimum–maximum) | Luma 0.9.0 | Chrome 159 |
| --- | ---: | ---: |
| Launch to local page layout, ms | 1465.15 (1343.5–1586.8) | 1446.05 (1078.4–1604.6) |
| JavaScript integer loop, ms | 8.30 (7.9–8.7) | 8.25 (7.8–10.7) |
| DOM creation and layout, ms | 71.90 (67.5–76.8) | 77.55 (70.2–84.7) |
| Private memory, MiB | 209.35 (205.7–212.6) | 274.90 (269.7–280.7) |

[Raw samples and machine details](../bench/windows-0.9.0.json) · [Performance run](https://github.com/DontCallMeShurley/luma-browser/actions/runs/52657881646) · [Tested source](https://github.com/DontCallMeShurley/luma-browser/tree/6f1230a64e81871fee60cda48cd7348c2d73bfcb)

Both programs ran on the same GitHub-hosted Microsoft Windows Server 2025 Datacenter VM (build 26100, AMD EPYC 9V45 96-Core Processor, 4 logical processors, 16379 MiB RAM). The test used WebView2 158.0.4370.61 and Chrome 159.0.8154.59. The runner discarded a warm-up pair, then alternated launch order across 12 pairs. Each launch used a fresh temporary profile. The runner did not clear Windows file caches.

Both programs loaded the same loopback page. The page signaled after load, font readiness and layout of visible text. Luma ran hidden and also reported its toolbar layout, reaching both signals at a median of 1465.25 ms. Headless Chrome has no comparable toolbar. The table uses the common page signal. No visible-window timing or live-site performance was measured.

After readiness, the page ran four million integer updates, created 1,500 two-column rows and forced five layouts. The runner verified the numeric and layout results, then sampled process-tree private bytes after 500 ms. This single sample excludes shared memory and says little about peak memory. Timing ranges overlap on some tasks.

## Opening a large bookmarks list

[GitHub Actions](https://github.com/DontCallMeShurley/luma-browser/actions/runs/52657881646) ran the [list benchmark](../bench/bookmark_list.py) on Ubuntu 24.04 with Playwright 1.58.0. It compared Luma [0.8.0](https://github.com/DontCallMeShurley/luma-browser/tree/1dc32f41f0f98e1dd78b5c912712e06d2ee9ec94) and the [0.9.0 candidate](https://github.com/DontCallMeShurley/luma-browser/tree/6f1230a64e81871fee60cda48cd7348c2d73bfcb) inside each of two offline engines. This tests Luma's interface code. Chrome's own bookmarks interface is outside the test.

| Engine | Bookmarks | Open, ms | Search, ms | Clear search, ms |
| --- | ---: | ---: | ---: | ---: |
| Chromium 145 | 2,000 | 122.85 → 9.90 | 17.40 → 10.25 | 121.05 → 6.75 |
| Chromium 145 | 5,000 | 340.20 → 10.50 | 34.60 → 14.80 | 290.95 → 6.75 |
| WebKit 26 | 2,000 | 235.00 → 27.00 | 31.00 → 15.00 | 182.50 → 11.00 |
| WebKit 26 | 5,000 | 748.50 → 29.00 | 72.00 → 19.00 | 564.00 → 11.00 |

Values are 0.8.0 → 0.9.0 medians from six alternating pairs after one warm-up pair. The runner times the synchronous operation through forced layout at 1280 × 900. It excludes painting, native host messages, profile loading and expanding the next batch.

The earlier list built all rows and looked up each entry's index again. The new list uses the original index, renders up to 80 matching rows and offers **Show more bookmarks**. The search spans the entire library. The fixture checks 81 distributed matches, expands the list and checks that its first and last entries are reachable.

[Raw samples and ranges](../bench/bookmark-list-0.9.0.json) · [Local instructions](../CONTRIBUTING.md#feature-comparison)

## Startup experiment

We tried navigating the selected restored tab while WebView2 was still loading the toolbar. In a [separate test](https://github.com/DontCallMeShurley/luma-browser/actions/runs/52657193018), the same executable ran with both schedules on one Windows Server 2025 runner. After warm-up the [runner](https://github.com/DontCallMeShurley/luma-browser/blob/adbe0d5a288d6d64103723255839e8e442a78ead/bench/compare.py) used every launch order twice. The comparison also included headless Chrome.

| Launch schedule | Median through page layout | Median through page and toolbar layout |
| --- | ---: | ---: |
| Wait for the toolbar | 1,275.05 ms | 1,275.25 ms |
| Start navigation early | 1,306.00 ms | 1,306.30 ms |

Early navigation reached both signals sooner in 5 of 12 rounds. The ranges overlapped. We kept the existing sequence and removed the experimental path from the release. [All 36 samples](../bench/restore-experiment-0.9.0.json) use `luma` for the experiment and `serial` for the control. Compare variants within this run. Different hosted runners can have different hardware.

## Archive · Luma 0.5.1 and Chrome on Windows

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
