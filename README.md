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

| Windows Server 2025 | Luma 0.28.0 | Chrome 159 |
| --- | ---: | ---: |
| Private memory · 1 tab | 140.03 MiB | 221.77 MiB |
| Private memory · 8 tabs | 441.10 MiB | 525.22 MiB |
| Launch to local page layout | 1303.55 ms | 1263.70 ms |
| Relaunch to local page layout | 316.85 ms | 260.10 ms |
| Same-tab link to layout | 12.47 ms | 16.48 ms |
| Back / Forward to layout | 12.20 ms | 3.65 ms |
| JavaScript integer loop | 8.45 ms | 8.35 ms |
| DOM creation and layout | 79.90 ms | 84.20 ms |

After unloading 7 of 8 tabs, Luma’s private memory fell by **64.5%** (441.10 → 156.51 MiB).

Medians on one Windows VM with local pages, hidden Luma and headless Chrome. [Method and data](docs/benchmarks.md)

![Luma on Windows with a dark tab strip and search bar](Luma.png)
