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

| Windows Server 2025 | Luma 0.35.0 | Chrome 159 |
| --- | ---: | ---: |
| Private memory · 1 tab | 140.22 MiB | 218.03 MiB |
| Private memory · 8 tabs | 439.90 MiB | 525.61 MiB |
| Open 7 more tabs to layout | 719.85 ms | 476.79 ms |
| Launch to local page layout | 1493.80 ms | 1417.65 ms |
| Relaunch to local page layout | 345.15 ms | 282.80 ms |
| Same-tab link to layout | 14.58 ms | 18.22 ms |
| Back / Forward to layout | 11.25 ms | 3.50 ms |
| JavaScript integer loop | 8.25 ms | 8.20 ms |
| DOM creation and layout | 79.65 ms | 80.00 ms |

After unloading 7 of 8 tabs, Luma’s private memory fell by **63.9%** (439.90 → 158.96 MiB).

Medians on one Windows VM with local pages, hidden Luma and headless Chrome. [Method and data](docs/benchmarks.md)

![Luma on Windows with a dark tab strip and search bar](Luma.png)
