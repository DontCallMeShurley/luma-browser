# Luma 0.17.0 benchmarks

[Run 52688703945](https://github.com/DontCallMeShurley/luma-browser/actions/runs/52688703945) · [Raw samples](../bench/windows-0.17.0.json) · [Previous report](https://github.com/DontCallMeShurley/luma-browser/blob/v0.16.0/docs/benchmarks.md)

The [table](../README.md#benchmarks) compares hidden Luma (WebView2 158.0.4370.61) with headless Chrome 159.0.8154.59 on one Microsoft Windows Server 2025 Datacenter VM (INTEL(R) XEON(R) PLATINUM 8573C, 4 logical processors, 16379 MiB). Each test alternates browser order after one warm-up pair. The results cover local pages and exclude visible paint.

## Memory

The [memory test](../bench/memory.py) opens one page, then seven more on the same local site. Each tab retains 1,500 rows. The test verifies eight layouts, one visible tab and seven hidden tabs. Chrome follows new-tab links. Luma uses its tab commands. Both use fresh profiles.

Each value is the median of six runs. Each run sums private bytes across the process tree at 0.5, 1 and 1.5 seconds per stage and takes the median. Private bytes include committed memory that may be outside physical RAM. Luma used less with all eight tabs loaded in 6 of six pairs.

Luma then unloads seven pages through its tab menu. The drop from 481.83 to 177.27 MiB compares Luma’s own medians. Individual runs released 302.96–310.08 MiB. All tab IDs must survive and the first page must reload. Chrome keeps all eight pages loaded as an idle control (528.49 MiB).

## Timing

- [Launch](../bench/compare.py) covers process start through load, font readiness and layout. Twelve fresh pairs also run the JavaScript loop and DOM task. Six relaunch pairs reuse the disposable profiles from warm-up. Launch tests skip history writes.
- [Navigation](../bench/navigation.py) uses six pairs and the median of eight same-tab clicks through layout per run. Address and history checks can finish after layout.

Luma reached layout first in 2/12 launches, 0/6 relaunches and 6/6 navigation runs. Reproduce with the [Performance workflow](../.github/workflows/performance.yml) on tag `v0.17.0`.

## Address suggestions

The [offline test](../bench/omnibox.py) compares Luma 0.16.0 with 0.17.0 on the same Ubuntu runner. It types `Reading 1`, `Visit 399` and `NoMatch42` in separate sessions with 5,000 bookmarks and 400 visits. Each run sums 27 input events through synchronous layout. It excludes typing pauses, paint and native startup. [Keystroke data](../bench/omnibox-0.17.0.json) covers one warm-up and six alternating pairs.

| Engine | 0.16.0 median (range), ms | 0.17.0 median (range), ms | Faster runs for 0.17.0 |
| --- | ---: | ---: | ---: |
| Chromium | 28.70 (26.20–32.90) | 15.00 (14.30–19.30) | 6/6 |
| WebKit | 52.00 (48.00–58.00) | 33.50 (32.00–38.00) | 6/6 |
