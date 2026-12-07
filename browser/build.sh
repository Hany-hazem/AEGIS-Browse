#!/usr/bin/env bash
# Build the AEGIS browser for Windows x64 on Linux.  Usage: browser/build.sh <firefox-src>
#   firefox-src: an unpacked Firefox ESR source tarball (tested with 153.8.0esr), outside this repo.
# Needs ~40 GB of disk, msiextract (msitools) on PATH, Pillow for make_branding.py, and the Rust target x86_64-pc-windows-msvc.
set -euo pipefail
if [ $# -lt 1 ]; then echo "usage: browser/build.sh <firefox-src>" >&2; exit 2; fi
SRC=$(realpath "$1")
HERE=$(cd "$(dirname "$0")" && pwd)
REPO=$(dirname "$HERE")
export MOZCONFIG="$HERE/mozconfig"

python3 "$HERE/make_branding.py" "$SRC"
cd "$SRC"
./mach --no-interactive build

# built-in extension + locked policies, picked up by the packager from dist/bin/distribution
DIST="$SRC/obj-aegis-win64/dist/bin/distribution"
mkdir -p "$DIST/extensions"
rm -f "$DIST/extensions/aegis@aegis-browse.example.xpi"
(cd "$REPO/extension" && zip -qr -X "$DIST/extensions/aegis@aegis-browse.example.xpi" . -x "tests/*" "tools/*" "README.md")
cp "$HERE/policies.json" "$DIST/policies.json"

./mach package
ls -la "$SRC"/obj-aegis-win64/dist/*.zip
