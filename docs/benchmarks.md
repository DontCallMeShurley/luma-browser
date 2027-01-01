# Luma 0.38.0 benchmarks

[Raw samples](../bench/windows-0.38.0.json) · [Build 53081154386](https://github.com/DontCallMeShurley/luma-browser/actions/runs/53081154386) · [Previous report](https://github.com/DontCallMeShurley/luma-browser/blob/v0.37.0/docs/benchmarks.md)

## Windows 11 · Prepared tabs

In Settings, turn on **Keep a new tab ready** and **Keep a spare renderer (experimental)**, then restart Luma. Both are off by default. The blank view expires after 10 seconds. The extra process can stay in memory longer.

| Browser | Open seven more tabs | Private RAM, one tab | Private RAM, eight tabs |
| --- | ---: | ---: | ---: |
| Luma, defaults | 793.11 ms | 105.97 MiB | 346.99 MiB |
| Luma, both options on | 515.42 ms | 126.53 MiB | 367.23 MiB |
| Chrome | 522.96 ms | 162.03 MiB | 421.31 MiB |

With both options on, Luma opened the tabs faster than Chrome in 13 of 18 rounds and used less private RAM in all 18. The median gap was just 7.54 ms. Results can vary between runs.

We tested both Luma configurations with the same release EXE. Each of three blocks started with one warm-up per configuration, then covered all six orders with disposable profiles. We pooled all 18 measured runs per configuration. Medians exclude startup, preparation before the timer and paint. Tested on 12th Gen Intel(R) Core(TM) i5-12400F, WebView2 159.0.4402.78 and Chrome 159.0.8154.113. WebView2 may ignore the [experimental flag](https://learn.microsoft.com/en-us/microsoft-edge/webview2/concepts/webview-features-flags).

On Windows with Python and psutil, run the following command three times with different output filenames. See `prepared_windows11` in the raw samples.

```powershell
python -B bench/prepared_tabs.py --luma dist/Luma.exe --spare-renderer --output trial.json
```

## What the tests measure

- [Tabs](../bench/memory.py) use eight pages on one loopback site. Each builds and lays out 1,500 rows. The clock runs from releasing the first page to the eighth layout report. Luma reacts to page titles. Chrome follows scripted links with popup blocking off in its disposable profile.
- Private RAM sums the private working set of each process tree at 0.5, 1 and 1.5 seconds after verification. Each run uses the median of those readings. Seven pages must be hidden and the eighth visible. No tabs are unloaded before this measurement.
- The [default comparison](../.github/workflows/performance.yml) ran on Microsoft Windows Server 2025 Datacenter with 4 logical CPUs, WebView2 158.0.4370.61 and Chrome 159.0.8154.59. Both tests use hidden Luma and headless Chrome. The results describe this local workload.
- [Launch](../bench/compare.py) covers process start through fonts and layout over twelve fresh pairs and six relaunch pairs. [Links](../bench/navigation.py) measure eight clicks and [history](../bench/traversal.py) measures four steps each way over six pairs.
