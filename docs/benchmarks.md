# Luma 0.29.0 benchmarks

[Run 52725889719](https://github.com/DontCallMeShurley/luma-browser/actions/runs/52725889719) · [Raw samples](../bench/windows-0.29.0.json) · [Previous report](https://github.com/DontCallMeShurley/luma-browser/blob/v0.28.0/docs/benchmarks.md)

[README results](../README.md#benchmarks) · [Reproduce on tag v0.29.0](../.github/workflows/performance.yml)

Hidden Luma (WebView2 158.0.4370.61) and headless Chrome 159.0.8154.59 ran on one Microsoft Windows Server 2025 Datacenter VM (Intel(R) Xeon(R) 6973P-C, 4 logical processors, 16379 MiB). Local pages, disposable profiles, one warm-up pair, alternating order. Medians exclude visible paint.

## Luma vs Chrome

- [Memory](../bench/memory.py) · Six pairs with one then eight same-site tabs of 1,500 rows each. We verify every layout and one visible tab. Each process tree contributes its median private bytes at 0.5, 1 and 1.5 seconds. This includes committed memory outside RAM. Luma used less in 6/6 eight-tab pairs.
- **Unloading** · Luma released 280.11–286.28 MiB per run by unloading seven tabs. We verified tab IDs and reloaded the first page. Chrome kept all tabs loaded as an idle control.
- [Launch](../bench/compare.py) · Process start through page load, fonts and layout. History writes off. Luma finished first in 3/12 fresh pairs and 0/6 relaunches with reused test profiles. Fresh pairs also run the JS and DOM tests.
- [Links](../bench/navigation.py) · Median of eight same-tab clicks through layout per process. Luma finished first in 6/6 pairs. Address and history can update later.
- [History](../bench/traversal.py) · Six pairs, five cacheable pages, four back and four forward steps per run. Each step starts with a session storage handoff and ends at layout after `pageshow` and fonts. No native button input.

| Browser | Back, ms | Forward, ms | Restores from memory |
| --- | ---: | ---: | ---: |
| Luma | 12.48 | 12.38 | 0/48 |
| Chrome | 3.92 | 4.00 | 48/48 |

## Windows relaunch vs Luma 0.28.0

The [paired test](../bench/launch_pair.py) compares the previous public EXE with this build on the same Windows VM. Twelve pairs reuse separate profiles. Full relaunch waits for both the local page and controls. The UI interval runs from markup submission to tab strip and address bar layout. Chrome comparisons stop at page layout for both browsers.

| Interval | 0.28.0 → 0.29.0 | Wins out of 12 |
| --- | ---: | ---: |
| Interface | 93.63 → 92.86 ms | 6 |
| Full relaunch | 354.55 → 350.60 ms | 9 |
| Local page | 347.55 → 336.45 ms | 7 |
| Interface to ready | 84.19 → 84.55 ms | 6 |
| Ready to layout | 9.35 → 9.17 ms | 8 |

## Tab switching vs Luma 0.28.0

The [offline test](../bench/star_lookup.py) loads eight tab records and times 24 switches through synchronous layout, including the first index build. Six alternating pairs follow a warm-up on Linux. The old version updated a blank bookmark button. This build also draws the missing star. The test excludes websites, native input, IPC and paint.

| Bookmarks | Chromium, 24 switches | WebKit, 24 switches | Chromium, first layout + switches | WebKit, first layout + switches |
| --- | ---: | ---: | ---: | ---: |
| 20 | 2.95 → 3.00 ms | 10.00 → 8.50 ms | 6.05 → 6.25 ms | 19.00 → 17.50 ms |
| 5000 | 4.10 → 4.15 ms | 9.50 → 9.00 ms | 8.30 → 8.15 ms | 20.00 → 20.00 ms |

## Saving history on Windows

The [disk test](../src/visit_bench.rs) times nine saves with 400 history entries, including the first cache fill. Full serialization and the new code run in the same build. Six alternating pairs follow a warm-up. Both profile files must match after every save. The untimed checks can warm the filesystem cache. With 5,000 bookmarks, the median was 85.96 → 76.69 ms. With 20 bookmarks, the cache stays off (46.79 → 47.94 ms).

In a separate Windows test with 5,000 bookmarks, 400 history entries and eight shortcuts, full relaunch took 384.55 → 384.45 ms across six pairs.

## Same-tab navigation vs Luma 0.28.0

The [Windows comparison](../bench/navigation_pair.py) uses the same two builds as the relaunch test. Six alternating pairs follow a warm-up. Each fresh profile contributes the median of eight local navigations. The browser clock measures click to layout (14.10 → 13.82 ms).

A separate clock starts before releasing the preceding response. It includes loopback dispatch, layout reporting and confirmation that the shell and history updated. File checks request 1 ms waits. The median interval between the last negative check and the first successful check, bounded below by the layout report, was 22.16–24.60 ms in 0.28.0 and 22.00–24.21 ms in 0.29.0. These ranges cover polling uncertainty only.
