# Luma 0.28.0 benchmarks

[Run 52721923090](https://github.com/DontCallMeShurley/luma-browser/actions/runs/52721923090) · [Raw samples](../bench/windows-0.28.0.json) · [Previous report](https://github.com/DontCallMeShurley/luma-browser/blob/v0.27.0/docs/benchmarks.md)

[README results](../README.md#benchmarks) · [Reproduce on tag v0.28.0](../.github/workflows/performance.yml)

Hidden Luma (WebView2 158.0.4370.61) and headless Chrome 159.0.8154.59 ran on one Microsoft Windows Server 2025 Datacenter VM (AMD EPYC 9V45 96-Core Processor, 4 logical processors, 16379 MiB). Local pages, disposable profiles, one warm-up pair, alternating order. Medians exclude visible paint.

## Luma vs Chrome

- [Memory](../bench/memory.py) · Six pairs with one then eight same-site tabs of 1,500 rows each. We verify every layout and one visible tab. Each process tree contributes its median private bytes at 0.5, 1 and 1.5 seconds. This includes committed memory outside RAM. Luma used less in 6/6 eight-tab pairs.
- **Unloading** · Luma released 282.83–288.76 MiB per run by unloading seven tabs. We verified tab IDs and reloaded the first page. Chrome kept all tabs loaded as an idle control.
- [Launch](../bench/compare.py) · Process start through page load, fonts and layout. History writes off. Luma finished first in 5/12 fresh pairs and 0/6 relaunches with reused test profiles. Fresh pairs also run the JS and DOM tests.
- [Links](../bench/navigation.py) · Median of eight same-tab clicks through layout per process. Luma finished first in 6/6 pairs. Address and history can update later.
- [History](../bench/traversal.py) · Six pairs, five cacheable pages, four back and four forward steps per run. Each step starts with a session storage handoff and ends at layout after `pageshow` and fonts. No native button input.

| Browser | Back, ms | Forward, ms | Restores from memory |
| --- | ---: | ---: | ---: |
| Luma | 12.02 | 12.43 | 0/48 |
| Chrome | 3.58 | 3.67 | 48/48 |

## Windows relaunch vs Luma 0.27.0

The [paired test](../bench/launch_pair.py) compares the previous public EXE with this build on the same Windows VM. Twelve pairs reuse separate profiles. Full relaunch waits for both the local page and controls. The UI interval runs from markup submission to tab strip and address bar layout. Chrome comparisons stop at page layout for both browsers.

| Interval | 0.27.0 → 0.28.0 | Wins out of 12 |
| --- | ---: | ---: |
| Interface | 109.32 → 90.34 ms | 11 |
| Full relaunch | 360.85 → 340.95 ms | 10 |
| Local page | 337.40 → 324.85 ms | 9 |
| Interface to ready | 99.76 → 80.73 ms | 11 |
| Ready to layout | 9.41 → 9.41 ms | 5 |

## Everyday tasks vs Luma 0.27.0

The offline tests measure interface work through layout on Linux. No websites load. Each median covers six alternating pairs after a warm-up. Tab counts refer to simulated rows.

| Task | Chromium | WebKit |
| --- | ---: | ---: |
| [16 moves](../bench/tab_moves.py) · 64 tabs | 9.25 → 6.80 ms | 17.50 → 12.50 ms |
| [16 moves](../bench/tab_moves.py) · 5000 tabs | 37.70 → 7.35 ms | 55.00 → 16.00 ms |
| [8 opens and 8 closes](../bench/tab_cycles.py) · 64 tabs | 11.00 → 10.55 ms | 21.50 → 21.00 ms |
| [8 opens and 8 closes](../bench/tab_cycles.py) · 5000 tabs | 51.95 → 22.70 ms | 83.50 → 45.00 ms |
| [Type “rome trip”](../bench/tab_filter.py) · 5000 tabs | 35.35 → 16.15 ms | 75.50 → 30.50 ms |
| [8 folder picker reopens](../bench/folder_order.py) · 5000 bookmarks | 37.25 → 19.45 ms | 68.00 → 40.00 ms |

In a separate Windows test with 5,000 bookmarks, 400 history entries and eight shortcuts, full relaunch took 390.10 → 365.85 ms across six pairs. The test checks bookmarks and shortcut order after each launch, and verifies that the backup excludes history.

## Same-tab navigation vs Luma 0.27.0

The [Windows comparison](../bench/navigation_pair.py) uses the same two builds as the relaunch test. Six alternating pairs follow a warm-up. Each fresh profile contributes the median of eight local navigations. The browser clock measures click to layout (13.43 → 13.00 ms).

A separate clock starts before releasing the preceding response. It includes loopback dispatch, layout reporting and confirmation that the shell and history updated. File checks request 1 ms waits. The median interval between the last negative check and the first successful check, bounded below by the layout report, was 22.84–24.73 ms in 0.27.0 and 22.47–24.64 ms in 0.28.0. These ranges cover polling uncertainty only.
