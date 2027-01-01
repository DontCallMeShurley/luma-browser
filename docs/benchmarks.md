# Luma 0.39.0 benchmarks

[Raw samples](../bench/windows-0.39.0.json) · [Build 53140815920](https://github.com/DontCallMeShurley/luma-browser/actions/runs/53140815920) · [Previous report](https://github.com/DontCallMeShurley/luma-browser/blob/v0.38.0/docs/benchmarks.md)

## Windows 11 · Prepared tabs

Open **⋮ → Performance** to see sleeping tabs and free memory. On Windows, **Keep a new tab ready** holds one blank view for up to ten seconds. It is off by default. The spare renderer stayed off throughout these tests.

| Browser | Open seven more tabs | Private RAM, one tab | Private RAM, eight tabs |
| --- | ---: | ---: | ---: |
| Luma, defaults | 764.89 ms | 107.29 MiB | 348.43 MiB |
| Luma, 10-second preparation | 487.83 ms | 118.81 MiB | 361.54 MiB |
| Chrome | 494.75 ms | 162.81 MiB | 421.23 MiB |

With preparation on, Luma opened the tabs faster than Chrome in 12 of 18 rounds and used less private RAM with eight tabs in 18 of 18. Short timings can vary between runs.

The same release EXE ran both Luma configurations. We ran three blocks. Each started with one warm-up per configuration, then covered all six orders with disposable profiles. We pooled all 18 measured runs per configuration. Luma ran hidden and Chrome ran headless. Medians exclude startup, preparation before the timer and paint. Tested on 12th Gen Intel(R) Core(TM) i5-12400F, WebView2 159.0.4402.78 and Chrome 159.0.8154.113.

Two earlier attempts timed out after all eight page layouts, once during warm-up and once in round five. The runner saved only summary lines for those partial blocks. We include them in the raw file and exclude both blocks from the medians.

## Windows 11 · Relaunch

With the same setting, the median was **352.95 ms in Luma** and **328.40 ms in Chrome**. We fully exited the browsers between runs and reused only their separate temporary profiles. Each of the twelve alternating pairs includes a new process. The finish line is verified page layout, including toolbar readiness in Luma. These checks exclude paint.

To reproduce on Windows with Python and psutil, run the first command three times with different output filenames and the second once. See `prepared_windows11` in the raw samples.

```powershell
python -B bench/prepared_tabs.py --luma dist/Luma.exe --output trial.json
python -B bench/compare.py --luma dist/Luma.exe --reuse-profiles --prepared --pairs 12 --output relaunch.json
```

## What the tests measure

- [Tabs](../bench/memory.py) use eight pages on one loopback site. Each builds and lays out 1,500 rows. The clock runs from releasing the first page to the eighth layout report. Luma reacts to page titles. Chrome follows scripted links with popup blocking off in its disposable profile.
- Private RAM sums the private working set of each process tree at 0.5, 1 and 1.5 seconds after verification. Each run uses the median of those readings. Seven pages must be hidden and the eighth visible. No tabs are unloaded before this measurement.
- The [default comparison](../.github/workflows/performance.yml) ran on Microsoft Windows Server 2025 Datacenter with 4 logical CPUs, WebView2 158.0.4370.61 and Chrome 159.0.8154.59. Both tests use hidden Luma and headless Chrome. The results describe this local workload.
- [Launch](../bench/compare.py) covers process start through fonts and layout over twelve fresh pairs and six relaunch pairs. [Links](../bench/navigation.py) measure eight clicks and [history](../bench/traversal.py) measures four steps each way over six pairs.
