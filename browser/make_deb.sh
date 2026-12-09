#!/usr/bin/env bash
# Linux installer: turn the packaged AEGIS tarball into a .deb (Ubuntu/Debian).
# Usage: browser/make_deb.sh <aegis-...linux-x86_64.tar.xz> <version> [out.deb]
# Installs to /opt/aegis (root-owned, so a child account can't edit distribution/policies.json),
# adds /usr/bin/aegis, a menu entry and icons. Needs only dpkg-deb.
set -euo pipefail
if [ $# -lt 2 ]; then echo "usage: browser/make_deb.sh <tarball> <version> [out.deb]" >&2; exit 2; fi
TAR=$(realpath "$1"); VER=$2; OUT=$(realpath -m "${3:-AEGIS-beta-linux-amd64.deb}")
HERE=$(cd "$(dirname "$0")" && pwd)
W=$(mktemp -d); trap 'rm -rf "$W"' EXIT
R=$W/root

mkdir -p "$R/opt" "$R/usr/bin" "$R/usr/share/applications" "$R/DEBIAN"
tar -xJf "$TAR" -C "$R/opt"                       # -> /opt/aegis
ln -s /opt/aegis/aegis "$R/usr/bin/aegis"
for s in 16 32 48 64 128 256; do
  mkdir -p "$R/usr/share/icons/hicolor/${s}x${s}/apps"
  cp "$HERE/branding-art/default$s.png" "$R/usr/share/icons/hicolor/${s}x${s}/apps/aegis.png"
done

cat > "$R/usr/share/applications/aegis.desktop" <<EOF
[Desktop Entry]
Name=AEGIS
GenericName=Safe Web Browser
Comment=Study & safe browsing for children and teens (beta)
Exec=/opt/aegis/aegis %u
Icon=aegis
Terminal=false
Type=Application
Categories=Network;WebBrowser;Education;
MimeType=text/html;x-scheme-handler/http;x-scheme-handler/https;
StartupWMClass=aegis
EOF

cat > "$R/DEBIAN/control" <<EOF
Package: aegis-browser
Version: $VER
Section: web
Priority: optional
Architecture: amd64
Maintainer: AEGIS Browse <https://github.com/Hany-hazem/AEGIS-Browse/issues>
Homepage: https://github.com/Hany-hazem/AEGIS-Browse
Depends: libgtk-3-0t64 | libgtk-3-0, libasound2t64 | libasound2, libx11-xcb1, libdbus-1-3
Installed-Size: $(du -sk "$R/opt" | cut -f1)
Description: AEGIS safe browser for children and teens (beta)
 A Firefox ESR based browser with a built-in, locked safety extension that
 checks new pages and shares only a calm summary with the parent.
EOF

# refresh the menu and icon caches when the tools exist (they're optional)
cat > "$R/DEBIAN/postinst" <<'EOF'
#!/bin/sh
set -e
command -v update-desktop-database >/dev/null && update-desktop-database -q /usr/share/applications || true
command -v gtk-update-icon-cache >/dev/null && gtk-update-icon-cache -q /usr/share/icons/hicolor || true
EOF
cp "$R/DEBIAN/postinst" "$R/DEBIAN/postrm"
chmod 755 "$R/DEBIAN/postinst" "$R/DEBIAN/postrm"

chmod -R go-w "$R"   # files root-owned and not group-writable, whatever the builder's umask
dpkg-deb --root-owner-group -Zxz --build "$R" "$OUT" >/dev/null
echo "$OUT"
