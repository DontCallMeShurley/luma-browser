# Luma 0.42.0 benchmarks

[Raw samples](../bench/windows-0.42.0.json) · [Build 53168501801](https://github.com/DontCallMeShurley/luma-browser/actions/runs/53168501801) · [Previous report](https://github.com/DontCallMeShurley/luma-browser/blob/v0.41.0/docs/benchmarks.md)

## Windows 11 · Prepared tabs

On Windows, **⋮ → Performance → Keep a new tab ready** holds one blank view for up to ten seconds. It is off by default. The experimental spare renderer stayed off.

| Browser | Open seven more tabs | Private RAM, one tab | Private RAM, eight tabs |
| --- | ---: | ---: | ---: |
| Luma, defaults | 992.08 ms | 106.53 MiB | 348.01 MiB |
| Luma, 10-second preparation | 693.39 ms | 116.95 MiB | 363.40 MiB |
| Chrome | 655.35 ms | 164.38 MiB | 419.21 MiB |

With preparation on, Luma opened the tabs faster than Chrome in 4 of 18 rounds and used less private RAM with eight tabs in 18 of 18. Other apps were running. Compare browsers within this run, as the workload on the PC can vary between releases.

The same release EXE ran both Luma configurations. We ran three blocks. Each started with one warm-up per configuration, then covered all six orders with disposable profiles. We pooled all 18 measured runs per configuration. Medians exclude startup, preparation before the timer and paint. Tested on 12th Gen Intel(R) Core(TM) i5-12400F, WebView2 159.0.4402.78 and Chrome 159.0.8154.113.

## Windows 11 · Relaunch

With the same setting, the median was **441.35 ms in Luma** and **464.15 ms in Chrome**. We fully exited the browsers between runs and reused only their separate temporary profiles. Each of the twelve alternating pairs includes a new process. Luma won 7 of 12 pairs. The finish line is verified page layout, including toolbar readiness in Luma. These checks exclude paint, normal focus changes and saving the visit.

To reproduce on Windows with Python and psutil, run the first command three times with different output filenames and the second once. See `prepared_windows11` in the raw samples.

```powershell
python -B bench/prepared_tabs.py --luma dist/Luma.exe --output trial.json
python -B bench/compare.py --luma dist/Luma.exe --reuse-profiles --prepared --pairs 12 --output relaunch.json
```

## Luma 0.41.0 vs 0.42.0

With default settings on Windows Server, median relaunch time went from **471.70 to 465.15 ms**. Luma 0.42.0 beat 0.41.0 in 8 of 12 pairs.

With 5,000 synthetic bookmarks and 400 visits, toolbar layout took **153.98 → 158.62 ms** and the full relaunch took **486.35 → 483.30 ms**. These are medians for Luma 0.41.0 and 0.42.0 over six alternating pairs on Windows Server 2025 with default settings. We checked bookmark contents and order after every exit.


## What the tests measure

- [Tabs](../bench/memory.py) use eight pages on one loopback site. Each builds and lays out 1,500 rows. The clock runs from releasing the first page to the eighth layout report. Luma reacts to page titles. Chrome follows scripted links with popup blocking off in its disposable profile.
- Private RAM sums the private working set of each process tree at 0.5, 1 and 1.5 seconds after verification. Each run uses the median of those readings. Seven pages must be hidden and the eighth visible. No tabs are unloaded before this measurement.
- The [default comparison](../.github/workflows/performance.yml) ran on Microsoft Windows Server 2025 Datacenter with 4 logical CPUs, WebView2 158.0.4370.61 and Chrome 159.0.8154.59. Both tests use hidden Luma and headless Chrome. The results describe this local workload.
- [Launch](../bench/compare.py) covers process start through fonts and layout over twelve fresh pairs and six relaunch pairs. [Links](../bench/navigation.py) measure eight clicks and [history](../bench/traversal.py) measures four steps each way over six pairs.
