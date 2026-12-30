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

| Windows Server 2025 | Luma 0.25.0 | Chrome 159 |
| --- | ---: | ---: |
| Private memory · 1 tab | 142.41 MiB | 218.26 MiB |
| Private memory · 8 tabs | 442.55 MiB | 530.00 MiB |
| Launch to local page layout | 1355.35 ms | 1287.55 ms |
| Relaunch to local page layout | 367.90 ms | 265.75 ms |
| Same-tab link to layout | 15.40 ms | 19.08 ms |
| Back / Forward to layout | 12.90 ms | 3.68 ms |
| JavaScript integer loop | 9.05 ms | 8.55 ms |
| DOM creation and layout | 93.40 ms | 92.75 ms |

After unloading 7 of 8 tabs, Luma’s private memory fell by **63.9%** (442.55 → 159.79 MiB).

Medians on one Windows VM with local pages, hidden Luma and headless Chrome. [Method and data](docs/benchmarks.md)

![Luma on Windows with a dark tab strip and search bar](Luma.png)
