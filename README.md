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

| Windows Server 2025 | Luma 0.15.0 | Chrome 159 |
| --- | ---: | ---: |
| Private memory | 209.85 MiB | 275.00 MiB |
| Launch to local page layout | 1306.40 ms | 1198.60 ms |
| Relaunch to local page layout | 505.95 ms | 395.20 ms |
| Same-tab link to layout | 16.73 ms | 20.48 ms |
| JavaScript integer loop | 10.85 ms | 11.25 ms |
| DOM creation and layout | 106.50 ms | 127.25 ms |

Medians from 12 fresh launches, 6 relaunches and 6 navigation runs per browser on one Windows VM. Local pages, hidden Luma and headless Chrome. [Method and data](docs/benchmarks.md)

![Luma on Windows with a dark tab strip and search bar](Luma.png)
