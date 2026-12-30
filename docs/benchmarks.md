# Luma 0.12.0 benchmarks

[Run 52666518672](https://github.com/DontCallMeShurley/luma-browser/actions/runs/52666518672) · [Windows samples](../bench/windows-0.12.0.json) · [Folder samples](../bench/folder-list-0.12.0.json) · [Previous reports](https://github.com/DontCallMeShurley/luma-browser/blob/v0.11.0/docs/benchmarks.md)

## Luma and Chrome

The [comparison](../README.md#benchmarks) uses one Microsoft Windows Server 2025 Datacenter VM with four logical AMD EPYC 7763 processors and 16,379 MiB RAM. Chrome 159.0.8154.59 ran headless. Luma ran hidden with WebView2 158.0.4370.61 installed. Both used fresh profiles, local pages and alternating order after a warm-up pair.

- [Launch](../bench/compare.py) covers 12 pairs through load, font readiness and layout. The synthetic startup skips normal visit persistence. The page runs an integer loop and a DOM layout task. Private memory is one process-tree sample 500 ms later.
- [Navigation](../bench/navigation.py) uses six pairs. Each process follows eight links. We compare process medians for scripted clicks through layout. Luma checks its address and history before the next click. That check may finish outside the timer.

These tests exclude visible presentation and live websites. Luma reached layout first in 4 of 12 launch pairs and all six navigation pairs. The slowest launch took 4.61 s in Luma and 1.79 s in Chrome.

## Luma 0.11.0 vs 0.12.0

The [folder test](../bench/bookmark_folder.py) measures a click through initial layout for 5,000 links in six pairs per engine on Ubuntu 24.04. Luma now builds 80 rows at first. The test reaches all 5,000 links outside the timer. The [Rust test](../src/tab_state.rs) compares the previous JSON construction with direct serialization of the same tab data in 20 pairs on Windows. It excludes transport and rendering.

| Median | 0.11.0 | 0.12.0 |
| --- | ---: | ---: |
| Folder in Chromium | 156.95 ms | 5.25 ms |
| Folder in WebKit | 622.0 ms | 15.0 ms |
| Encode 1 tab | 3.69 µs | 0.60 µs |
| Encode 64 tabs | 180.16 µs | 14.40 µs |
| Encode 5,000 tabs | 19.57 ms | 2.00 ms |

Reproduce with the [Performance workflow](../.github/workflows/performance.yml) on tag `v0.12.0` or follow the [local instructions](../CONTRIBUTING.md).
