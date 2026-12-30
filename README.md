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

| Windows Server 2025 | Luma 0.23.0 | Chrome 159 |
| --- | ---: | ---: |
| Private memory · 1 tab | 143.47 MiB | 217.01 MiB |
| Private memory · 8 tabs | 445.84 MiB | 525.90 MiB |
| Launch to local page layout | 1311.30 ms | 1224.25 ms |
| Relaunch to local page layout | 325.50 ms | 264.70 ms |
| Same-tab link to layout | 11.45 ms | 14.55 ms |
| Back / Forward to layout | 10.22 ms | 3.18 ms |
| JavaScript integer loop | 8.20 ms | 8.25 ms |
| DOM creation and layout | 76.80 ms | 80.90 ms |

After unloading 7 of 8 tabs, Luma’s private memory fell by **63.2%** (445.84 → 164.26 MiB).

Medians on one Windows VM with local pages, hidden Luma and headless Chrome. [Method and data](docs/benchmarks.md)

![Luma on Windows with a dark tab strip and search bar](Luma.png)
