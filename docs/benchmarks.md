# Luma 0.23.0 benchmarks

[Run 52704348339](https://github.com/DontCallMeShurley/luma-browser/actions/runs/52704348339) · [Raw samples](../bench/windows-0.23.0.json) · [Previous report](https://github.com/DontCallMeShurley/luma-browser/blob/v0.22.0/docs/benchmarks.md)

The [table](../README.md#benchmarks) compares hidden Luma (WebView2 158.0.4370.61) with headless Chrome 159.0.8154.59 on one Microsoft Windows Server 2025 Datacenter VM (AMD EPYC 9V45 96-Core Processor, 4 logical processors, 16379 MiB). Each test alternates browser order after one warm-up pair. The results cover local pages and exclude visible paint.

## Memory

The [memory test](../bench/memory.py) opens one page, then seven more on the same local site. Each tab retains 1,500 rows. The test verifies eight layouts, one visible tab and seven hidden tabs. Chrome follows new-tab links. Luma uses its tab commands. Both use fresh profiles.

Each value is the median of six runs. Each run sums private bytes across the process tree at 0.5, 1 and 1.5 seconds per stage and takes the median. Private bytes include committed memory that may be outside physical RAM. Luma used less with all eight tabs loaded in 6 of six pairs.

Luma then unloads seven pages through its tab menu. The drop from 445.84 to 164.26 MiB compares Luma’s own medians. Individual runs released 276.98–287.32 MiB. All tab IDs must survive and the first page must reload. Chrome keeps all eight pages loaded as an idle control (527.99 MiB).

## Timing

- [Launch](../bench/compare.py) covers process start through load, font readiness and layout. Twelve fresh pairs also run the JavaScript loop and DOM task. Six relaunch pairs reuse the disposable profiles from warm-up. Launch tests skip history writes.
- [Navigation](../bench/navigation.py) uses six pairs and the median of eight same-tab clicks through layout per run. Address and history checks can finish after layout.

Luma reached layout first in 3/12 launches, 0/6 relaunches and 6/6 navigation runs. Reproduce with the [Performance workflow](../.github/workflows/performance.yml) on tag `v0.23.0`.

## Back and Forward

The [test](../bench/traversal.py) opens five cacheable pages, then calls `history.back()` four times and `history.forward()` four times. Each interval includes a session storage handoff and ends at layout after `pageshow` and font readiness. It excludes button input, paint and settling. Each browser uses six fresh profiles after warm-up. The table compares medians of eight traversals per process.

| Browser | Back, ms | Forward, ms | Restores from memory |
| --- | ---: | ---: | ---: |
| Luma | 10.17 | 10.30 | 0/48 |
| Chrome | 3.15 | 3.18 | 48/48 |

## Windows relaunch vs Luma 0.22.0

The [paired test](../bench/launch_pair.py) runs the published 0.22.0 EXE and this candidate on the same Windows VM. Each uses a separate temporary profile. We discard one warm-up pair and alternate the order for 12 pairs. The [raw data](../bench/windows-0.23.0.json) includes both binary hashes, phase timestamps and every sample.

Full relaunch ends when the local page and browser controls have both reported layout. The interface interval starts when WebView2 navigates the controls and ends when the selected tab and address bar have layout. The intervals overlap. The Chrome table uses only the page endpoint for both browsers.

| Interval | 0.22.0 → 0.23.0 | Wins out of 12 |
| --- | ---: | ---: |
| Interface | 94.98 → 99.99 ms | 2 |
| Full relaunch | 326.40 → 328.45 ms | 5 |
| Local page | 308.55 → 308.60 ms | 7 |
| Interface to ready | 87.12 → 91.77 ms | 3 |
| Ready to layout | 8.35 → 8.56 ms | 7 |

## History updates vs Luma 0.22.0

The [offline test](../bench/history_push.py) starts with 400 visits and 5,000 bookmarks. Every fourth visit repeats a URL. The interface receives a single entry in place of a full history list. Both paths verify the same final suggestions and addresses.

The table shows medians of six alternating pairs after warm-up on Linux. Each batch decodes 160 JSON updates and forces layout after each visit. The second row includes tab and address bar updates. Timings exclude native serialization, message transport, disk writes, page loads and paint.

| Batch | Chromium | WebKit |
| --- | ---: | ---: |
| History only | 15.15 → 4.20 ms | 20.50 → 6.00 ms |
| History and tabs | 55.10 → 42.30 ms | 136.50 → 118.50 ms |

## Same-tab navigation vs Luma 0.22.0

The [Windows comparison](../bench/navigation_pair.py) uses the same two builds as the relaunch test. Six alternating pairs follow a warm-up. Each fresh profile contributes the median of eight local navigations. The browser clock measures click to layout (11.40 → 11.50 ms).

A separate clock starts before releasing the preceding response. It includes loopback dispatch, layout reporting and confirmation that the shell and history updated. File checks request 1 ms waits. The median interval between the last negative check and the first successful check, bounded below by the layout report, was 19.82–21.80 ms in 0.22.0 and 19.29–21.84 ms in 0.23.0. These ranges cover polling uncertainty only.
