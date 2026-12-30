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

| Windows Server 2025 | Luma 0.36.0 | Chrome 159 |
| --- | ---: | ---: |
| Private RAM · 1 tab | 96.73 MiB | 141.02 MiB |
| Private RAM · 8 tabs | 335.29 MiB | 396.28 MiB |
| Open 7 more tabs to layout | 593.73 ms | 388.98 ms |
| Launch to local page layout | 1152.95 ms | 1142.85 ms |
| Relaunch to local page layout | 289.40 ms | 226.00 ms |
| Same-tab link to layout | 11.00 ms | 14.17 ms |
| Back / Forward to layout | 8.72 ms | 2.30 ms |
| JavaScript integer loop | 7.65 ms | 7.45 ms |
| DOM creation and layout | 65.85 ms | 67.05 ms |

After unloading 7 of 8 tabs, Luma’s private RAM fell by **66.6%** (335.29 → 111.99 MiB).

Medians on one Windows VM with local pages, hidden Luma and headless Chrome. [Method and data](docs/benchmarks.md)

![Luma on Windows with a dark tab strip and search bar](Luma.png)
