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

| Windows Server 2025 | Luma 0.24.0 | Chrome 159 |
| --- | ---: | ---: |
| Private memory · 1 tab | 145.45 MiB | 218.56 MiB |
| Private memory · 8 tabs | 445.95 MiB | 525.39 MiB |
| Launch to local page layout | 1287.50 ms | 1237.00 ms |
| Relaunch to local page layout | 299.35 ms | 242.60 ms |
| Same-tab link to layout | 10.50 ms | 12.98 ms |
| Back / Forward to layout | 9.22 ms | 2.38 ms |
| JavaScript integer loop | 8.40 ms | 8.30 ms |
| DOM creation and layout | 77.20 ms | 79.75 ms |

After unloading 7 of 8 tabs, Luma’s private memory fell by **63.7%** (445.95 → 161.80 MiB).

Medians on one Windows VM with local pages, hidden Luma and headless Chrome. [Method and data](docs/benchmarks.md)

![Luma on Windows with a dark tab strip and search bar](Luma.png)
