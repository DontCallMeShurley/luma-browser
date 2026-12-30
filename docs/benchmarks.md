# Luma 0.34.0 benchmarks

[Run 52755215362](https://github.com/DontCallMeShurley/luma-browser/actions/runs/52755215362) · [Raw samples](../bench/windows-0.34.0.json) · [Previous report](https://github.com/DontCallMeShurley/luma-browser/blob/v0.33.0/docs/benchmarks.md)

[README results](../README.md#benchmarks) · [Reproduce on tag v0.34.0](../.github/workflows/performance.yml)

Hidden Luma (WebView2 158.0.4370.61) and headless Chrome 159.0.8154.59 ran on one Microsoft Windows Server 2025 Datacenter VM (Intel(R) Xeon(R) Platinum 8370C CPU @ 2.80GHz, 4 logical processors, 16379 MiB). Local pages, disposable profiles, one warm-up pair, alternating order. Medians exclude visible paint.

## Where the wait happens

The same server clock measures time to the first request and from request to layout. Each cell is a separate median. New tabs use 42 steps per browser.

| Interval | Luma | Chrome |
| --- | ---: | ---: |
| Launch to GET | 1617.77 ms | 1389.11 ms |
| GET to layout · launch | 23.99 ms | 21.63 ms |
| Relaunch to GET | 420.86 ms | 353.93 ms |
| GET to layout · relaunch | 28.74 ms | 25.25 ms |
| Next tab to GET | 41.28 ms | 29.62 ms |
| GET to layout · next tab | 89.98 ms | 64.12 ms |

## What changed

- [Search](../bench/scope_edits.py) · Type `finishes` and erase it across 5,000 bookmarks. Time in the suggestion list through layout, 0.33.0 → 0.34.0. Chromium 22.65 → 10.60 ms, WebKit 48.50 → 20.00 ms. Six pairs.
- [Pause inactive tabs](../bench/memory_pair.py) · Pausing seven of eight pages changed private memory from 443.98 → 438.29 MiB and first switch time from 5.40 → 40.75 ms (off → on). Six pairs on Windows skip the five-minute wait and verify no reloads. The Chrome comparison uses defaults.
- The raw samples also include [window controls](../bench/window_mode.py) and [folder updates](../bench/folder_batch.py) using full and compact tab messages.

## Luma vs Chrome

- [Memory and tabs](../bench/memory.py) · Six pairs of fresh profiles. One then eight local pages with 1,500 rows each. Private commit includes memory outside RAM. We sum private bytes across each process tree and take the median of samples at 0.5, 1 and 1.5 seconds. Luma used less in 6/6 eight-tab pairs.
- Opening seven more tabs runs from releasing the first page to layout on the eighth, including loopback delays. Luma reacts to page titles. Chrome opens scripted links with popup blocking off in the temporary profile.
- [Launch](../bench/compare.py) · Process start through page load, fonts and layout, with history writes off. Twelve fresh pairs include JavaScript and DOM tests. Six relaunch pairs reuse test profiles.
- [Links](../bench/navigation.py) · Median of eight local clicks through layout per launch. Luma finished first in 6/6 pairs.
- [Back / Forward](../bench/traversal.py) · Six pairs with four steps each way. Timing ends at layout after pageshow and fonts. Cache restores were 0/48 in Luma and 48/48 in Chrome.

## Previous Windows release

The [paired launch test](../bench/launch_pair.py) waits for the controls and page. The previous EXE and this build took 471.30 → 470.05 ms over twelve relaunch pairs and 508.55 → 505.70 ms with 5,000 bookmarks over six pairs. The [same-tab test](../bench/navigation_pair.py) took 15.57 → 15.70 ms per click over six pairs.
