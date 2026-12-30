<p align="center"><img src="ui/marks/app.svg" width="68" alt=""></p>
<h1 align="center">Luma</h1>
<p align="center">A Rust browser for Windows, macOS and Linux. Restore your tabs and load them on demand.</p>
<p align="center">
  <strong><a href="https://github.com/DontCallMeShurley/luma-browser/releases/latest">Download Luma</a></strong> ·
  <a href="docs/guide.md">Guide</a> ·
  <a href="docs/feature-coverage.md">Feature coverage</a> ·
  <a href="CONTRIBUTING.md">Build</a> ·
  <a href="LICENSE">MIT</a>
</p>

![Luma on Windows with a dark tab strip and search bar](Luma.png)

## Downloads

[Windows x64 · EXE](https://github.com/DontCallMeShurley/luma-browser/releases/latest/download/Luma.exe) · [macOS Intel & Apple Silicon · DMG](https://github.com/DontCallMeShurley/luma-browser/releases/latest/download/Luma-macos-universal2.dmg) · [Ubuntu 24.04 x64 · DEB](https://github.com/DontCallMeShurley/luma-browser/releases/latest/download/Luma-linux-x64.deb)

Experimental builds. Windows needs WebView2. Linux needs GTK 3 and WebKitGTK 4.1. Packages lack a verified publisher signature. [Setup and limitations](docs/guide.md)

## Benchmarks

| Windows Server 2025 | Luma 0.11.0 | Chrome 159 |
| --- | ---: | ---: |
| Launch to local page layout | 1548.05 ms | 1432.00 ms |
| Same-tab link to layout | 12.18 ms | 15.38 ms |
| JavaScript integer loop | 9.00 ms | 8.60 ms |
| DOM creation and layout | 84.90 ms | 85.55 ms |
| Private memory | 208.30 MiB | 273.85 MiB |

Medians from 12 launch pairs and 6 navigation pairs on one Windows VM. Hidden Luma and headless Chrome used fresh profiles and local pages. [Method and raw data](docs/benchmarks.md)

With 64 simulated tabs, 24 switches in Luma’s interface fell from 58.9 to 8.2 ms in Chromium and from 89 to 18 ms in WebKit. [Compared with Luma 0.10.0](docs/benchmarks.md#switching-between-loaded-tabs)
