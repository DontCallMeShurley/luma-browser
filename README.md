<p align="center"><img src="ui/marks/app.svg" width="68" alt=""></p>
<h1 align="center">Luma</h1>
<p align="center">A Rust browser for Windows, macOS and Linux. Restore your tabs and load them on demand.</p>
<p align="center">
  <strong><a href="https://github.com/DontCallMeShurley/luma-browser/releases/latest">Download Luma</a></strong> ·
  <a href="docs/guide.md">Guide</a> ·
  <a href="CONTRIBUTING.md">Build</a> ·
  <a href="LICENSE">MIT</a>
</p>

![Luma on Windows with a dark tab strip and search bar](Luma.png)

## Downloads

[Windows x64](https://github.com/DontCallMeShurley/luma-browser/releases/latest/download/Luma-windows-x64.zip) · [macOS Apple Silicon](https://github.com/DontCallMeShurley/luma-browser/releases/latest/download/Luma-macos-arm64.zip) · [macOS Intel](https://github.com/DontCallMeShurley/luma-browser/releases/latest/download/Luma-macos-x64.zip) · [Linux x64](https://github.com/DontCallMeShurley/luma-browser/releases/latest/download/Luma-linux-x64.tar.gz)

Experimental builds. Windows needs WebView2. Linux needs GTK 3 and WebKitGTK 4.1. Packages lack a verified publisher signature. [Setup and limitations](docs/guide.md)

## Benchmarks

| Windows 11 · median of six runs | Luma 0.5.1 | Chrome 159 |
| --- | ---: | ---: |
| Launch to local page load | 456.60 ms | 407.75 ms |
| JavaScript integer loop | 8.55 ms | 9.25 ms |
| DOM creation and layout | 102.10 ms | 106.10 ms |
| Private memory | 288.30 MiB | 373.10 MiB |

One PC, fresh profiles, hidden Luma and headless Chrome. [Method and raw data](docs/benchmarks.md)
