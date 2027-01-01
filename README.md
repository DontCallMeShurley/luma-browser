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

I cut Luma’s time to open seven more tabs from 793 to **515 ms** on Windows 11. That’s a **1.54× speedup** with experimental tab preparation. Chrome took **523 ms**. With eight tabs open, Luma used **367 MiB** of private RAM and Chrome used **421 MiB**. [18 rounds on local pages](docs/benchmarks.md)

**Default settings** · Hidden Luma and headless Chrome on one Windows VM.

| Windows Server 2025 | Luma 0.38.0 | Chrome 159 |
| --- | ---: | ---: |
| Private RAM · 1 tab | 101.46 MiB | 141.56 MiB |
| Private RAM · 8 tabs | 354.89 MiB | 392.74 MiB |
| Open 7 more tabs to layout | 636.74 ms | 422.90 ms |
| Launch to local page layout | 1349.40 ms | 1293.90 ms |
| Relaunch to local page layout | 300.35 ms | 245.95 ms |
| Same-tab link to layout | 11.40 ms | 14.65 ms |
| Back / Forward to layout | 9.60 ms | 2.40 ms |
| JavaScript integer loop | 8.15 ms | 7.95 ms |
| DOM creation and layout | 74.80 ms | 72.40 ms |

After unloading 7 of 8 tabs, Luma’s private RAM fell by **67.4%** (354.89 → 115.86 MiB).

![Luma on Windows with a dark tab strip and search bar](Luma.png)
