#!/usr/bin/env bash
set -euo pipefail
umask 022
cd "$(dirname "$0")/.."

if [[ "$(uname -s)" != Linux || "$(dpkg --print-architecture)" != amd64 ]]; then
  echo "Build the Linux x64 package on an amd64 Debian or Ubuntu host." >&2
  exit 1
fi

package=luma-browser
artifact=Luma-linux-x64.deb
version=$(python3 -c 'import tomllib; print(tomllib.load(open("Cargo.toml", "rb"))["package"]["version"])')
maintainer="DontCallMeShurley <DontCallMeShurley@users.noreply.github.com>"
binary="${CARGO_TARGET_DIR:-target}/release/luma"
if [[ ! -x "$binary" ]]; then
  echo "Run cargo build --locked --release before packaging Luma." >&2
  exit 1
fi

mkdir -p dist
work=$(mktemp -d "$PWD/dist/.linux-XXXXXXXX")
trap 'rm -rf -- "$work"' EXIT
root="$work/debian/$package"
docs="usr/share/doc/$package"
desktop="usr/share/applications/$package.desktop"
icon="usr/share/icons/hicolor/scalable/apps/$package.svg"

install -Dm755 "$binary" "$root/usr/bin/luma"
install -Dm644 ui/marks/app.svg "$root/$icon"
install -Dm644 LICENSE "$root/$docs/copyright"
ln -s copyright "$root/$docs/LICENSE"
install -m644 THIRD_PARTY.md "$root/$docs/"
python3 scripts/notices.py "$root/$docs/DEPENDENCIES.txt"
test -s "$root/$docs/DEPENDENCIES.txt"

# Luma currently opens its own home page and accepts no URL arguments.
install -d "$root/usr/share/applications" "$root/DEBIAN"
cat > "$root/$desktop" <<EOF
[Desktop Entry]
Type=Application
Name=Luma
GenericName=Web Browser
Comment=Browse the web with Luma
Exec=luma
Icon=$package
Terminal=false
Categories=Network;WebBrowser;
EOF

# Keep Debian's source metadata and generated substitution variables in staging.
cat > "$work/debian/control" <<EOF
Source: $package
Section: web
Priority: optional
Maintainer: $maintainer
Homepage: https://github.com/DontCallMeShurley/luma-browser
Build-Depends: libgtk-3-dev, libwebkit2gtk-4.1-dev (>= 2.40)

Package: $package
Architecture: amd64
Depends: \${shlibs:Depends}
Description: Luma web browser
 Browse with GTK and WebKitGTK, manage bookmarks and history, and
 restore tabs on demand.
EOF
cat > "$work/debian/changelog" <<EOF
$package ($version) noble; urgency=medium

  * Package Luma $version for Ubuntu 24.04.

 -- $maintainer  $(date -Ru)
EOF
(
  cd "$work"
  dpkg-shlibdeps "debian/$package/usr/bin/luma"
  dpkg-gencontrol -p"$package" -P"debian/$package"
  dpkg-deb --root-owner-group --build "debian/$package" "$artifact"
)

deb="$work/$artifact"
dpkg-deb --info "$deb"
dpkg-deb --contents "$deb"
[[ "$(dpkg-deb --field "$deb" Package)" == "$package" ]]
[[ "$(dpkg-deb --field "$deb" Version)" == "$version" ]]
[[ "$(dpkg-deb --field "$deb" Architecture)" == amd64 ]]
depends=$(dpkg-deb --field "$deb" Depends)
for library in libc6 libglib2.0-0 libgtk-3-0 libwebkit2gtk-4.1-0; do
  if [[ "$depends" != *"$library"* ]]; then
    echo "Missing runtime dependency $library in $artifact." >&2
    exit 1
  fi
done

check="$work/extracted"
dpkg-deb --extract "$deb" "$check"
desktop-file-validate "$check/$desktop"
cmp "$binary" "$check/usr/bin/luma"
cmp ui/marks/app.svg "$check/$icon"
cmp LICENSE "$check/$docs/LICENSE"
cmp THIRD_PARTY.md "$check/$docs/THIRD_PARTY.md"
cmp "$root/$docs/DEPENDENCIES.txt" "$check/$docs/DEPENDENCIES.txt"
WEBKIT_DISABLE_DMABUF_RENDERER=1 LIBGL_ALWAYS_SOFTWARE=1 \
  xvfb-run -a "$check/usr/bin/luma" --self-test
mv -f -- "$deb" "dist/$artifact"
