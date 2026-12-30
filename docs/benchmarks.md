# Luma 0.15.0 benchmarks

[Run 52679063792](https://github.com/DontCallMeShurley/luma-browser/actions/runs/52679063792) · [Raw samples](../bench/windows-0.15.0.json) · [Previous report](https://github.com/DontCallMeShurley/luma-browser/blob/v0.14.0/docs/benchmarks.md)

## Luma and Chrome

The [table](../README.md#benchmarks) compares hidden Luma (WebView2 158.0.4370.61) with headless Chrome 159.0.8154.59 on one Microsoft Windows Server 2025 Datacenter VM (AMD EPYC 7763 64-Core Processor, 4 logical processors, 16379 MiB). Each test alternates browser order after one warm-up pair. The tests use local pages and exclude visible paint.

- [Launch](../bench/compare.py) measures process start through page load, font readiness and layout. Twelve pairs use fresh profiles. Normal history writes are skipped. These runs also time the integer loop and DOM task and sample private bytes across the process tree 500 ms later.
- **Relaunch** uses six pairs. Each browser exits and restarts with its own temporary profile from warm-up. No user data is imported. Luma records 11 internal timestamps from Rust entry. Page and toolbar work overlap. The page controller took another 342.10 ms after WebView2 was ready. On relaunch, the median time from process start to both page and toolbar layout was 561.85 ms.
- [Navigation](../bench/navigation.py) uses six pairs and the median of eight same-tab clicks per run. Luma checks the address and history before continuing. Those checks can finish after layout. The runner stopped each isolated Chrome process after the measurements.

Luma reached layout first in 3/12 fresh launches, 0/6 relaunches and 6/6 navigation runs.

## Profile decoding

The [Rust test](../src/profile.rs) runs the 0.14.0 and 0.15.0 readers on identical bytes. It includes validation, migration and dropping the result. It excludes file access and browser startup. Twenty alternating pairs follow two warm-ups. The default case averages 500 decodes per sample. The larger case uses one.

| Median per profile | 0.14.0 | 0.15.0 |
| --- | ---: | ---: |
| Default | 9.78 µs | 5.89 µs |
| 5,000 bookmarks and 400 visits | 5.92 ms | 1.87 ms |

Reproduce with the [Performance workflow](../.github/workflows/performance.yml) on tag `v0.15.0`.
