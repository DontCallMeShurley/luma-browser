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

| Windows Server 2025 | Luma 0.17.0 | Chrome 159 |
| --- | ---: | ---: |
| Private memory · 1 tab | 153.57 MiB | 214.52 MiB |
| Private memory · 8 tabs | 481.83 MiB | 524.48 MiB |
| Launch to local page layout | 1417.05 ms | 1351.70 ms |
| Relaunch to local page layout | 469.70 ms | 360.85 ms |
| Same-tab link to layout | 15.85 ms | 20.50 ms |
| JavaScript integer loop | 11.90 ms | 11.40 ms |
| DOM creation and layout | 103.75 ms | 106.85 ms |

After unloading 7 of 8 tabs, Luma’s private memory fell by **63.2%** (481.83 → 177.27 MiB).

Medians on one Windows VM with local pages, hidden Luma and headless Chrome. [Method and data](docs/benchmarks.md)

![Luma on Windows with a dark tab strip and search bar](Luma.png)
