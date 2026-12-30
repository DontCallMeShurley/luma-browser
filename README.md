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

| Windows Server 2025 | Luma 0.32.0 | Chrome 159 |
| --- | ---: | ---: |
| Private memory · 1 tab | 141.54 MiB | 224.42 MiB |
| Private memory · 8 tabs | 443.45 MiB | 527.28 MiB |
| Open 7 more tabs to layout | 953.14 ms | 657.08 ms |
| Launch to local page layout | 1309.40 ms | 1227.45 ms |
| Relaunch to local page layout | 447.10 ms | 369.00 ms |
| Same-tab link to layout | 15.38 ms | 19.20 ms |
| Back / Forward to layout | 13.93 ms | 4.05 ms |
| JavaScript integer loop | 11.20 ms | 11.50 ms |
| DOM creation and layout | 105.70 ms | 122.15 ms |

After unloading 7 of 8 tabs, Luma’s private memory fell by **63.9%** (443.45 → 160.10 MiB).

Medians on one Windows VM with local pages, hidden Luma and headless Chrome. [Method and data](docs/benchmarks.md)

![Luma on Windows with a dark tab strip and search bar](Luma.png)
