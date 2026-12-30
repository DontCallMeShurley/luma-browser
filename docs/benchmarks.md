# Luma 0.16.0 benchmarks

[Run 52685883663](https://github.com/DontCallMeShurley/luma-browser/actions/runs/52685883663) · [Raw samples](../bench/windows-0.16.0.json) · [Previous report](https://github.com/DontCallMeShurley/luma-browser/blob/v0.15.0/docs/benchmarks.md)

The [table](../README.md#benchmarks) compares hidden Luma (WebView2 158.0.4370.61) with headless Chrome 159.0.8154.59 on one Microsoft Windows Server 2025 Datacenter VM (AMD EPYC 9V74 80-Core Processor, 4 logical processors, 16379 MiB). Each test alternates browser order after one warm-up pair. The results cover local pages and exclude visible paint.

## Memory

The [memory test](../bench/memory.py) opens one page, then seven more on the same local site. Each tab retains 1,500 rows. The test verifies eight layouts and checks `document.visibilityState` for one visible and seven hidden tabs. Chrome opens scripted links with `--disable-popup-blocking` in its disposable profile. Luma uses its tab commands. Both start with fresh profiles.

Each value is the median of six runs. Each run sums private bytes across the process tree at 0.5, 1 and 1.5 seconds per stage and takes the median. Private bytes include committed memory that may be outside physical RAM. With eight tabs loaded, Luma used less private memory in 6/6 pairs.

Luma then unloads seven pages through its tab menu. The drop from 465.95 to 174.73 MiB compares Luma’s own medians. Individual runs released 285.96–294.45 MiB. Each run verified the tab order and reloaded the first page. Chrome keeps all eight pages loaded as an idle control (530.07 MiB). There is no separate idle Luma run or long-term measurement.

The [earlier Windows run](https://github.com/DontCallMeShurley/luma-browser/actions/runs/52683226702) used the same browser code. On that VM, Luma went from 466.28 to 174.12 MiB after unloading. Both runs are in the raw samples.

## Timing

- [Launch](../bench/compare.py) covers process start through load, font readiness and layout. Twelve fresh pairs also run the JavaScript loop and DOM task. Six relaunch pairs reuse the disposable profiles from warm-up. Launch tests skip history writes.
- [Navigation](../bench/navigation.py) uses six pairs and the median of eight same-tab clicks through layout per run. Address and history checks can finish after layout. One Luma run waited an extra 439 ms for the initial page before the first click.

Luma reached layout first in 8/12 launches, 0/6 relaunches and 6/6 navigation runs. The fresh-launch result changed direction on the earlier VM (1,335 ms for Luma and 1,277 ms for Chrome). Reproduce with the [Performance workflow](../.github/workflows/performance.yml) on tag `v0.16.0`.
