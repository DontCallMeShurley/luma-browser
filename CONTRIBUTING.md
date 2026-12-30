# Building Luma

Install stable Rust with rustfmt, Git and the toolchain for your platform. From a clean checkout use `cargo fmt --all -- --check` to check formatting. Node.js can check the shared shell with `node --check ui/app.js`.

## Windows x64

Use PowerShell 7, the Rust MSVC toolchain, Visual Studio C++ Build Tools, Windows SDK and [WebView2 Runtime](https://developer.microsoft.com/microsoft-edge/webview2/).

~~~powershell
.\build.ps1 -Test
.\build.ps1 -Package -Online
~~~

The first command runs Rust tests and the hidden browser scenario against a loopback server. It replaces `Luma.exe` in the project folder, so close any running copy first. The second command adds a live HTTPS check and produces a standalone `Luma.exe` with embedded license notices and writes its SHA-256 checksum under `dist`. It leaves the existing executable in place.

A normal launch uses the real Luma profile. For a test launch use `--self-test`. Never use real logins, browser profiles or password exports in a test. See [Windows benchmarks](docs/benchmarks.md) for the separate performance harness.

Run `python scripts/check-benchmarks.py` to verify the README. Use `bench/compare.py --reuse-profiles` for relaunches and `bench/memory.py --luma dist/Luma.exe --pairs 6` for tab memory. Both Windows tests use temporary profiles. See [Performance](.github/workflows/performance.yml) for dependencies and Rust measurements.

## macOS

Use Xcode Command Line Tools. Apple Silicon and Intel builds use Cocoa and WKWebView. Run the following commands from the project root.

~~~sh
cargo test --locked --release
cargo build --locked --release
bash scripts/package-macos.sh
~~~

For a Universal 2 build, install both targets with `rustup target add x86_64-apple-darwin aarch64-apple-darwin` and run `bash scripts/package-macos.sh --universal`. The script creates the app bundle, applies an ad hoc signature, checks all included architectures, exercises the host architecture against a local page and repeats the launch check from a verified, read-only DMG. Distribution builds still need a verified signing identity and notarization.

## Linux

On Ubuntu 24.04 build a Debian package with Python 3.11 or newer and the tools below. The package script checks the dependencies and desktop launcher, then uses Xvfb to run the extracted app.

~~~sh
sudo apt-get install build-essential pkg-config libgtk-3-dev libwebkit2gtk-4.1-dev xvfb xauth dpkg-dev desktop-file-utils
cargo test --locked --release
cargo build --locked --release
bash scripts/package-linux.sh
~~~

## How the project fits together

- `src/library.rs`, `src/profile.rs` and `src/session.rs` implement address handling, profile persistence and recovery.
- `src/shell.rs` embeds `ui` in the app. Only this trusted local view receives a command bridge. Keep web content in separate views.
- `src/windows.rs`, `src/browser.rs` and `src/engine.rs` handle Win32 and WebView2. The WebKit ports share `src/desktop.rs` and use `native/luma.h` to call the platform adapters.
- Write user-facing strings in English. Include translations under `locales` and preserve named placeholders. The shell uses `tr` for labels, not for website titles or personal data.

## Feature comparison

Check the [workflow checklist](docs/feature-coverage.md) and [command index](docs/chromium-commands.md) when adding features. Update platform cells and link relevant code or tests. Run `python scripts/check-commands.py` from the repository root to verify the baseline offline. With full Git history, add `--evidence` to check the pinned files and line ranges.

The optional offline tests use Python 3.11 or newer. The tab test checks pinned tabs, keyboard hints and whether the first and last tabs remain clickable in narrow windows. The downloads test checks progress, cancellation, reveal, localization and the list limit using synthetic events. The WebKit app self-test downloads a real loopback attachment to a temporary directory and verifies its contents without showing a dialog.

~~~sh
python -m pip install psutil==7.2.2 playwright==1.58.0
python -m playwright install chromium webkit
python bench/tabs.py
python bench/tab_scrolling.py
python bench/tab_search.py
python bench/scoped_search.py
python bench/omnibox.py --pairs 6 --output omnibox.json
python bench/large_tabs.py --pairs 6 --output large-tabs.json
python bench/first_layout.py --pairs 6 --output first-layout.json
python bench/restore_layout.py --pairs 6 --output restore-layout.json
python bench/folder_rename.py
python bench/tab_switch.py --pairs 6 --output tab-switch.json
python bench/selection.py --pairs 6 --output selection.json
python bench/downloads.py
python bench/history_filters.py
python bench/history_groups.py
python bench/marked_tabs.py
python bench/recent_tabs.py
python bench/history_push.py --pairs 6 --output history-push.json
python bench/folder_jump.py --pairs 6 --output folder-jump.json
python bench/folder_search.py --pairs 6 --output folder-search.json
python bench/tab_updates.py --pairs 6 --output tab-updates.json
python bench/history_list.py --pairs 6 --output history-list.json
python bench/history_delta.py --pairs 6 --output history-updates.json
python bench/bookmark_edit.py
python bench/bookmark_folder.py --pairs 6 --output folder-list.json
python bench/bookmark_list.py --pairs 6 --output bookmark-list.json
~~~

## Releases

[Desktop CI](.github/workflows/desktop.yml) tests all three platforms. Use **Run workflow → Run the Universal 2 app on Apple Silicon** for an extra native check. For a new version, update Cargo and the measured README table. Write the opening paragraph in `.github/releases/vX.Y.Z.md`. Preview with `python scripts/check-benchmarks.py --notes X.Y.Z`. A push to `main` publishes the packages with that intro, the verified comparison and download links.

## Contributions

Keep each pull request focused on one change. Add regression tests for bugs and check both themes and keyboard navigation for UI changes. Reports should include the operating system and version, Luma version, display scale and short reproduction steps using public pages. Remove private URLs, logins, password exports and raw profiles from issues, logs and screenshots.
