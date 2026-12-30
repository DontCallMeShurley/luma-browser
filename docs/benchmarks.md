# Luma 0.19.0 benchmarks

[Run 52693713011](https://github.com/DontCallMeShurley/luma-browser/actions/runs/52693713011) · [Raw samples](../bench/windows-0.19.0.json) · [Previous report](https://github.com/DontCallMeShurley/luma-browser/blob/v0.18.0/docs/benchmarks.md)

The [table](../README.md#benchmarks) compares hidden Luma (WebView2 158.0.4370.61) with headless Chrome 159.0.8154.59 on one Microsoft Windows Server 2025 Datacenter VM (INTEL(R) XEON(R) PLATINUM 8573C, 4 logical processors, 16379 MiB). Each test alternates browser order after one warm-up pair. The results cover local pages and exclude visible paint.

## Memory

The [memory test](../bench/memory.py) opens one page, then seven more on the same local site. Each tab retains 1,500 rows. The test verifies eight layouts, one visible tab and seven hidden tabs. Chrome follows new-tab links. Luma uses its tab commands. Both use fresh profiles.

Each value is the median of six runs. Each run sums private bytes across the process tree at 0.5, 1 and 1.5 seconds per stage and takes the median. Private bytes include committed memory that may be outside physical RAM. Luma used less with all eight tabs loaded in 6 of six pairs.

Luma then unloads seven pages through its tab menu. The drop from 456.47 to 169.88 MiB compares Luma’s own medians. Individual runs released 283.75–294.25 MiB. All tab IDs must survive and the first page must reload. Chrome keeps all eight pages loaded as an idle control (527.07 MiB).

## Timing

- [Launch](../bench/compare.py) covers process start through load, font readiness and layout. Twelve fresh pairs also run the JavaScript loop and DOM task. Six relaunch pairs reuse the disposable profiles from warm-up. Launch tests skip history writes.
- [Navigation](../bench/navigation.py) uses six pairs and the median of eight same-tab clicks through layout per run. Address and history checks can finish after layout.

Luma reached layout first in 2/12 launches, 0/6 relaunches and 6/6 navigation runs. Reproduce with the [Performance workflow](../.github/workflows/performance.yml) on tag `v0.19.0`.

## Back and Forward

The [test](../bench/traversal.py) opens five cacheable pages, then calls `history.back()` four times and `history.forward()` four times. Each interval includes a session storage handoff and ends at layout after `pageshow` and font readiness. It excludes button input, paint and settling. Each browser uses six fresh profiles after warm-up. The table compares medians of eight traversals per process.

| Browser | Back, ms | Forward, ms | Restores from memory |
| --- | ---: | ---: | ---: |
| Luma | 15.00 | 14.55 | 0/48 |
| Chrome | 4.27 | 4.35 | 48/48 |

## Session restore

The [offline test](../bench/restore_layout.py) measures the interface through synchronous layout on a restored page, then measures the first new tab. Luma 0.19.0 delays seven images until that tab opens. The test excludes native startup, site loading and paint. [Raw samples](../bench/restore-layout-0.19.0.json) cover one warm-up and six alternating pairs.

| Engine | Restore, ms (0.18 → 0.19) | First new tab, ms (0.18 → 0.19) |
| --- | ---: | ---: |
| Chromium | 11.35 → 10.20 | 1.75 → 2.50 |
| WebKit | 42.00 → 42.00 | 4.00 → 8.00 |
