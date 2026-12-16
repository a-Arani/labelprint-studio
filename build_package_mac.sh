#!/bin/bash
# Builds the macOS package: "LabelPrint Studio.app" with its own Python (python-build-standalone), zipped as
#   dist/LabelPrintStudio-v<version>-macos-<arch>.zip      (arch: arm64 = Apple Silicon, x86_64 = Intel)
#
#   ./build_package_mac.sh            # for this Mac's CPU
#   ./build_package_mac.sh arm64      # or: x86_64, or: all (both)
#
# Run it on a Mac (it uses ditto and codesign). PBS_URL=<url of an install_only .tar.gz> overrides the Python download.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")" && pwd)"
PYMINOR="3.12"
NAME="LabelPrintStudio"
APPNAME="LabelPrint Studio"
VERSION="$(sed -n 's/^VERSION = "\([0-9.]*\)"/\1/p' "$ROOT/app/meta.py")"
DIST="$ROOT/dist"
BUILD="$ROOT/build"

ARCH="${1:-$(uname -m)}"
if [ "$ARCH" = "all" ]; then
  "$0" arm64
  "$0" x86_64
  exit 0
fi
case "$ARCH" in
  arm64|aarch64) ARCH=arm64; TRIPLE=aarch64-apple-darwin ;;
  x86_64|intel) ARCH=x86_64; TRIPLE=x86_64-apple-darwin ;;
  *) echo "Unknown architecture: $ARCH (use arm64, x86_64 or all)"; exit 1 ;;
esac

# ---------------------------------------------------------------- Python
mkdir -p "$BUILD"
SHA=""
if [ -z "${PBS_URL:-}" ]; then
  echo "Finding the latest standalone Python $PYMINOR for $TRIPLE..."
  PBS="https://github.com/astral-sh/python-build-standalone/releases/download"
  TAG="${PBS_TAG:-$(curl -fsSL https://raw.githubusercontent.com/astral-sh/python-build-standalone/latest-release/latest-release.json |
    sed -n 's/.*"tag": *"\([0-9]*\)".*/\1/p')}"
  [ -n "$TAG" ] || { echo "Could not find the latest python-build-standalone release; set PBS_TAG or PBS_URL"; exit 1; }
  # The release's checksum list names every file, so the exact 3.12.x is found and the download is verified
  LINE="$(curl -fsSL "$PBS/$TAG/SHA256SUMS" | grep -E " cpython-$PYMINOR\.[0-9]+\+$TAG-$TRIPLE-install_only_stripped\.tar\.gz$" | head -n 1)"
  [ -n "$LINE" ] || { echo "Release $TAG has no Python $PYMINOR for $TRIPLE; set PBS_TAG or PBS_URL"; exit 1; }
  SHA="${LINE%% *}"
  FILE="${LINE##* }"
  PBS_URL="$PBS/$TAG/${FILE//+/%2B}"
fi
PYTAR="$BUILD/$(basename "${PBS_URL//%2B/+}")"
if [ ! -f "$PYTAR" ]; then
  echo "Downloading $PBS_URL"
  curl -fL --retry 3 -o "$PYTAR.part" "$PBS_URL"
  mv "$PYTAR.part" "$PYTAR"
fi
if [ -n "$SHA" ]; then
  GOT="$(shasum -a 256 "$PYTAR" 2>/dev/null || sha256sum "$PYTAR")"
  [ "${GOT%% *}" = "$SHA" ] || { echo "Checksum mismatch for $PYTAR"; rm -f "$PYTAR"; exit 1; }
fi

# ---------------------------------------------------------------- the .app
STAGE="$DIST/$NAME-macos-$ARCH"
APP="$STAGE/$APPNAME.app"
rm -rf "$STAGE"
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"
RES="$APP/Contents/Resources"

tar -xzf "$PYTAR" -C "$RES"            # unpacks as python/
rm -rf "$RES/python/lib/python$PYMINOR/test" "$RES/python/lib/python$PYMINOR/idlelib" \
       "$RES/python/lib/python$PYMINOR/tkinter" "$RES/python/lib/python$PYMINOR/turtledemo" \
       "$RES/python/lib/tcl"* "$RES/python/lib/tk"* "$RES/python/lib/itcl"* "$RES/python/lib/thread"* \
       "$RES/python/share" "$RES/python/include"

cp -R "$ROOT/app" "$ROOT/web" "$RES/"
cp "$ROOT/run.py" "$ROOT/LICENSE" "$ROOT/THIRD_PARTY_NOTICES.md" "$RES/"
cp "$ROOT/app/icon.icns" "$RES/icon.icns"
find "$RES/app" "$RES/web" -name "__pycache__" -type d -prune -exec rm -rf {} +
# Compile the app's Python once, so the first start is quick and nothing is written inside the app later
"$RES/python/bin/python3" -m compileall -q "$RES/app" "$RES/run.py" || true

sed "s/__VERSION__/$VERSION/g" "$ROOT/packaging/macos/Info.plist" > "$APP/Contents/Info.plist"
cp "$ROOT/packaging/macos/launcher.sh" "$APP/Contents/MacOS/LabelPrintStudio"
chmod +x "$APP/Contents/MacOS/LabelPrintStudio"

cp "$ROOT/packaging/macos/Stop LabelPrint Studio.command" "$STAGE/"
cp "$ROOT/packaging/macos/README.txt" "$STAGE/README.txt"
chmod +x "$STAGE/"*.command

# Ad-hoc signature: required to run on Apple Silicon (not a Developer ID; users still confirm the first open)
if command -v codesign >/dev/null 2>&1; then
  codesign --force --deep --sign - "$APP"
fi

# ---------------------------------------------------------------- zip
ZIP="$DIST/$NAME-v$VERSION-macos-$ARCH.zip"
rm -f "$ZIP"
if command -v ditto >/dev/null 2>&1; then
  (cd "$DIST" && ditto -c -k --sequesterRsrc --keepParent "$(basename "$STAGE")" "$ZIP")
else
  (cd "$DIST" && zip -qry "$ZIP" "$(basename "$STAGE")")
fi
echo "Done: $ZIP ($(du -h "$ZIP" | cut -f1))"
