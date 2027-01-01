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

Luma opened seven more tabs in **488 ms** on Windows 11. Chrome took **495 ms**. Luma won 12 of 18 rounds with **Keep a new tab ready** on (765 ms with it off, a 1.57× speedup). Eight tabs used **362 MiB** of private RAM in Luma and **421 MiB** in Chrome. Relaunch took 353 and 328 ms respectively. [18 rounds on local pages](docs/benchmarks.md)

**Default settings** · Hidden Luma and headless Chrome on one Windows VM.

| Windows Server 2025 | Luma 0.39.0 | Chrome 159 |
| --- | ---: | ---: |
| Private RAM · 1 tab | 95.56 MiB | 138.66 MiB |
| Private RAM · 8 tabs | 334.80 MiB | 390.94 MiB |
| Open 7 more tabs to layout | 624.01 ms | 422.62 ms |
| Launch to local page layout | 1195.10 ms | 1129.20 ms |
| Relaunch to local page layout | 336.45 ms | 273.20 ms |
| Same-tab link to layout | 11.80 ms | 15.05 ms |
| Back / Forward to layout | 9.68 ms | 2.65 ms |
| JavaScript integer loop | 8.05 ms | 7.85 ms |
| DOM creation and layout | 69.25 ms | 68.30 ms |

After unloading 7 of 8 tabs, Luma’s private RAM fell by **66.6%** (334.80 → 111.79 MiB).

![Luma on Windows with a dark tab strip and search bar](Luma.png)
