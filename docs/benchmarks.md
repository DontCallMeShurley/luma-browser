# Luma 0.13.0 benchmarks

[Run 52671286435](https://github.com/DontCallMeShurley/luma-browser/actions/runs/52671286435) · [Windows samples](../bench/windows-0.13.0.json) · [Tab samples](../bench/large-tabs-0.13.0.json) · [Previous reports](https://github.com/DontCallMeShurley/luma-browser/blob/v0.12.0/docs/benchmarks.md)

## Luma and Chrome

The [comparison](../README.md#benchmarks) uses a Microsoft Windows Server 2025 Datacenter VM with 4 logical processors (AMD EPYC 9V74 80-Core Processor) and 16379 MiB RAM. Chrome 159.0.8154.59 ran headless. Luma ran hidden with WebView2 158.0.4370.61 installed. Both used fresh profiles and alternating order after a warm-up pair.

- [Launch](../bench/compare.py) covers 12 pairs through local page load, font readiness and layout. Startup skips normal visit persistence. The page runs an integer loop and a DOM layout task. Private memory is one process-tree sample 500 ms later.
- [Navigation](../bench/navigation.py) compares six pairs of runs. Each run takes the median of eight scripted clicks through layout. Luma checks its address and history before the next click. That check may finish outside the timer.

These tests exclude live websites and visible painting. Luma reached layout first in 11 of 12 launch pairs and 6 of six navigation pairs. The slowest launches took 2.71 s in Luma and 5.91 s in Chrome.

## Luma with 1,000 tabs

The [offline test](../bench/large_tabs.py) measures the first layout and a batch of six updates to the active tab with 999 sleeping tabs. Each message includes all 1,000 tabs. Timings cover JSON parsing through forced layout, excluding native work, network, paint and scrolling. Each engine ran six alternating pairs on Ubuntu 24.04 after one warm-up pair.

| Median | 0.12.0 | 0.13.0 |
| --- | ---: | ---: |
| First layout in Chromium | 57.55 ms | 2.90 ms |
| Six updates in Chromium | 226.35 ms | 4.00 ms |
| First layout in WebKit | 100.50 ms | 5.50 ms |
| Six updates in WebKit | 376.00 ms | 7.00 ms |

Reproduce with the [Performance workflow](../.github/workflows/performance.yml) on tag `v0.13.0` or use the [local instructions](../CONTRIBUTING.md).
