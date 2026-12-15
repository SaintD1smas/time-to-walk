#!/bin/zsh
# Time to Walk: installer for the downloaded release. Double-click it (the first time: right-click -> Open, because the
# app is not notarized by Apple). It needs the internet once, to download Python and MediaPipe (about 1 GB).
#
# What it does: puts the engine in ~/Library/Application Support/Час пройтись/engine, creates its Python environment there,
# copies "Час пройтись.app" to /Applications and starts it. Run it again to update; settings and statistics are kept.
set -e
cd "$(dirname "$0")"
SUPPORT="$HOME/Library/Application Support/Час пройтись"
ENGINE="$SUPPORT/engine"
NAME="Час пройтись.app"
DEST="${PORA_INSTALL_APPS:-/Applications}"
[ -w "$DEST" ] || { DEST="$HOME/Applications"; mkdir -p "$DEST"; }

echo "==> Stopping the running app (if any)"
[ -n "$PORA_NO_OPEN" ] || pkill -f "MacOS/pora-notifier" 2>/dev/null || true  # (PORA_NO_OPEN: test run, leave a running app alone)
sleep 1

echo "==> Copying the engine to $ENGINE"
mkdir -p "$ENGINE"
rm -rf "$ENGINE/vendor"
cp -R engine/sit_reminder.py engine/l10n.py engine/requirements.txt engine/vendor "$ENGINE/"

if [ -x "$ENGINE/.venv/bin/python" ] && "$ENGINE/.venv/bin/python" -c "import mediapipe" 2>/dev/null; then
  echo "==> Python environment is already there, keeping it"
else
  echo "==> Creating the Python environment (downloads about 1 GB, a few minutes)"
  PY=""
  for candidate in python3.12 python3.11 python3.10; do
    command -v "$candidate" >/dev/null 2>&1 && { PY="$(command -v "$candidate")"; break; }
  done
  rm -rf "$ENGINE/.venv"
  if [ -n "$PY" ]; then
    "$PY" -m venv "$ENGINE/.venv"
    "$ENGINE/.venv/bin/python" -m pip install --quiet --upgrade pip
    "$ENGINE/.venv/bin/python" -m pip install -r "$ENGINE/requirements.txt"
  else
    # No suitable Python (MediaPipe 0.10.21 needs 3.10-3.12): fetch a private one with uv, nothing is installed system-wide.
    echo "    no Python 3.10-3.12 found, downloading one with uv"
    UVDIR="$SUPPORT/uv"
    mkdir -p "$UVDIR"
    [ -x "$UVDIR/uv" ] || curl -LsSf https://astral.sh/uv/install.sh | env UV_UNMANAGED_INSTALL="$UVDIR" sh
    "$UVDIR/uv" venv --python 3.12 "$ENGINE/.venv"
    "$UVDIR/uv" pip install --python "$ENGINE/.venv/bin/python" -r "$ENGINE/requirements.txt"
  fi
  "$ENGINE/.venv/bin/python" -c "import mediapipe" || { echo "MediaPipe did not install"; exit 1; }
fi

echo "==> Installing the app into $DEST"
rm -rf "$DEST/$NAME"
cp -R "$NAME" "$DEST/"
xattr -dr com.apple.quarantine "$DEST/$NAME" 2>/dev/null || true

echo
echo "Done. Time to Walk is in the menu bar. macOS will ask for camera and notification access on first launch."
[ -n "$PORA_NO_OPEN" ] || open "$DEST/$NAME"
