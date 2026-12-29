# Building Luma

Use Windows x64, PowerShell 7, current stable Rust for MSVC, Visual Studio C++ Build Tools, the Windows SDK and the [WebView2 Runtime](https://developer.microsoft.com/microsoft-edge/webview2/).

~~~powershell
git clone https://github.com/DontCallMeShurley/luma-browser.git
cd luma-browser
cargo fmt --all -- --check
.\build.ps1 -Test
~~~

The script builds with `Cargo.lock`, runs Rust tests and exercises WebView2 in a temporary profile against a local server. Close any running copy of `Luma.exe` before replacing it. To include an HTTPS check against example.com, run `.\build.ps1 -Online`.

Run `.\Luma.exe` to open a normal window. This uses the profile in `%LOCALAPPDATA%\LumaBrowser`. Keep a backup before trying development builds.

## Packaging

Run `.\build.ps1 -Package -Online` from a clean checkout to create a tested x64 ZIP and SHA-256 checksum in `dist`. The packaging step verifies the archive contents and leaves the local executable in place.

## Reporting a problem

Include your Windows build, Luma version, display scale and the shortest steps that reproduce the issue on a public page. Use synthetic data. Keep profiles, private URLs, sign-in details, password exports and unedited logs out of public issues.

## Sending a change

Keep each pull request focused on one change. Describe how to test it and add a regression test when fixing a bug. For UI changes, include a screenshot from a clean test profile. Check keyboard navigation and both themes.
