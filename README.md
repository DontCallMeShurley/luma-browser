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

On a busy Windows 11 PC, seven more tabs took **950 ms in Luma** and **820 ms in Chrome**. Luma won 4 of 18 rounds. Turning on **Keep a new tab ready** cut the time from 1291 to 950 ms (1.36×). Eight tabs used **365 MiB** of private RAM in Luma and **416 MiB** in Chrome. Relaunch took 503 and 498 ms respectively. [18 rounds on local pages](docs/benchmarks.md)

**Default settings** · Hidden Luma and headless Chrome on one Windows VM.

| Windows Server 2025 | Luma 0.41.0 | Chrome 159 |
| --- | ---: | ---: |
| Private RAM · 1 tab | 92.80 MiB | 139.20 MiB |
| Private RAM · 8 tabs | 332.15 MiB | 393.10 MiB |
| Open 7 more tabs to layout | 976.49 ms | 642.80 ms |
| Launch to local page layout | 1571.50 ms | 1481.20 ms |
| Relaunch to local page layout | 444.55 ms | 374.40 ms |
| Same-tab link to layout | 16.00 ms | 20.98 ms |
| Back / Forward to layout | 14.50 ms | 4.35 ms |
| JavaScript integer loop | 11.80 ms | 11.55 ms |
| DOM creation and layout | 105.25 ms | 117.15 ms |

After unloading 7 of 8 tabs, Luma’s private RAM fell by **66.5%** (332.15 → 111.41 MiB).

![Luma on Windows with a dark tab strip and search bar](Luma.png)
