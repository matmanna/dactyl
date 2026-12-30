#!/bin/sh
# Builds the app that shows Dactyl's notifications on macos, on a mac.
#   services/install/macos/build-notifier.sh <folder>     writes dactyl-notifier-macos-aarch64.tar.gz there
set -eu
[ "$#" -eq 1 ] || { echo "usage: build-notifier.sh <folder>" >&2; exit 2; }
here=$(CDPATH= cd -- "$(dirname "$0")" && pwd)
root=$(CDPATH= cd -- "$here/../../.." && pwd)
mkdir -p "$1"
out=$(CDPATH= cd -- "$1" && pwd)
work=$(mktemp -d "${TMPDIR:-/tmp}/dactyl-notifier.XXXXXX")
trap 'rm -rf "$work"' EXIT HUP INT TERM

app=$work/Dactyl.app
mkdir -p "$app/Contents/MacOS" "$app/Contents/Resources"
cp "$root/clients/linux/assets/dactyl.icns" "$app/Contents/Resources/Dactyl.icns"
cp "$root/LICENSE" "$app/Contents/Resources/LICENSE"
cat > "$app/Contents/Info.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
	<key>CFBundleExecutable</key><string>Dactyl</string>
	<key>CFBundleIdentifier</key><string>dev.dactyl.notifier</string>
	<key>CFBundleName</key><string>Dactyl</string>
	<key>CFBundleDisplayName</key><string>Dactyl</string>
	<key>CFBundleIconFile</key><string>Dactyl</string>
	<key>CFBundlePackageType</key><string>APPL</string>
	<key>CFBundleInfoDictionaryVersion</key><string>6.0</string>
	<key>CFBundleShortVersionString</key><string>1</string>
	<key>CFBundleVersion</key><string>1</string>
	<key>LSMinimumSystemVersion</key><string>12.0</string>
	<key>LSUIElement</key><true/>
</dict></plist>
PLIST
xcrun swiftc -O -target arm64-apple-macos12.0 "$here/notifier.swift" -o "$app/Contents/MacOS/Dactyl"
codesign --force --sign - --options runtime "$app"
codesign --verify --strict "$app"
COPYFILE_DISABLE=1 tar -C "$work" -czf "$out/dactyl-notifier-macos-aarch64.tar.gz" Dactyl.app
