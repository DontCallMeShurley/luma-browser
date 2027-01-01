<p align="center"><img src="ui/marks/app.svg" width="68" alt=""></p>
<h1 align="center">Luma</h1>
<p align="center">I got sick of Chrome eating all my RAM, so I built my own browser in Rust.</p>
<p align="center">
  Regular releases · <strong><a href="https://github.com/DontCallMeShurley/luma-browser/releases/latest/download/Luma.exe">Windows x64 · EXE</a></strong> ·
  <strong><a href="https://github.com/DontCallMeShurley/luma-browser/releases/latest/download/Luma-macos-universal2.dmg">macOS Intel &amp; Apple Silicon · DMG</a></strong> ·
  <strong><a href="https://github.com/DontCallMeShurley/luma-browser/releases/latest/download/Luma-linux-x64.deb">Ubuntu 24.04 x64 · DEB</a></strong>
</p>
<p align="center">Experimental builds without a verified publisher signature. <a href="docs/guide.md">Setup</a> · <a href="https://github.com/DontCallMeShurley/luma-browser/releases/latest">What's new</a> · <a href="CONTRIBUTING.md">Build</a> · <a href="LICENSE">MIT</a></p>

## Servo preview

**Less RAM on one tab, slower on all three speed tests.** This branch runs Luma’s toolbar and pages in separate [Servo](https://github.com/servo/servo) views. The downloads above are regular releases.

| Windows 11 · 1 tab | Luma + Servo 0.9 | Luma 0.37.0 | Chrome 159 |
| --- | ---: | ---: | ---: |
| Private RAM | 113.27 MiB | 164.96 MiB | 220.19 MiB |
| Launch to local page layout | 557.85 ms | 453.70 ms | 546.15 ms |
| JavaScript integer loop | 20.50 ms | 9.65 ms | 9.15 ms |
| Create and lay out 1,500 rows | 142.70 ms | 103.65 ms | 114.30 ms |
| [Web features](bench/servo-compat.json) | 13/16 | 16/16 | 16/16 |

[Six runs per browser](bench/servo-compare.json) on one PC with fresh profiles, hidden Luma and headless Chrome. RAM covers the process tree. Servo runs in one process with fewer features. We excluded the eight-tab test because background pages reported themselves as visible.

All three passed [three offline HTML layout checks](bench/servo-pages.json). A separate Servo test opened the same IANA, Rust and W3C pages over HTTPS and verified visible headings and paragraphs. This build missed `:has()`, IndexedDB and WebGL 2. Sign-in remains untested.

**Test pages only.** The preview has no persistent profile. Build with `cargo run --release --locked --manifest-path servo/Cargo.toml`. Append `-- --self-test` for a windowless check.

![Luma running on Servo](servo/preview.png)

<details>
<summary>Regular release benchmarks on Windows Server 2025</summary>

| Windows Server 2025 | Luma 0.37.0 | Chrome 159 |
| --- | ---: | ---: |
| Private RAM · 1 tab | 97.58 MiB | 142.39 MiB |
| Private RAM · 8 tabs | 336.08 MiB | 390.94 MiB |
| Open 7 more tabs to layout | 1021.20 ms | 589.09 ms |
| Launch to local page layout | 2084.25 ms | 2112.80 ms |
| Relaunch to local page layout | 357.40 ms | 299.20 ms |
| Same-tab link to layout | 13.85 ms | 17.02 ms |
| Back / Forward to layout | 11.88 ms | 3.58 ms |
| JavaScript integer loop | 8.95 ms | 8.95 ms |
| DOM creation and layout | 93.40 ms | 91.85 ms |

After unloading 7 of 8 tabs, Luma’s private RAM fell by **66.6%** (336.08 → 112.26 MiB).

Medians on one Windows VM with local pages, hidden Luma and headless Chrome. [Method and data](docs/benchmarks.md)

</details>
