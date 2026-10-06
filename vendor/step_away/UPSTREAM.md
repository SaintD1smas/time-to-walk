# Step-Away (vendored, unmodified)

- Source: https://github.com/Tarun5v/Step-Away
- Commit: `03028fda27dd70e081c5d21cee7647f2652997f4`
- License: MIT (see `LICENSE` in this directory)

`main.py` is a byte-for-byte copy of upstream. Do not edit it here: all of this
project's own behaviour lives in `sit_reminder.py`, which imports the presence
detection (camera + MediaPipe face detection + smoothing) from this file.
To update, copy the new upstream `main.py` over it and bump the commit above.
