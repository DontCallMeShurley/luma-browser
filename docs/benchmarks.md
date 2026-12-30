# Luma 0.37.0 benchmarks

[Run 52774962106](https://github.com/DontCallMeShurley/luma-browser/actions/runs/52774962106) · [Raw samples](../bench/windows-0.37.0.json) · [Previous report](https://github.com/DontCallMeShurley/luma-browser/blob/v0.36.0/docs/benchmarks.md) · [Reproduce](../.github/workflows/performance.yml)

Hidden Luma (WebView2 158.0.4370.61) and headless Chrome 159.0.8154.59 on one Microsoft Windows Server 2025 Datacenter VM (AMD EPYC 9V74 80-Core Processor, 4 logical processors, 16379.0 MiB). Local pages, disposable profiles and alternating order after one warm-up pair. Medians exclude paint.

## Grouped history

[Add a visit](../bench/history_refresh.py) with 400 pages across 20 expanded sites. Six pairs per engine, including layout and checking the focused link. This measures the interface without the native host or page loads.

| Median | 0.36.0 → 0.37.0 |
| --- | ---: |
| Chromium | 24.20 → 4.10 ms |
| WebKit | 38.50 → 6.00 ms |

The RAM rows use the [private working set](https://learn.microsoft.com/en-us/windows/win32/api/psapi/ns-psapi-process_memory_counters_ex2), excluding shared pages. Through 0.35.0 we reported private commit, which can include memory outside RAM. Both counters are in the raw data.

## Inside each page

The browser reports intervals on its own clock. Medians cover seven new tabs per launch, then six launches. The final report to the local server is outside these intervals.

| Interval | Luma | Chrome |
| --- | ---: | ---: |
| Response end to load event | 39.65 ms | 10.40 ms |
| Load event to DOM work | 1.70 ms | 1.50 ms |
| Build and lay out 1,500 rows | 33.10 ms | 41.15 ms |

## Luma vs Chrome

- [Memory and tabs](../bench/memory.py) · Six pairs. One then eight pages of 1,500 rows each. We sum private RAM across each process tree and take the median at 0.5, 1 and 1.5 seconds. Luma used less in 6/6 eight-tab pairs.
- Seven more tabs run from releasing the first page to layout on the eighth, including loopback traffic. Luma reacts to page titles. Chrome follows scripted links with popup blocking off in its test profile.
- [Launch](../bench/compare.py) · Process start through load, fonts and layout. Twelve fresh pairs include JavaScript and DOM tests. Six relaunch pairs reuse test profiles.
- [Links](../bench/navigation.py) · Eight local clicks per launch over six pairs.
- [Back / Forward](../bench/traversal.py) · Four steps each way per launch over six pairs. Cache restores were 0/48 in Luma and 48/48 in Chrome.

## Windows 0.36.0 → 0.37.0

The [paired test](../bench/launch_pair.py) waits for the controls and page. Relaunch took 371.40 → 383.30 ms over twelve pairs and 419.40 → 443.10 ms with 5,000 bookmarks over six pairs. With those bookmarks, shell readiness to layout took 31.42 → 29.49 ms. [Same-tab links](../bench/navigation_pair.py) took 14.00 → 14.28 ms per click over six pairs.
