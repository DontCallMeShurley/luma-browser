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

On Windows 11, seven more tabs took **693 ms in Luma** and **655 ms in Chrome**. Luma won 4 of 18 rounds. Turning on **Keep a new tab ready** cut the time from 992 to 693 ms (1.43×). Eight tabs used **363 MiB** of private RAM in Luma and **419 MiB** in Chrome. Relaunch took 441 and 464 ms respectively. [18 rounds on local pages](docs/benchmarks.md)

**Default settings** · Hidden Luma and headless Chrome on one Windows VM.

| Windows Server 2025 | Luma 0.42.0 | Chrome 159 |
| --- | ---: | ---: |
| Private RAM · 1 tab | 94.30 MiB | 142.07 MiB |
| Private RAM · 8 tabs | 336.53 MiB | 393.60 MiB |
| Open 7 more tabs to layout | 967.93 ms | 671.52 ms |
| Launch to local page layout | 1513.55 ms | 1438.60 ms |
| Relaunch to local page layout | 451.75 ms | 386.85 ms |
| Same-tab link to layout | 16.07 ms | 21.07 ms |
| Back / Forward to layout | 14.18 ms | 4.08 ms |
| JavaScript integer loop | 10.35 ms | 10.55 ms |
| DOM creation and layout | 112.40 ms | 126.30 ms |

After unloading 7 of 8 tabs, Luma’s private RAM fell by **66.9%** (336.53 → 111.51 MiB).

![Luma on Windows with a dark tab strip and search bar](Luma.png)
