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

| Windows Server 2025 · 12 paired runs | Luma 0.9.0 | Chrome 159 |
| --- | ---: | ---: |
| Launch to local page layout | 1465.15 ms | 1446.05 ms |
| JavaScript integer loop | 8.30 ms | 8.25 ms |
| DOM creation and layout | 71.90 ms | 77.55 ms |
| Private memory | 209.35 MiB | 274.90 MiB |

Medians on one GitHub runner with fresh profiles, hidden Luma and headless Chrome. [Method and raw data](docs/benchmarks.md)

With 5,000 bookmarks, Luma’s list opened in 10.5 ms in Chromium, down from 340.2 ms in Luma 0.8.0. It now shows 80 results at a time. [List benchmark](docs/benchmarks.md#opening-a-large-bookmarks-list)
