# Luma 0.22.0 benchmarks

[Run 52701590703](https://github.com/DontCallMeShurley/luma-browser/actions/runs/52701590703) · [Raw samples](../bench/windows-0.22.0.json) · [Previous report](https://github.com/DontCallMeShurley/luma-browser/blob/v0.21.0/docs/benchmarks.md)

The [table](../README.md#benchmarks) compares hidden Luma (WebView2 158.0.4370.61) with headless Chrome 159.0.8154.59 on one Microsoft Windows Server 2025 Datacenter VM (INTEL(R) XEON(R) PLATINUM 8573C, 4 logical processors, 16379 MiB). Each test alternates browser order after one warm-up pair. The results cover local pages and exclude visible paint.

## Memory

The [memory test](../bench/memory.py) opens one page, then seven more on the same local site. Each tab retains 1,500 rows. The test verifies eight layouts, one visible tab and seven hidden tabs. Chrome follows new-tab links. Luma uses its tab commands. Both use fresh profiles.

Each value is the median of six runs. Each run sums private bytes across the process tree at 0.5, 1 and 1.5 seconds per stage and takes the median. Private bytes include committed memory that may be outside physical RAM. Luma used less with all eight tabs loaded in 6 of six pairs.

Luma then unloads seven pages through its tab menu. The drop from 464.54 to 165.00 MiB compares Luma’s own medians. Individual runs released 295.62–309.11 MiB. All tab IDs must survive and the first page must reload. Chrome keeps all eight pages loaded as an idle control (533.19 MiB).

## Timing

- [Launch](../bench/compare.py) covers process start through load, font readiness and layout. Twelve fresh pairs also run the JavaScript loop and DOM task. Six relaunch pairs reuse the disposable profiles from warm-up. Launch tests skip history writes.
- [Navigation](../bench/navigation.py) uses six pairs and the median of eight same-tab clicks through layout per run. Address and history checks can finish after layout.

Luma reached layout first in 5/12 launches, 0/6 relaunches and 6/6 navigation runs. Reproduce with the [Performance workflow](../.github/workflows/performance.yml) on tag `v0.22.0`.

## Back and Forward

The [test](../bench/traversal.py) opens five cacheable pages, then calls `history.back()` four times and `history.forward()` four times. Each interval includes a session storage handoff and ends at layout after `pageshow` and font readiness. It excludes button input, paint and settling. Each browser uses six fresh profiles after warm-up. The table compares medians of eight traversals per process.

| Browser | Back, ms | Forward, ms | Restores from memory |
| --- | ---: | ---: | ---: |
| Luma | 13.00 | 12.78 | 0/48 |
| Chrome | 3.85 | 3.73 | 48/48 |

## Windows relaunch vs Luma 0.21.0

The [paired test](../bench/launch_pair.py) runs the published 0.21.0 EXE and this candidate on the same Windows VM. Each uses a separate temporary profile. We discard one warm-up pair and alternate the order for 12 pairs. The [raw data](../bench/windows-0.22.0.json) includes both binary hashes, phase timestamps and every sample.

Full relaunch ends when the local page and browser controls have both reported layout. The interface interval starts when WebView2 navigates the controls and ends when the selected tab and address bar have layout. The intervals overlap. The Chrome table uses only the page endpoint for both browsers.

| Interval | 0.21.0 → 0.22.0 | Wins out of 12 |
| --- | ---: | ---: |
| Interface | 138.96 → 135.11 ms | 4 |
| Full relaunch | 432.40 → 435.55 ms | 3 |
| Local page | 400.90 → 408.20 ms | 4 |
| Interface to ready | 127.22 → 123.67 ms | 4 |
| Ready to layout | 10.83 → 11.75 ms | 4 |

## Last bookmark vs Luma 0.21.0

In a [folder with 5,000 links](../bench/folder_jump.py), 0.21.0 needs 62 clicks on **Show more** after opening the folder. One click on **Last page** now shows the final 40 links. Both timings start at the folder click. The second includes scrolling and focusing the last link. It measures two different paths to the same result.

The offline test runs six alternating pairs per engine on Linux after a warm-up. Scripted clicks force layout at each step. It excludes paint, human delays and loading the destination.

| Folder | Chromium | WebKit |
| --- | ---: | ---: |
| First 80 links | 4.00 → 5.10 ms | 11.00 → 15.00 ms |
| Reach link 5,000 | 343.60 → 7.75 ms | 1971.50 → 19.00 ms |

## Same-tab navigation vs Luma 0.21.0

The [Windows comparison](../bench/navigation_pair.py) uses the same two builds as the relaunch test. Six alternating pairs follow a warm-up. Each fresh profile contributes the median of eight local navigations. The browser clock measures click to layout (14.10 → 14.25 ms).

A separate clock starts before releasing the preceding response. It includes loopback dispatch, layout reporting and confirmation that the shell and history updated. File checks request 1 ms waits. The median interval between the last negative check and the first successful check, bounded below by the layout report, was 25.79–27.79 ms in 0.21.0 and 24.30–26.96 ms in 0.22.0. These ranges cover polling uncertainty only.
