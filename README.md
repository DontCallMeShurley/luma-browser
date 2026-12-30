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

| Windows Server 2025 | Luma 0.31.0 | Chrome 159 |
| --- | ---: | ---: |
| Private memory · 1 tab | 141.09 MiB | 220.26 MiB |
| Private memory · 8 tabs | 442.54 MiB | 528.52 MiB |
| Open 7 more tabs to layout | 626.65 ms | 408.82 ms |
| Launch to local page layout | 1333.50 ms | 1245.55 ms |
| Relaunch to local page layout | 298.45 ms | 238.50 ms |
| Same-tab link to layout | 10.97 ms | 14.30 ms |
| Back / Forward to layout | 10.15 ms | 3.20 ms |
| JavaScript integer loop | 8.00 ms | 7.85 ms |
| DOM creation and layout | 70.85 ms | 74.35 ms |

After unloading 7 of 8 tabs, Luma’s private memory fell by **64.1%** (442.54 → 158.84 MiB).

Medians on one Windows VM with local pages, hidden Luma and headless Chrome. [Method and data](docs/benchmarks.md)

![Luma on Windows with a dark tab strip and search bar](Luma.png)
