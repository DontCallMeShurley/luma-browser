# Luma 0.33.0 benchmarks

[Run 52747034672](https://github.com/DontCallMeShurley/luma-browser/actions/runs/52747034672) · [Raw samples](../bench/windows-0.33.0.json) · [Previous report](https://github.com/DontCallMeShurley/luma-browser/blob/v0.32.0/docs/benchmarks.md)

[README results](../README.md#benchmarks) · [Reproduce on tag v0.33.0](../.github/workflows/performance.yml)

Hidden Luma (WebView2 158.0.4370.61) and headless Chrome 159.0.8154.59 ran on one Microsoft Windows Server 2025 Datacenter VM (AMD EPYC 7763 64-Core Processor, 4 logical processors, 16379 MiB). Local pages, disposable profiles, one warm-up pair, alternating order. Medians exclude visible paint.

## Address changes

The [offline test](../bench/address_updates.py) sends 12 new addresses to one active tab. Both variants use the same shell. Timings include JSON decoding, updates and layout. They exclude typing, native work, transport, paint and page loads. Medians of six alternating pairs after one warm-up.

| Simulated tabs | Chromium, ms | WebKit, ms | Message bytes |
| ---: | ---: | ---: | ---: |
| 8 | 3.50 → 3.55 | 8.00 → 8.00 | 14948 → 3944 |
| 64 | 4.40 → 3.70 | 9.00 → 8.00 | 106268 → 3980 |
| 1000 | 6.70 → 3.45 | 13.00 → 8.00 | 1666232 → 4016 |
| 5000 | 21.40 → 3.60 | 30.00 → 8.00 | 8482220 → 4052 |

Each column compares the full list → one updated tab.

## Checking the tab recovery list

The [Rust test](../src/session.rs) compares a full scan with stopping once 64 addresses and the active position are known. Medians of 20 alternating pairs of 1,000 checks after two warm-ups. No disk access or page loading.

| Eligible tabs | Active position | Full scan, ns/check | New, ns/check |
| ---: | --- | ---: | ---: |
| 8 | 8 | 101.3 | 100.4 |
| 64 | 64 | 682.7 | 661.4 |
| 96 | 96 | 699.5 | 705.1 |
| 1000 | 1 | 1002.5 | 661.6 |
| 5000 | 1 | 2240.4 | 673.8 |
| 5000 | 2500 | 2218.8 | 1415.4 |
| 5000 | 5000 | 2233.1 | 2219.8 |
| 5000 | Omitted | 2247.8 | 2221.2 |

## Luma vs Chrome

- [Memory and tabs](../bench/memory.py) · Six pairs of fresh profiles. One then eight local pages with 1,500 rows each. Private commit includes memory outside RAM. We sum private bytes across each process tree and take the median of samples at 0.5, 1 and 1.5 seconds. Luma used less in 6/6 eight-tab pairs.
- Opening seven more tabs runs from releasing the first page to layout on the eighth, including loopback delays. Luma reacts to page titles. Chrome opens scripted links with popup blocking off in the temporary profile.
- [Launch](../bench/compare.py) · Process start through page load, fonts and layout, with history writes off. Twelve fresh pairs include JavaScript and DOM tests. Six relaunch pairs reuse test profiles.
- [Links](../bench/navigation.py) · Median of eight local clicks through layout per launch. Luma finished first in 6/6 pairs.
- [Back / Forward](../bench/traversal.py) · Six pairs with four steps each way. Timing ends at layout after pageshow and fonts. Cache restores were 0/48 in Luma and 48/48 in Chrome.

## Previous Windows release

The [paired launch test](../bench/launch_pair.py) waits for the controls and page. The previous EXE and this build took 474.45 → 472.60 ms over twelve relaunch pairs and 505.15 → 501.15 ms with 5,000 bookmarks over six pairs. The [same-tab test](../bench/navigation_pair.py) took 16.02 → 15.43 ms per click over six pairs.
