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

Seven more tabs on Windows 11 took **696 ms in Luma** and **695 ms in Chrome**. Luma won 9 of 18 rounds. Turning on **Keep a new tab ready** cut Luma’s time from 1019 ms to 696 ms (1.46×). Eight tabs used **362 MiB** of private RAM in Luma and **420 MiB** in Chrome. Both browsers relaunched in about 405 ms. [18 rounds on local pages](docs/benchmarks.md)

**Default settings** · Hidden Luma and headless Chrome on one Windows VM.

| Windows Server 2025 | Luma 0.40.0 | Chrome 159 |
| --- | ---: | ---: |
| Private RAM · 1 tab | 98.21 MiB | 140.75 MiB |
| Private RAM · 8 tabs | 354.32 MiB | 392.38 MiB |
| Open 7 more tabs to layout | 936.19 ms | 663.97 ms |
| Launch to local page layout | 1306.35 ms | 1200.05 ms |
| Relaunch to local page layout | 437.80 ms | 385.70 ms |
| Same-tab link to layout | 15.22 ms | 19.55 ms |
| Back / Forward to layout | 13.30 ms | 3.90 ms |
| JavaScript integer loop | 10.60 ms | 9.90 ms |
| DOM creation and layout | 98.95 ms | 107.40 ms |

After unloading 7 of 8 tabs, Luma’s private RAM fell by **67.4%** (354.32 → 115.59 MiB).

![Luma on Windows with a dark tab strip and search bar](Luma.png)
