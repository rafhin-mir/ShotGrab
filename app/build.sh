#!/bin/bash
# Builds Shotgrab.app from server.py + index.html and installs it to /Applications.
# Re-run after editing server.py or index.html.
set -e
cd "$(dirname "$0")"
OUT="$PWD/Shotgrab.app"
rm -rf "$OUT"
osacompile -s -o "$OUT" Shotgrab.applescript   # -s = stays open, so it shows in the Dock and has Quit
cp ../server.py ../index.html get-tools.sh "$OUT/Contents/Resources/"
plutil -replace CFBundleIdentifier -string com.rafhinvisuals.shotgrab "$OUT/Contents/Info.plist"
codesign --force --deep -s - "$OUT"   # re-sign after editing the bundle
rm -rf /Applications/Shotgrab.app
cp -R "$OUT" /Applications/
rm -f Shotgrab.zip && ditto -c -k --keepParent "$OUT" Shotgrab.zip   # what goes on the GitHub release
echo "Installed /Applications/Shotgrab.app and made app/Shotgrab.zip"
