# Luma 0.18.0 benchmarks

[Run 52690527159](https://github.com/DontCallMeShurley/luma-browser/actions/runs/52690527159) · [Raw samples](../bench/windows-0.18.0.json) · [Previous report](https://github.com/DontCallMeShurley/luma-browser/blob/v0.17.0/docs/benchmarks.md)

The [table](../README.md#benchmarks) compares hidden Luma (WebView2 158.0.4370.61) with headless Chrome 159.0.8154.59 on one Microsoft Windows Server 2025 Datacenter VM (AMD EPYC 7763 64-Core Processor, 4 logical processors, 16379 MiB). Each test alternates browser order after one warm-up pair. The results cover local pages and exclude visible paint.

## Memory

The [memory test](../bench/memory.py) opens one page, then seven more on the same local site. Each tab retains 1,500 rows. The test verifies eight layouts, one visible tab and seven hidden tabs. Chrome follows new-tab links. Luma uses its tab commands. Both use fresh profiles.

Each value is the median of six runs. Each run sums private bytes across the process tree at 0.5, 1 and 1.5 seconds per stage and takes the median. Private bytes include committed memory that may be outside physical RAM. Luma used less with all eight tabs loaded in 6 of six pairs.

Luma then unloads seven pages through its tab menu. The drop from 461.68 to 172.85 MiB compares Luma’s own medians. Individual runs released 285.91–290.64 MiB. All tab IDs must survive and the first page must reload. Chrome keeps all eight pages loaded as an idle control (530.58 MiB).

## Timing

- [Launch](../bench/compare.py) covers process start through load, font readiness and layout. Twelve fresh pairs also run the JavaScript loop and DOM task. Six relaunch pairs reuse the disposable profiles from warm-up. Launch tests skip history writes.
- [Navigation](../bench/navigation.py) uses six pairs and the median of eight same-tab clicks through layout per run. Address and history checks can finish after layout.

Luma reached layout first in 1/12 launches, 0/6 relaunches and 6/6 navigation runs. Reproduce with the [Performance workflow](../.github/workflows/performance.yml) on tag `v0.18.0`.

The [first Windows run](https://github.com/DontCallMeShurley/luma-browser/actions/runs/52690173576) used an AMD EPYC 9V74. The Linux startup counter failed separately. Only that test changed before the rerun. On the first VM, eight tabs used 463.16 vs 525.99 MiB and relaunch took 383.10 vs 280.10 ms (Luma vs Chrome). One Chrome launch took 12.94 s. Two Luma history checks needed extra time after layout. All earlier samples are in `earlier_windows_run` and are excluded from the table.

## Loaded tab switches

The [offline test](../bench/selection.py) compares Luma 0.17.0 with 0.18.0 on one Ubuntu runner. Each batch makes 24 selections in a synthetic tab strip. It measures message decoding, toolbar and selection updates through synchronous layout. Native transport, the initial list, page activation and paint are excluded. [Raw samples](../bench/selection-0.18.0.json) include one warm-up and six alternating pairs.

| Engine and tabs | 0.17.0 median (range), ms | 0.18.0 median (range), ms | Faster runs for 0.18.0 |
| --- | ---: | ---: | ---: |
| Chromium · 64 | 8.10 (7.50–8.50) | 4.65 (4.30–8.80) | 5/6 |
| Chromium · 5,000 | 47.90 (45.10–49.50) | 17.60 (16.60–21.00) | 6/6 |
| WebKit · 64 | 19.50 (18.00–21.00) | 14.00 (12.00–15.00) | 6/6 |
| WebKit · 5,000 | 79.50 (77.00–126.00) | 33.00 (30.00–34.00) | 6/6 |
