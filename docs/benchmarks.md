# Luma 0.25.0 benchmarks

[Run 52712266371](https://github.com/DontCallMeShurley/luma-browser/actions/runs/52712266371) · [Raw samples](../bench/windows-0.25.0.json) · [Previous report](https://github.com/DontCallMeShurley/luma-browser/blob/v0.24.0/docs/benchmarks.md)

The [table](../README.md#benchmarks) compares hidden Luma (WebView2 158.0.4370.61) with headless Chrome 159.0.8154.59 on one Microsoft Windows Server 2025 Datacenter VM (AMD EPYC 9V45 96-Core Processor, 4 logical processors, 16379 MiB). Each test alternates browser order after one warm-up pair. The results cover local pages and exclude visible paint.

## Memory

The [memory test](../bench/memory.py) opens one page, then seven more on the same local site. Each tab retains 1,500 rows. The test verifies eight layouts, one visible tab and seven hidden tabs. Chrome follows new-tab links. Luma uses its tab commands. Both use fresh profiles.

Each value is the median of six runs. Each run sums private bytes across the process tree at 0.5, 1 and 1.5 seconds per stage and takes the median. Private bytes include committed memory that may be outside physical RAM. Luma used less with all eight tabs loaded in 6 of six pairs.

Luma then unloads seven pages through its tab menu. The drop from 442.55 to 159.79 MiB compares Luma’s own medians. Individual runs released 277.70–292.52 MiB. All tab IDs must survive and the first page must reload. Chrome keeps all eight pages loaded as an idle control (531.25 MiB).

## Timing

- [Launch](../bench/compare.py) covers process start through load, font readiness and layout. Twelve fresh pairs also run the JavaScript loop and DOM task. Six relaunch pairs reuse the disposable profiles from warm-up. Launch tests skip history writes.
- [Navigation](../bench/navigation.py) uses six pairs and the median of eight same-tab clicks through layout per run. Address and history checks can finish after layout.

Luma reached layout first in 5/12 launches, 0/6 relaunches and 6/6 navigation runs. Reproduce with the [Performance workflow](../.github/workflows/performance.yml) on tag `v0.25.0`.

## Back and Forward

The [test](../bench/traversal.py) opens five cacheable pages, then calls `history.back()` four times and `history.forward()` four times. Each interval includes a session storage handoff and ends at layout after `pageshow` and font readiness. It excludes button input, paint and settling. Each browser uses six fresh profiles after warm-up. The table compares medians of eight traversals per process.

| Browser | Back, ms | Forward, ms | Restores from memory |
| --- | ---: | ---: | ---: |
| Luma | 12.88 | 13.35 | 0/48 |
| Chrome | 3.80 | 3.58 | 48/48 |

## Windows relaunch vs Luma 0.24.0

The [paired test](../bench/launch_pair.py) runs the published 0.24.0 EXE and this candidate on the same Windows VM. Each uses a separate temporary profile. We discard one warm-up pair and alternate the order for 12 pairs. The [raw data](../bench/windows-0.25.0.json) includes both binary hashes, phase timestamps and every sample.

Full relaunch ends when the local page and browser controls have both reported layout. The interface interval starts when WebView2 navigates the controls and ends when the selected tab and address bar have layout. The intervals overlap. The Chrome table uses only the page endpoint for both browsers.

| Interval | 0.24.0 → 0.25.0 | Wins out of 12 |
| --- | ---: | ---: |
| Interface | 147.18 → 142.98 ms | 3 |
| Full relaunch | 509.10 → 525.00 ms | 1 |
| Local page | 465.85 → 481.20 ms | 2 |
| Interface to ready | 135.53 → 129.66 ms | 2 |
| Ready to layout | 11.24 → 10.88 ms | 5 |

## Tab updates vs Luma 0.24.0

The [offline test](../bench/tab_updates.py) sends 18 changes to a loaded tab strip, six to the active tab and twelve to background tabs. It times JSON decoding, updating the interface and synchronous layout. These are simulated tabs. No websites are loaded. Native serialization, IPC and paint are outside the timer. Six alternating pairs follow one warm-up on Linux.

| Tab rows | Chromium | WebKit | JSON bytes per batch |
| --- | ---: | ---: | ---: |
| 64 | 6.15 → 4.55 ms | 12.50 → 10.00 ms | 167,077 → 5,824 |
| 5000 | 38.45 → 3.35 ms | 53.00 → 6.00 ms | 13,103,893 → 5,860 |

## Same-tab navigation vs Luma 0.24.0

The [Windows comparison](../bench/navigation_pair.py) uses the same two builds as the relaunch test. Six alternating pairs follow a warm-up. Each fresh profile contributes the median of eight local navigations. The browser clock measures click to layout (12.62 → 12.25 ms).

A separate clock starts before releasing the preceding response. It includes loopback dispatch, layout reporting and confirmation that the shell and history updated. File checks request 1 ms waits. The median interval between the last negative check and the first successful check, bounded below by the layout report, was 21.49–23.36 ms in 0.24.0 and 20.64–22.31 ms in 0.25.0. These ranges cover polling uncertainty only.
