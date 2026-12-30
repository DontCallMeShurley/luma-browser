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

| Windows Server 2025 | Luma 0.19.0 | Chrome 159 |
| --- | ---: | ---: |
| Private memory · 1 tab | 149.75 MiB | 220.71 MiB |
| Private memory · 8 tabs | 456.47 MiB | 525.85 MiB |
| Launch to local page layout | 1454.30 ms | 1336.35 ms |
| Relaunch to local page layout | 480.65 ms | 381.20 ms |
| Same-tab link to layout | 16.10 ms | 21.07 ms |
| Back / Forward to layout | 14.65 ms | 4.28 ms |
| JavaScript integer loop | 12.00 ms | 12.45 ms |
| DOM creation and layout | 103.50 ms | 111.10 ms |

After unloading 7 of 8 tabs, Luma’s private memory fell by **62.8%** (456.47 → 169.88 MiB).

Medians on one Windows VM with local pages, hidden Luma and headless Chrome. [Method and data](docs/benchmarks.md)

![Luma on Windows with a dark tab strip and search bar](Luma.png)
