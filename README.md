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

| Windows Server 2025 | Luma 0.29.0 | Chrome 159 |
| --- | ---: | ---: |
| Private memory · 1 tab | 138.73 MiB | 220.88 MiB |
| Private memory · 8 tabs | 443.43 MiB | 525.45 MiB |
| Launch to local page layout | 1251.50 ms | 1159.40 ms |
| Relaunch to local page layout | 346.80 ms | 282.85 ms |
| Same-tab link to layout | 14.25 ms | 18.62 ms |
| Back / Forward to layout | 12.47 ms | 4.00 ms |
| JavaScript integer loop | 9.35 ms | 9.95 ms |
| DOM creation and layout | 82.25 ms | 85.60 ms |

After unloading 7 of 8 tabs, Luma’s private memory fell by **64.3%** (443.43 → 158.29 MiB).

Medians on one Windows VM with local pages, hidden Luma and headless Chrome. [Method and data](docs/benchmarks.md)

![Luma on Windows with a dark tab strip and search bar](Luma.png)
