#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
if [[ "$(uname -s)" != Darwin ]]; then
  echo "Build and test the disk image on macOS." >&2
  exit 1
fi
host="$(uname -m)"
case "$host" in
  arm64) arch=arm64 ;;
  x86_64) arch=x64 ;;
  *) echo "Unsupported macOS architecture: $host" >&2; exit 1 ;;
esac
if [[ "$(sysctl -in sysctl.proc_translated)" == 1 ]]; then
  echo "Run the build in a native shell." >&2
  exit 1
fi
case "$#" in
  0) ;;
  1) [[ "$1" == --universal ]] || exit 2; arch=universal2 ;;
  *) echo "Usage: bash scripts/package-macos.sh [--universal]" >&2; exit 2 ;;
esac

mkdir -p dist
work="$(mktemp -d "$PWD/dist/.luma-dmg.XXXXXXXX")"
stage="$work/source"
bundle="$stage/Luma.app"
exe="$bundle/Contents/MacOS/Luma"
resources="$bundle/Contents/Resources"
image="$work/Luma-macos-$arch.dmg"
mount="$work/check"
mounted=0
cleanup() {
  if (( mounted )); then
    hdiutil detach "$mount" || return 1
  fi
  rm -rf -- "$work"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

mkdir -p "$bundle/Contents/MacOS" "$resources" "$mount"
ln -s /Applications "$stage/Applications"
if [[ "$arch" == universal2 ]]; then
  targets=(x86_64-apple-darwin aarch64-apple-darwin)
  slices=()
  for target in "${targets[@]}"; do
    cargo build --locked --release --target "$target"
    slices+=("target/$target/release/luma")
  done
  lipo -create "${slices[@]}" -output "$exe"
  chmod 755 "$exe"
  python3 scripts/notices.py "$resources/DEPENDENCIES.txt" "${targets[@]}"
else
  cargo build --locked --release
  install -m 755 target/release/luma "$exe"
  python3 scripts/notices.py "$resources/DEPENDENCIES.txt"
fi
cp LICENSE THIRD_PARTY.md "$resources/"
test -s "$resources/DEPENDENCIES.txt"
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

check_app() {
  local app="$1" binary="$1/Contents/MacOS/Luma"
  test -x "$binary"
  if [[ "$arch" == universal2 ]]; then
    lipo "$binary" -verify_arch x86_64 arm64
  else
    lipo "$binary" -verify_arch "$host"
  fi
  codesign --verify --strict --all-architectures "$app"
  /usr/bin/arch "-$host" "$binary" --self-test
}

plutil -lint "$bundle/Contents/Info.plist"
codesign --force --sign - "$bundle"
check_app "$bundle"
hdiutil create -volname Luma -fs HFS+ -format UDZO -srcfolder "$stage" "$image"
hdiutil verify "$image"
hdiutil attach -readonly -nobrowse -noautoopen -mountpoint "$mount" "$image"
mounted=1
[[ -L "$mount/Applications" && "$(readlink "$mount/Applications")" == /Applications ]]
[[ -d "$mount/Luma.app" && ! -L "$mount/Luma.app" ]]
diff -qr "$bundle" "$mount/Luma.app"
check_app "$mount/Luma.app"
hdiutil detach "$mount"
mounted=0
mv -f "$image" dist/
