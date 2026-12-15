#!/bin/zsh
# Builds the archive that goes to GitHub Releases: dist/TimeToWalk-<version>-macos.zip
#   ./tools/make-release.sh            version is read from notifier/Info.plist
# The archive holds the universal (Apple Silicon + Intel) app, the engine sources and Install.command.
set -e
cd "$(dirname "$0")/.."
VERSION="$(/usr/libexec/PlistBuddy -c 'Print :CFBundleShortVersionString' notifier/Info.plist)"
OUT="dist/TimeToWalk-$VERSION-macos"
rm -rf "$OUT" "$OUT.zip"
./notifier/build.sh --release
mkdir -p "$OUT/engine"
cp -R "notifier/.build/Час пройтись.app" "$OUT/"
cp sit_reminder.py l10n.py requirements.txt "$OUT/engine/"
cp -R vendor "$OUT/engine/vendor"
find "$OUT" -name __pycache__ -prune -exec rm -rf {} +
cp tools/Install.command "$OUT/Install.command"
cp LICENSE "$OUT/LICENSE"
cat > "$OUT/READ ME FIRST.txt" <<TXT
Time to Walk $VERSION (Час пройтись)

1. Right-click "Install.command" and choose Open (the first time only: the app is not notarized by Apple).
2. Wait a few minutes: it downloads Python and MediaPipe (about 1 GB) once.
3. Allow the camera and notifications when macOS asks.

Needs macOS 13 or newer. Everything runs on your Mac, nothing is sent anywhere.
More: https://github.com/SaintD1smas/time-to-walk
TXT
(cd dist && ditto -c -k --norsrc --keepParent "TimeToWalk-$VERSION-macos" "TimeToWalk-$VERSION-macos.zip")
echo "Done: dist/TimeToWalk-$VERSION-macos.zip ($(du -h "dist/TimeToWalk-$VERSION-macos.zip" | cut -f1))"
