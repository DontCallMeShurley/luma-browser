#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
if [[ "${1:-}" == --universal && "$(uname -s)" != Darwin ]]; then
  echo "Universal 2 packages must be built and tested on macOS." >&2
  exit 1
fi
mkdir -p dist
case "$(uname -s)" in
  Darwin)
    host="$(uname -m)"
    arch="$host"
    bundle="dist/Luma.app"
    if [[ "${1:-}" == --universal ]]; then
      arch=universal2
      bundle="dist/universal2/Luma.app"
    fi
    exe="$bundle/Contents/MacOS/Luma"
    notices="$bundle/Contents/Resources/DEPENDENCIES.txt"
    mkdir -p "$bundle/Contents/MacOS" "$bundle/Contents/Resources"
    if [[ "$arch" == universal2 ]]; then
      case "$host" in arm64|x86_64) ;; *) exit 1 ;; esac
      if [[ "$(sysctl -in sysctl.proc_translated)" == 1 ]]; then
        echo "Run the Universal 2 build in a native shell." >&2
        exit 1
      fi
      targets=(x86_64-apple-darwin aarch64-apple-darwin)
      slices=()
      for target in "${targets[@]}"; do
        cargo build --locked --release --target "$target"
        slices+=("target/$target/release/luma")
      done
      lipo -create "${slices[@]}" -output "$exe"
      lipo "$exe" -verify_arch x86_64 arm64
      chmod 755 "$exe"
      python3 scripts/notices.py "$notices" "${targets[@]}"
    else
      [ "$arch" != x86_64 ] || arch=x64
      install -m 755 target/release/luma "$exe"
      python3 scripts/notices.py "$notices"
    fi
    cp LICENSE THIRD_PARTY.md "$bundle/Contents/Resources/"
    test -s "$notices"
    version="$(sed -n 's/^version = "\([^"]*\)"/\1/p' Cargo.toml | head -1)"
    cat > "$bundle/Contents/Info.plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "https://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>CFBundleIdentifier</key><string>io.github.dontcallmeshurley.luma</string>
  <key>CFBundleName</key><string>Luma</string>
  <key>CFBundleExecutable</key><string>Luma</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleVersion</key><string>$version</string>
  <key>CFBundleShortVersionString</key><string>$version</string>
  <key>CFBundleDevelopmentRegion</key><string>en</string>
  <key>NSHighResolutionCapable</key><true/>
  <key>NSAppTransportSecurity</key><dict>
    <key>NSAllowsArbitraryLoadsInWebContent</key><true/>
    <key>NSAllowsLocalNetworking</key><true/>
  </dict>
</dict></plist>
PLIST
    plutil -lint "$bundle/Contents/Info.plist"
    codesign --force --sign - "$bundle"
    codesign --verify --strict --all-architectures "$bundle"
    /usr/bin/arch "-$host" "$exe" --self-test
    ditto -c -k --keepParent "$bundle" "dist/Luma-macos-$arch.zip"
    unzip -tq "dist/Luma-macos-$arch.zip"
    ;;
  Linux)
    mkdir -p dist/luma
    install -m 755 target/release/luma dist/luma/luma
    cp LICENSE THIRD_PARTY.md dist/luma/
    python3 scripts/notices.py dist/luma/DEPENDENCIES.txt
    xvfb-run -a dist/luma/luma --self-test
    tar -C dist -czf dist/Luma-linux-x64.tar.gz luma
    tar -tzf dist/Luma-linux-x64.tar.gz
    ;;
  *) echo "Unsupported system" >&2; exit 1 ;;
esac
