# Luma 0.31.0 benchmarks

[Run 52736842488](https://github.com/DontCallMeShurley/luma-browser/actions/runs/52736842488) · [Raw samples](../bench/windows-0.31.0.json) · [Previous report](https://github.com/DontCallMeShurley/luma-browser/blob/v0.30.0/docs/benchmarks.md)

[README results](../README.md#benchmarks) · [Reproduce on tag v0.31.0](../.github/workflows/performance.yml)

Hidden Luma (WebView2 158.0.4370.61) and headless Chrome 159.0.8154.59 ran on one Microsoft Windows Server 2025 Datacenter VM (AMD EPYC 9V45 96-Core Processor, 4 logical processors, 16379 MiB). Local pages, disposable profiles, one warm-up pair, alternating order. Medians exclude visible paint.

## Luma vs Chrome

- [Memory](../bench/memory.py) · Six pairs with one then eight same-site tabs of 1,500 rows each. We verify every layout and one visible tab. Each process tree contributes its median private bytes at 0.5, 1 and 1.5 seconds. This includes committed memory outside RAM. Luma used less in 6/6 eight-tab pairs.
- **Opening seven more tabs** · Time from releasing the first page after sampling to the final page’s layout report. Each page opens the next. The Luma test shell responds to title changes. Chrome follows scripted links in new tabs with popup blocking disabled in this isolated profile. Includes loopback communication and host work. Excludes visible paint and manual clicks. Across 42 Luma tabs, the median wait for a WebView2 controller was 17.66 ms. From navigation request to the completion callback took 38.46 ms. These native events differ from the page’s layout report.
- **Unloading** · Luma released 279.84–287.75 MiB per run by unloading seven tabs. We verified tab IDs and reloaded the first page. Chrome kept all tabs loaded as an idle control.
- [Launch](../bench/compare.py) · Process start through page load, fonts and layout. History writes off. Luma finished first in 1/12 fresh pairs and 0/6 relaunches with reused test profiles. Fresh pairs also run the JS and DOM tests.
- [Links](../bench/navigation.py) · Median of eight same-tab clicks through layout per process. Luma finished first in 6/6 pairs. Address and history can update later.
- [History](../bench/traversal.py) · Six pairs, five cacheable pages, four back and four forward steps per run. Each step starts with a session storage handoff and ends at layout after `pageshow` and fonts. No native button input.

| Browser | Back, ms | Forward, ms | Restores from memory |
| --- | ---: | ---: | ---: |
| Luma | 10.20 | 10.12 | 0/48 |
| Chrome | 3.23 | 3.18 | 48/48 |

## Windows relaunch vs Luma 0.30.0

The [paired test](../bench/launch_pair.py) compares the previous public EXE with this build on the same Windows VM. Twelve pairs reuse separate profiles. Full relaunch waits for both the local page and controls. The UI interval runs from markup submission to tab strip and address bar layout. Chrome comparisons stop at page layout for both browsers.

| Interval | 0.30.0 → 0.31.0 | Wins out of 12 |
| --- | ---: | ---: |
| Interface | 84.06 → 85.96 ms | 5 |
| Full relaunch | 310.15 → 310.75 ms | 4 |
| Local page | 292.25 → 296.80 ms | 6 |
| Interface to ready | 75.70 → 77.44 ms | 5 |
| Ready to layout | 8.56 → 8.41 ms | 6 |

## Browser controls

The first three rows compare 0.30.0 with 0.31.0. The last row compares expanded and collapsed groups in **0.31.0 only**. Six alternating pairs follow a warm-up. Offline tests cover events through layout, excluding delays between keys, native work, page loading and paint.

| Workload | Chromium | WebKit |
| --- | ---: | ---: |
| [Three nine-key searches](../bench/omnibox.py) · 5,000 bookmarks and 400 visits | 17.35 → 17.25 ms | 35.00 → 31.50 ms |
| [Filter 30 closed tabs](../bench/recent_filter.py) · 24 edits, ordinary URLs | 3.50 → 2.65 ms | 8.50 → 7.50 ms |
| [Filter 30 closed tabs](../bench/recent_filter.py) · 24 edits, long URLs | 6.45 → 4.65 ms | 16.00 → 12.50 ms |
| [Switch 24 times](../bench/group_switch.py) · 1,000 simulated tabs, 10 groups open → 9 collapsed | 26.85 → 8.40 ms | 51.50 → 19.00 ms |

## History cache experiment

A separate [Windows test](../bench/cache_trial.py) uses the same executable in six pairs. Standard settings took 9.10 ms (0/48 restores). The [development flag](https://learn.microsoft.com/en-us/microsoft-edge/webview2/concepts/webview-features-flags) for BackForwardCache gave 9.05 ms (0/48 restores). The download and Chrome comparison use standard settings.

In a separate Windows test with 5,000 bookmarks, 400 history entries and eight shortcuts, full relaunch took 334.80 → 332.55 ms across six pairs.

## Same-tab navigation vs Luma 0.30.0

The [Windows comparison](../bench/navigation_pair.py) uses the same two builds as the relaunch test. Six alternating pairs follow a warm-up. Each fresh profile contributes the median of eight local navigations. The browser clock measures click to layout (10.53 → 10.55 ms).

A separate clock starts before releasing the preceding response. It includes loopback dispatch, layout reporting and confirmation that the shell and history updated. File checks request 1 ms waits. The median interval between the last negative check and the first successful check, bounded below by the layout report, was 17.38–19.46 ms in 0.30.0 and 17.74–19.80 ms in 0.31.0. These ranges cover polling uncertainty only.
