# Luma 0.21.0 benchmarks

[Run 52698893351](https://github.com/DontCallMeShurley/luma-browser/actions/runs/52698893351) · [Raw samples](../bench/windows-0.21.0.json) · [Previous report](https://github.com/DontCallMeShurley/luma-browser/blob/v0.20.0/docs/benchmarks.md)

The [table](../README.md#benchmarks) compares hidden Luma (WebView2 158.0.4370.61) with headless Chrome 159.0.8154.59 on one Microsoft Windows Server 2025 Datacenter VM (AMD EPYC 9V74 80-Core Processor, 4 logical processors, 16379 MiB). Each test alternates browser order after one warm-up pair. The results cover local pages and exclude visible paint.

## Memory

The [memory test](../bench/memory.py) opens one page, then seven more on the same local site. Each tab retains 1,500 rows. The test verifies eight layouts, one visible tab and seven hidden tabs. Chrome follows new-tab links. Luma uses its tab commands. Both use fresh profiles.

Each value is the median of six runs. Each run sums private bytes across the process tree at 0.5, 1 and 1.5 seconds per stage and takes the median. Private bytes include committed memory that may be outside physical RAM. Luma used less with all eight tabs loaded in 6 of six pairs.

Luma then unloads seven pages through its tab menu. The drop from 451.07 to 164.16 MiB compares Luma’s own medians. Individual runs released 283.52–293.51 MiB. All tab IDs must survive and the first page must reload. Chrome keeps all eight pages loaded as an idle control (524.46 MiB).

## Timing

- [Launch](../bench/compare.py) covers process start through load, font readiness and layout. Twelve fresh pairs also run the JavaScript loop and DOM task. Six relaunch pairs reuse the disposable profiles from warm-up. Launch tests skip history writes.
- [Navigation](../bench/navigation.py) uses six pairs and the median of eight same-tab clicks through layout per run. Address and history checks can finish after layout.

Luma reached layout first in 4/12 launches, 0/6 relaunches and 6/6 navigation runs. Reproduce with the [Performance workflow](../.github/workflows/performance.yml) on tag `v0.21.0`.

## Back and Forward

The [test](../bench/traversal.py) opens five cacheable pages, then calls `history.back()` four times and `history.forward()` four times. Each interval includes a session storage handoff and ends at layout after `pageshow` and font readiness. It excludes button input, paint and settling. Each browser uses six fresh profiles after warm-up. The table compares medians of eight traversals per process.

| Browser | Back, ms | Forward, ms | Restores from memory |
| --- | ---: | ---: | ---: |
| Luma | 11.20 | 10.93 | 0/48 |
| Chrome | 3.40 | 3.45 | 48/48 |

## Windows relaunch vs Luma 0.19.0

The [paired test](../bench/launch_pair.py) runs the published 0.19.0 EXE and this candidate on the same Windows VM. Each uses a separate temporary profile. We discard one warm-up pair and alternate the order for 12 pairs. The [raw data](../bench/windows-0.21.0.json) includes both binary hashes, phase timestamps and every sample.

Full relaunch ends when the local page and browser controls have both reported layout. The interface interval starts when WebView2 navigates the controls and ends when the selected tab and address bar have layout. The intervals overlap. The Chrome table uses only the page endpoint for both browsers.

| Interval | 0.19.0 → 0.21.0 | Wins out of 12 |
| --- | ---: | ---: |
| Interface | 163.13 → 124.68 ms | 10 |
| Full relaunch | 483.15 → 430.40 ms | 11 |
| Local page | 454.00 → 412.70 ms | 8 |
| Interface to ready | 138.22 → 113.71 ms | 10 |
| Ready to layout | 24.18 → 10.45 ms | 12 |

## History vs Luma 0.20.0

The [offline test](../bench/history_list.py) runs both versions on Linux in Playwright. It measures the time from a command to layout, excluding native startup and paint. Search starts with all 400 rows displayed. Full times include the first layout and a simulated **Show all** click in 0.21.0. Earlier versions showed all rows at once. Six alternating pairs follow a warm-up pair per engine.

| History | Chromium | WebKit |
| --- | ---: | ---: |
| First results, 400 → 32 rows | 29.45 → 13.40 ms | 50.00 → 26.00 ms |
| All 400 visits | 29.45 → 30.10 ms | 50.00 → 52.50 ms |
| Search, 134 → 32 rows | 8.30 → 3.30 ms | 14.00 → 6.50 ms |
| All 134 matches | 8.30 → 7.80 ms | 14.00 → 14.00 ms |

## Recovery snapshot cost

The [Rust test](../src/session.rs) compares the previous and current code in one binary on the Windows VM. Medians cover 20 alternating pairs after two warm-ups. Each batch checks 1,000 snapshots in memory. This excludes disk writes and page loading.

| Snapshot | Previous | Current |
| --- | ---: | ---: |
| 8 tabs unchanged | 405.85 µs | 85.30 µs |
| 64 tabs unchanged | 3189.20 µs | 538.10 µs |
| Active tab past the limit | 3250.40 µs | 547.95 µs |
| Pending recovery | 2982.35 µs | 459.70 µs |
| Selection changed | 2800.45 µs | 2497.15 µs |
