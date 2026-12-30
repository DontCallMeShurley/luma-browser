# Luma 0.27.0 benchmarks

[Run 52718651327](https://github.com/DontCallMeShurley/luma-browser/actions/runs/52718651327) · [Raw samples](../bench/windows-0.27.0.json) · [Previous report](https://github.com/DontCallMeShurley/luma-browser/blob/v0.26.0/docs/benchmarks.md)

[README results](../README.md#benchmarks) · [Reproduce on tag v0.27.0](../.github/workflows/performance.yml)

Hidden Luma (WebView2 158.0.4370.61) and headless Chrome 159.0.8154.59 ran on one Microsoft Windows Server 2025 Datacenter VM (AMD EPYC 9V45 96-Core Processor, 4 logical processors, 16379 MiB). Local pages, disposable profiles, one warm-up pair, alternating order. Medians exclude visible paint.

## Luma vs Chrome

- [Memory](../bench/memory.py) · Six pairs with one then eight same-site tabs of 1,500 rows each. We verify every layout and one visible tab. Each process tree contributes its median private bytes at 0.5, 1 and 1.5 seconds. This includes committed memory outside RAM. Luma used less in 6/6 eight-tab pairs.
- **Unloading** · Luma released 289.18–308.15 MiB per run by unloading seven tabs. We verified tab IDs and reloaded the first page. Chrome kept all tabs loaded as an idle control.
- [Launch](../bench/compare.py) · Process start through page load, fonts and layout. History writes off. Luma finished first in 0/12 fresh pairs and 0/6 relaunches with reused test profiles. Fresh pairs also run the JS and DOM tests.
- [Links](../bench/navigation.py) · Median of eight same-tab clicks through layout per process. Luma finished first in 6/6 pairs. Address and history can update later.
- [History](../bench/traversal.py) · Six pairs, five cacheable pages, four back and four forward steps per run. Each step starts with a session storage handoff and ends at layout after `pageshow` and fonts. No native button input.

| Browser | Back, ms | Forward, ms | Restores from memory |
| --- | ---: | ---: | ---: |
| Luma | 10.78 | 10.85 | 0/48 |
| Chrome | 3.32 | 3.30 | 48/48 |

## Windows relaunch vs Luma 0.26.0

The [paired test](../bench/launch_pair.py) compares the previous public EXE with this build on the same Windows VM. Twelve pairs reuse separate profiles. Full relaunch waits for both the local page and controls. The UI interval runs from markup submission to tab strip and address bar layout. Chrome comparisons stop at page layout for both browsers.

| Interval | 0.26.0 → 0.27.0 | Wins out of 12 |
| --- | ---: | ---: |
| Interface | 102.91 → 104.56 ms | 7 |
| Full relaunch | 336.70 → 342.70 ms | 2 |
| Local page | 319.15 → 320.05 ms | 4 |
| Interface to ready | 93.88 → 96.55 ms | 5 |
| Ready to layout | 8.72 → 9.07 ms | 9 |

## Windows background tabs

The [paired test](../bench/memory_pair.py) uses the same executable and eight live pages in both modes. The [WebView2 memory target](https://learn.microsoft.com/en-us/microsoft-edge/webview2/reference/win32/icorewebview2_19) is advisory. Lowering it leaves the page running. Summed process working sets can count shared memory more than once.

| Median of six pairs | Off → On |
| --- | ---: |
| Summed working sets | 1000.91 → 673.48 MiB |
| Private memory | 465.01 → 462.92 MiB |
| Switch back | 3.15 → 4.63 ms |

After sampling, Luma selects each of the seven background tabs in turn, switching back to the eighth each time. The shell records the round trip from sending the command to receiving the visible tab’s updated title after layout. The median of fourteen switches per run excludes paint. Only after that does the test request manual unloading.

## Same-tab navigation vs Luma 0.26.0

The [Windows comparison](../bench/navigation_pair.py) uses the same two builds as the relaunch test. Six alternating pairs follow a warm-up. Each fresh profile contributes the median of eight local navigations. The browser clock measures click to layout (12.00 → 12.35 ms).

A separate clock starts before releasing the preceding response. It includes loopback dispatch, layout reporting and confirmation that the shell and history updated. File checks request 1 ms waits. The median interval between the last negative check and the first successful check, bounded below by the layout report, was 20.12–22.30 ms in 0.26.0 and 20.15–22.41 ms in 0.27.0. These ranges cover polling uncertainty only.
