# Luma roadmap

Use [feature coverage](docs/feature-coverage.md) for the workflow checklist and the [Chromium command index](docs/chromium-commands.md) for individual actions. Track functionality alongside [performance](docs/benchmarks.md).

## Available in 0.11.0

- Open a tab beside another tab, move tabs one step and switch between loaded tabs without rebuilding the strip.
- Search history by title or address and filter by site and local calendar dates.
- Bookmark all open pages to a folder, edit individual bookmarks and search across the library.
- Download progress, cancellation and reveal on Mac and Linux. Windows uses the WebView2 dialog.
- Pinned tabs, a scrollable tab strip and confirmed actions to close other tabs or tabs to the right.
- Find on the current page with previous and next controls, plus native print dialogs.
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
- [ ] Add a retry action to failed navigations.
- [ ] Open all bookmarks in a folder on demand. Add folder renaming, reordering, import and export.
- [ ] Group related visits and allow clearing only the filtered history.
- [ ] Verify native save dialogs and reveal actions on physical desktops. Add retry and resume support.
- [ ] Verify print dialog cancellation, PDF output and printer behavior on physical desktops.
- [ ] Add profile switching, private sessions and explicit per-site data controls.
- [ ] Track tab grouping, multiple windows, reading lists, accessibility and extension compatibility against the workflow checklist.
- [ ] Verify keyboard navigation, high DPI, screen readers, contrast and fullscreen behavior on physical desktops.
- [ ] Expand compatibility tests and arrange an independent security review before recommending Luma for sensitive accounts.
