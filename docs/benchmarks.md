# Luma 0.14.0 benchmarks

[Run 52675221537](https://github.com/DontCallMeShurley/luma-browser/actions/runs/52675221537) · [Windows samples](../bench/windows-0.14.0.json) · [Layout samples](../bench/first-layout-0.14.0.json) · [Previous reports](https://github.com/DontCallMeShurley/luma-browser/blob/v0.13.0/docs/benchmarks.md)

## Luma and Chrome

The [comparison](../README.md#benchmarks) uses a Microsoft Windows Server 2025 Datacenter VM with 4 logical processors (AMD EPYC 7763 64-Core Processor) and 16379 MiB RAM. Chrome 159.0.8154.59 ran headless. Luma ran hidden with WebView2 158.0.4370.61 installed. Both used fresh profiles and alternating order after a warm-up pair.

- [Launch](../bench/compare.py) covers 12 pairs through local page load, font readiness and layout. Startup skips normal visit persistence. The table uses page layout time. Luma also confirmed its tab and address layout by a median of 1333.50 ms after launch. The page runs an integer loop and a DOM layout task. Private memory is one process-tree sample 500 ms later.
- [Navigation](../bench/navigation.py) compares six pairs of runs. Each run takes the median of eight scripted clicks through layout. Luma checks its address and history before the next click. That check may finish outside the timer.

These tests exclude live websites and visible painting. Luma reached layout first in 4 of 12 launch pairs and 6 of six navigation pairs. The slowest launches took 1.49 s in Luma and 1.56 s in Chrome.

## First new tab layout

The [offline test](../bench/first_layout.py) times the interface script through layout on Ubuntu 24.04. It delivers four startup messages immediately. This excludes native startup, disk access, real message delivery and paint. Each profile ran six alternating pairs after one warm-up pair per engine.

The default profile uses English. The larger Spanish profile has a visible bookmarks bar, 5,000 bookmarks and 400 visits. Both dropped from four interface updates to one.

| Median | 0.13.0 | 0.14.0 |
| --- | ---: | ---: |
| Default in Chromium | 11.75 ms | 11.10 ms |
| 5,000 bookmarks in Chromium | 21.45 ms | 16.75 ms |
| Default in WebKit | 44.00 ms | 43.00 ms |
| 5,000 bookmarks in WebKit | 76.50 ms | 60.00 ms |

Reproduce with the [Performance workflow](../.github/workflows/performance.yml) on tag `v0.14.0` or use the [local instructions](../CONTRIBUTING.md).
