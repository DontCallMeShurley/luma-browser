# Luma 0.30.0 benchmarks

[Run 52731689237](https://github.com/DontCallMeShurley/luma-browser/actions/runs/52731689237) · [Raw samples](../bench/windows-0.30.0.json) · [Previous report](https://github.com/DontCallMeShurley/luma-browser/blob/v0.29.0/docs/benchmarks.md)

[README results](../README.md#benchmarks) · [Reproduce on tag v0.30.0](../.github/workflows/performance.yml)

Hidden Luma (WebView2 158.0.4370.61) and headless Chrome 159.0.8154.59 ran on one Microsoft Windows Server 2025 Datacenter VM (AMD EPYC 7763 64-Core Processor, 4 logical processors, 16379 MiB). Local pages, disposable profiles, one warm-up pair, alternating order. Medians exclude visible paint.

## Luma vs Chrome

- [Memory](../bench/memory.py) · Six pairs with one then eight same-site tabs of 1,500 rows each. We verify every layout and one visible tab. Each process tree contributes its median private bytes at 0.5, 1 and 1.5 seconds. This includes committed memory outside RAM. Luma used less in 6/6 eight-tab pairs.
- **Opening seven more tabs** · Time from releasing the first page after sampling to the final page’s layout report. Each page opens the next. The Luma test shell responds to title changes. Chrome follows scripted links in new tabs with popup blocking disabled in this isolated profile. Includes loopback communication and host work. Excludes visible paint and manual clicks. Across 42 Luma tabs, the median wait for a WebView2 controller was 25.84 ms. From navigation request to the completion callback took 56.88 ms. These native events differ from the page’s layout report.
- **Unloading** · Luma released 281.59–290.50 MiB per run by unloading seven tabs. We verified tab IDs and reloaded the first page. Chrome kept all tabs loaded as an idle control.
- [Launch](../bench/compare.py) · Process start through page load, fonts and layout. History writes off. Luma finished first in 1/12 fresh pairs and 0/6 relaunches with reused test profiles. Fresh pairs also run the JS and DOM tests.
- [Links](../bench/navigation.py) · Median of eight same-tab clicks through layout per process. Luma finished first in 6/6 pairs. Address and history can update later.
- [History](../bench/traversal.py) · Six pairs, five cacheable pages, four back and four forward steps per run. Each step starts with a session storage handoff and ends at layout after `pageshow` and fonts. No native button input.

| Browser | Back, ms | Forward, ms | Restores from memory |
| --- | ---: | ---: | ---: |
| Luma | 13.18 | 13.22 | 0/48 |
| Chrome | 3.90 | 3.95 | 48/48 |

## Windows relaunch vs Luma 0.29.0

The [paired test](../bench/launch_pair.py) compares the previous public EXE with this build on the same Windows VM. Twelve pairs reuse separate profiles. Full relaunch waits for both the local page and controls. The UI interval runs from markup submission to tab strip and address bar layout. Chrome comparisons stop at page layout for both browsers.

| Interval | 0.29.0 → 0.30.0 | Wins out of 12 |
| --- | ---: | ---: |
| Interface | 135.34 → 133.23 ms | 8 |
| Full relaunch | 463.85 → 458.45 ms | 6 |
| Local page | 440.65 → 436.10 ms | 6 |
| Interface to ready | 124.38 → 119.69 ms | 7 |
| Ready to layout | 13.21 → 13.37 ms | 5 |

## Searching tabs vs Luma 0.29.0

The [offline test](../bench/tab_scope.py) types “finances” after the @tabs prefix, deletes two letters and types “ial”. The timer sums the 13 input events through results layout, excluding keystroke gaps, paint, native input and page loading. Six pairs alternate after a warm-up on Linux.

| Simulated tabs | Chromium | WebKit |
| --- | ---: | ---: |
| 64 | 8.20 → 8.10 ms | 22.00 → 20.00 ms |
| 5000 | 21.60 → 10.70 ms | 42.00 → 21.50 ms |

In a separate Windows test with 5,000 bookmarks, 400 history entries and eight shortcuts, full relaunch took 493.65 → 486.15 ms across six pairs.

## Same-tab navigation vs Luma 0.29.0

The [Windows comparison](../bench/navigation_pair.py) uses the same two builds as the relaunch test. Six alternating pairs follow a warm-up. Each fresh profile contributes the median of eight local navigations. The browser clock measures click to layout (15.88 → 15.68 ms).

A separate clock starts before releasing the preceding response. It includes loopback dispatch, layout reporting and confirmation that the shell and history updated. File checks request 1 ms waits. The median interval between the last negative check and the first successful check, bounded below by the layout report, was 25.19–27.08 ms in 0.29.0 and 24.27–26.71 ms in 0.30.0. These ranges cover polling uncertainty only.
