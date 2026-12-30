# Luma roadmap

## Available in 0.5.2

- English by default, with optional Spanish and Russian translations.
- A shared shell, bookmark folders, browsing history, search, shortcuts and themes.
- Windows with WebView2, macOS with WKWebView and Linux with WebKitGTK.
- Single-writer profiles, atomic library updates and automatic bookmark recovery.
- Optional recovery of up to 64 eligible HTTPS tabs. Background pages load on selection.
- A bookmark bar that lays out only a window-sized set of links and groups folders in one pass.
- Direct downloads for Windows (EXE), macOS (Universal 2 DMG) and Ubuntu (DEB).
- [Reproducible Windows performance measurements](docs/benchmarks.md).

## Next

- [ ] Reduce startup time and idle work. Compare paired launches, memory and tab workloads on the same hardware.
- [ ] Add pinned tabs and keep the active tab visible in narrow windows.
- [ ] Add a retry action to failed navigations.
- [ ] Improve bookmark editing, folder management and history filters.
- [ ] Extend download handling, find-in-page and printing across platforms.
- [ ] Verify keyboard navigation, high DPI, screen readers, contrast and fullscreen behavior on physical desktops.
- [ ] Expand compatibility tests and arrange an independent security review before recommending Luma for sensitive accounts.
