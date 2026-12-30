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

| Windows Server 2025 | Luma 0.34.0 | Chrome 159 |
| --- | ---: | ---: |
| Private memory · 1 tab | 139.01 MiB | 222.04 MiB |
| Private memory · 8 tabs | 441.09 MiB | 524.71 MiB |
| Open 7 more tabs to layout | 922.23 ms | 649.79 ms |
| Launch to local page layout | 1641.75 ms | 1413.60 ms |
| Relaunch to local page layout | 448.80 ms | 381.90 ms |
| Same-tab link to layout | 15.93 ms | 20.38 ms |
| Back / Forward to layout | 13.82 ms | 4.33 ms |
| JavaScript integer loop | 10.90 ms | 10.55 ms |
| DOM creation and layout | 118.40 ms | 116.40 ms |

After unloading 7 of 8 tabs, Luma’s private memory fell by **64.3%** (441.09 → 157.33 MiB).

Medians on one Windows VM with local pages, hidden Luma and headless Chrome. [Method and data](docs/benchmarks.md)

![Luma on Windows with a dark tab strip and search bar](Luma.png)
