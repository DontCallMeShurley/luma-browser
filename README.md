<p align="center"><img src="ui/marks/app.svg" width="68" alt=""></p>
<h1 align="center">Luma</h1>
<p align="center">I got sick of Chrome eating all my RAM, so I built my own browser in Rust.</p>
<p align="center">
  <strong><a href="https://github.com/DontCallMeShurley/luma-browser/releases/latest/download/Luma.exe">Windows x64 · EXE</a></strong> ·
  <strong><a href="https://github.com/DontCallMeShurley/luma-browser/releases/latest/download/Luma-macos-universal2.dmg">macOS Intel &amp; Apple Silicon · DMG</a></strong> ·
  <strong><a href="https://github.com/DontCallMeShurley/luma-browser/releases/latest/download/Luma-linux-x64.deb">Ubuntu 24.04 x64 · DEB</a></strong>
</p>
<p align="center">Experimental builds without a verified publisher signature. <a href="docs/guide.md">Setup</a> · <a href="https://github.com/DontCallMeShurley/luma-browser/releases/latest">What's new</a> · <a href="CONTRIBUTING.md">Build</a> · <a href="LICENSE">MIT</a></p>

## Benchmarks

| Windows Server 2025 | Luma 0.37.0 | Chrome 159 |
| --- | ---: | ---: |
| Private RAM · 1 tab | 97.58 MiB | 142.39 MiB |
| Private RAM · 8 tabs | 336.08 MiB | 390.94 MiB |
| Open 7 more tabs to layout | 1021.20 ms | 589.09 ms |
| Launch to local page layout | 2084.25 ms | 2112.80 ms |
| Relaunch to local page layout | 357.40 ms | 299.20 ms |
| Same-tab link to layout | 13.85 ms | 17.02 ms |
| Back / Forward to layout | 11.88 ms | 3.58 ms |
| JavaScript integer loop | 8.95 ms | 8.95 ms |
| DOM creation and layout | 93.40 ms | 91.85 ms |

After unloading 7 of 8 tabs, Luma’s private RAM fell by **66.6%** (336.08 → 112.26 MiB).

Medians on one Windows VM with local pages, hidden Luma and headless Chrome. [Method and data](docs/benchmarks.md)

**Windows 11 preview** · In a [six-round local test](bench/prepared-tabs-windows.json), turning on *Keep a new tab ready* cut the time to open seven more pages from 953 to 696 ms. Chrome 159 took 638 ms. Eight tabs used 346 MiB with preparation off, 362 MiB with it on and 418 MiB in Chrome. [Run the test](bench/prepared_tabs.py)

![Luma on Windows with a dark tab strip and search bar](Luma.png)
