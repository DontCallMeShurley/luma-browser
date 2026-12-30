# Luma 0.26.0 benchmarks

[Run 52715163442](https://github.com/DontCallMeShurley/luma-browser/actions/runs/52715163442) · [Raw samples](../bench/windows-0.26.0.json) · [Previous report](https://github.com/DontCallMeShurley/luma-browser/blob/v0.25.0/docs/benchmarks.md)

[README results](../README.md#benchmarks) · [Reproduce on tag v0.26.0](../.github/workflows/performance.yml)

Hidden Luma (WebView2 158.0.4370.61) and headless Chrome 159.0.8154.59 ran on one Microsoft Windows Server 2025 Datacenter VM (INTEL(R) XEON(R) PLATINUM 8573C, 4 logical processors, 16379 MiB). Local pages, disposable profiles, one warm-up pair, alternating order. Medians exclude visible paint.

## Luma vs Chrome

- [Memory](../bench/memory.py) · Six pairs with one then eight same-site tabs of 1,500 rows each. We verify every layout and one visible tab. Each process tree contributes its median private bytes at 0.5, 1 and 1.5 seconds. This includes committed memory outside RAM. Luma used less in 6/6 eight-tab pairs.
- **Unloading** · Luma released 279.17–285.82 MiB per run by unloading seven tabs. We verified tab IDs and reloaded the first page. Chrome kept all tabs loaded as an idle control.
- [Launch](../bench/compare.py) · Process start through page load, fonts and layout. History writes off. Luma finished first in 1/12 fresh pairs and 0/6 relaunches with reused test profiles. Fresh pairs also run the JS and DOM tests.
- [Links](../bench/navigation.py) · Median of eight same-tab clicks through layout per process. Luma finished first in 6/6 pairs. Address and history can update later.
- [History](../bench/traversal.py) · Six pairs, five cacheable pages, four back and four forward steps per run. Each step starts with a session storage handoff and ends at layout after `pageshow` and fonts. No native button input.

| Browser | Back, ms | Forward, ms | Restores from memory |
| --- | ---: | ---: | ---: |
| Luma | 15.43 | 14.85 | 0/48 |
| Chrome | 4.72 | 4.83 | 48/48 |

## Windows relaunch vs Luma 0.25.0

The [paired test](../bench/launch_pair.py) compares the previous public EXE with this build on the same Windows VM. Twelve pairs reuse separate profiles. Full relaunch waits for both the local page and controls. The UI interval runs from markup submission to tab strip and address bar layout. Chrome comparisons stop at page layout for both browsers.

| Interval | 0.25.0 → 0.26.0 | Wins out of 12 |
| --- | ---: | ---: |
| Interface | 159.98 → 160.96 ms | 6 |
| Full relaunch | 500.20 → 499.05 ms | 6 |
| Local page | 467.30 → 468.25 ms | 6 |
| Interface to ready | 146.78 → 147.71 ms | 5 |
| Ready to layout | 12.76 → 12.81 ms | 7 |

## Address bar filtering vs Luma 0.25.0

The [offline test](../bench/bookmark_scope.py) loads 5,000 bookmarks, types `@bookmarks ` and times the next eight letters of `finances`. The last result is in a folder named Finances. Each interval covers a trusted input event through synchronous layout. Six alternating pairs follow a warm-up. Timings exclude pauses, the prefix, painting and navigation.

| Task | Chromium | WebKit |
| --- | ---: | ---: |
| Filter bookmarks | 27.40 → 13.15 ms | 68.00 → 31.00 ms |

## Same-tab navigation vs Luma 0.25.0

The [Windows comparison](../bench/navigation_pair.py) uses the same two builds as the relaunch test. Six alternating pairs follow a warm-up. Each fresh profile contributes the median of eight local navigations. The browser clock measures click to layout (16.77 → 16.85 ms).

A separate clock starts before releasing the preceding response. It includes loopback dispatch, layout reporting and confirmation that the shell and history updated. File checks request 1 ms waits. The median interval between the last negative check and the first successful check, bounded below by the layout report, was 28.09–30.30 ms in 0.25.0 and 27.75–30.08 ms in 0.26.0. These ranges cover polling uncertainty only.
