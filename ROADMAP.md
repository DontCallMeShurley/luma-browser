# Luma roadmap

## Available in 0.4.0

- Tabs, bookmark folders, history, site zoom, themes and new tab shortcuts.
- A separate local profile with an optional password import from a user-selected CSV.
- Atomic library updates and a single writer per profile. Recovery restores bookmarks and preferences without copying the browsing history.
- Optional recovery for up to 64 eligible HTTPS tabs. After an interruption, Luma asks before opening pages. On a normal restart, it can open the active page and load other tabs on demand.

## Next

- [ ] Add pinned tabs and keep the active tab visible in narrow windows. Test reordering, search and restore with a crowded tab strip.
- [ ] Show a useful error page and retry action when a site fails to load.
- [ ] Search and edit bookmarks, manage folders and delete individual history items.
- [ ] Check interrupted downloads, cancellation, printing and find-in-page.
- [ ] Review keyboard focus, contrast, both themes and high DPI. Keep a single title bar.
- [ ] Add an English interface while keeping Russian as the default.
- [ ] Measure idle work and memory use with a repeatable local workload.

## Release checks

Build from a clean checkout using the lockfile. Run Rust and WebView2 tests with synthetic data, verify upgrades and recovery, and compare the published archive against its checksum. Document any gaps. Luma still needs an independent security review and broader compatibility testing.
