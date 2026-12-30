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

| Windows Server 2025 | Luma 0.30.0 | Chrome 159 |
| --- | ---: | ---: |
| Private memory · 1 tab | 137.67 MiB | 218.41 MiB |
| Private memory · 8 tabs | 443.74 MiB | 523.68 MiB |
| Open 7 more tabs to layout | 940.65 ms | 651.27 ms |
| Launch to local page layout | 1405.40 ms | 1271.65 ms |
| Relaunch to local page layout | 434.70 ms | 376.95 ms |
| Same-tab link to layout | 15.40 ms | 19.12 ms |
| Back / Forward to layout | 13.30 ms | 3.88 ms |
| JavaScript integer loop | 10.70 ms | 10.05 ms |
| DOM creation and layout | 100.70 ms | 117.85 ms |

After unloading 7 of 8 tabs, Luma’s private memory fell by **64.1%** (443.74 → 159.40 MiB).

Medians on one Windows VM with local pages, hidden Luma and headless Chrome. [Method and data](docs/benchmarks.md)

![Luma on Windows with a dark tab strip and search bar](Luma.png)
