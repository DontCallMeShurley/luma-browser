#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p dist
case "$(uname -s)" in
  Darwin)
    arch="$(uname -m)"
    [ "$arch" != x86_64 ] || arch=x64
    bundle="dist/Luma.app"
    mkdir -p "$bundle/Contents/MacOS" "$bundle/Contents/Resources"
    install -m 755 target/release/luma "$bundle/Contents/MacOS/Luma"
    cp LICENSE THIRD_PARTY.md "$bundle/Contents/Resources/"
    python3 scripts/notices.py "$bundle/Contents/Resources/DEPENDENCIES.txt"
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
    codesign --verify --strict "$bundle"
    "$bundle/Contents/MacOS/Luma" --self-test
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
