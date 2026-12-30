# Luma 0.32.0 benchmarks

[Run 52741404656](https://github.com/DontCallMeShurley/luma-browser/actions/runs/52741404656) · [Raw samples](../bench/windows-0.32.0.json) · [Previous report](https://github.com/DontCallMeShurley/luma-browser/blob/v0.31.0/docs/benchmarks.md)

[README results](../README.md#benchmarks) · [Reproduce on tag v0.32.0](../.github/workflows/performance.yml)

Hidden Luma (WebView2 158.0.4370.61) and headless Chrome 159.0.8154.59 ran on one Microsoft Windows Server 2025 Datacenter VM (AMD EPYC 9V74 80-Core Processor, 4 logical processors, 16379 MiB). Local pages, disposable profiles, one warm-up pair, alternating order. Medians exclude visible paint.

## Preparing a new tab while typing

The [Windows comparison](../bench/typed_tabs.py) uses the same executable with preparation off and on. Six alternating pairs follow one warm-up. Each launch types seven loopback addresses. Each time is the median from Enter until the expected page title arrives and loading ends, excluding typing and paint. The prepared view was ready for 42/42 submissions. All attempts count.

| Median | Off | On |
| --- | ---: | ---: |
| Typing pause | 304.75 ms | 304.55 ms |
| Enter to ready | 134.45 ms | 79.80 ms |
| Memory growth during typing | 6.46 MiB | 24.55 MiB |

Growth is process-tree private commit relative to the first loaded tab. The runner sampled about 140 ms after seeing the draft marker, before the server saw the next request. It includes the new tab and suggestions.

## Luma vs Chrome

- [Memory and tabs](../bench/memory.py) · Six pairs of fresh profiles. One then eight local pages with 1,500 rows each. Private commit includes memory outside RAM. We sum private bytes across each process tree and take the median of samples at 0.5, 1 and 1.5 seconds. Luma used less in 6/6 eight-tab pairs.
- Opening seven more tabs runs from releasing the first page to layout on the eighth, including loopback delays. Luma reacts to page titles. Chrome opens scripted links with popup blocking off in the temporary profile.
- [Launch](../bench/compare.py) · Process start through page load, fonts and layout, with history writes off. Twelve fresh pairs include JavaScript and DOM tests. Six relaunch pairs reuse test profiles.
- [Links](../bench/navigation.py) · Median of eight local clicks through layout per launch. Luma finished first in 6/6 pairs.
- [Back / Forward](../bench/traversal.py) · Six pairs with four steps each way. Timing ends at layout after pageshow and fonts. Cache restores were 0/48 in Luma and 48/48 in Chrome.

## Previous Windows release

The [paired launch test](../bench/launch_pair.py) waits for the controls and page. The previous EXE and this build took 450.10 → 446.20 ms over twelve relaunch pairs and 481.80 → 493.60 ms with 5,000 bookmarks over six pairs. The [same-tab test](../bench/navigation_pair.py) took 15.95 → 15.78 ms per click over six pairs.
