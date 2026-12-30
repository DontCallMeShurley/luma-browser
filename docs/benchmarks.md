# Luma 0.35.0 benchmarks

[Run 52760912509](https://github.com/DontCallMeShurley/luma-browser/actions/runs/52760912509) · [Raw samples](../bench/windows-0.35.0.json) · [Previous report](https://github.com/DontCallMeShurley/luma-browser/blob/v0.34.0/docs/benchmarks.md) · [Reproduce](../.github/workflows/performance.yml)

Hidden Luma (WebView2 158.0.4370.61) and headless Chrome 159.0.8154.59 on one Microsoft Windows Server 2025 Datacenter VM (AMD EPYC 9V45 96-Core Processor, 4 logical processors, 16379.0 MiB). Local pages, disposable profiles and alternating order after one warm-up pair. Medians exclude paint.

## Keep a new tab ready

The [paired Windows test](../bench/next_view.py) opens seven more tabs using the same EXE with preparation off → on. One blank view can be ready before timing begins. It fetches no site in advance.

| Median | Off → On |
| --- | ---: |
| Time per tab | 104.28 → 85.29 ms |
| Open seven more tabs | 733.64 → 592.37 ms |
| Private memory · 1 tab | 141.80 → 166.93 MiB |
| Private memory · 8 tabs | 438.26 → 474.55 MiB |

Time per tab is the median interval between consecutive page reports within a run, then the median of six runs. Preparation won all six pairs. All 42 requests found a blank view ready.

[Six sleeping tab selections](../bench/tab_wake.py) in the Chromium shell took 3.25 → 3.40 ms at 8 tabs and 22.95 → 11.25 ms at 5,000. Full list → one row, six pairs per size. Excludes page loads and native work.

## Luma vs Chrome

- [Memory and tabs](../bench/memory.py) · Six pairs. One then eight pages of 1,500 rows each. We sum private memory across each process tree and take the median at 0.5, 1 and 1.5 seconds. Luma used less in 6/6 eight-tab pairs. Private commit can include memory outside RAM.
- Seven more tabs run from releasing the first page to layout on the eighth, including loopback traffic. Luma reacts to page titles. Chrome follows scripted links with popup blocking off in its test profile.
- [Launch](../bench/compare.py) · Process start through load, fonts and layout. Twelve fresh pairs include JavaScript and DOM tests. Six relaunch pairs reuse test profiles.
- [Links](../bench/navigation.py) · Eight local clicks per launch over six pairs.
- [Back / Forward](../bench/traversal.py) · Four steps each way per launch over six pairs. Cache restores were 0/48 in Luma and 48/48 in Chrome.

## Windows 0.34.0 → 0.35.0

The [paired test](../bench/launch_pair.py) waits for the controls and page. Relaunch took 335.10 → 331.10 ms over twelve pairs and 359.75 → 353.60 ms with 5,000 bookmarks over six pairs. With those bookmarks, shell readiness to layout took 31.22 → 29.30 ms. [Same-tab links](../bench/navigation_pair.py) took 12.00 → 11.93 ms per click over six pairs.
