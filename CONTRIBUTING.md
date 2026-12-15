# Contributing

Thanks for helping! The project is a small macOS app: a Python engine (`sit_reminder.py`) plus a Swift menu bar
app in `notifier/`. It is alpha software, so small focused changes are easiest to review.

## Setup

```bash
python3.12 -m venv .venv && source .venv/bin/activate   # MediaPipe 0.10.21 needs Python 3.10-3.12
pip install -r requirements.txt pytest
python -m pytest tests -q                                # no camera needed
python tools/check_l10n.py                               # needs: pip install tree-sitter tree-sitter-swift
./notifier/build.sh                                      # builds the app into notifier/.build/ (macOS, Xcode tools)
./notifier/.build/"Час пройтись.app"/Contents/MacOS/pora-notifier --selftest-insights
```

Do not run `vendor/step_away/main.py`: it is the original Step-Away and locks your screen. Keep `vendor/` unmodified.

## Languages

English is the default, Ukrainian is the second language. Adding or changing text:

- **Engine (Python):** every user-visible string lives in `l10n.py` (`EN` and `UK` catalogs). Use `t("key", ...)`;
  `tests/test_l10n.py` fails when the catalogs drift apart or a key is unused.
- **App (Swift):** write the Ukrainian text as `tr("...")` (the Ukrainian text is the key, `\(x)` becomes `{0}`)
  and add the English text to `notifier/L10nEnglish.swift`. `python tools/check_l10n.py` (also run by CI) reports a
  missing translation, a different placeholder or a stray literal.
- **A new language** means one more catalog in `l10n.py` and one more table next to `L10nEnglish.swift`: open an issue first.

## Pull requests

- Keep tests green and add a test for new logic (the engine takes fake cameras, clocks and microphones; see `tests/test_app.py`).
- For UI changes, attach a screenshot. `pora-notifier --snapshot-settings FILE` and the other `--snapshot-*` modes
  render the windows without a camera.
- One topic per PR, a short description of what and why. Code comments are mostly in Russian or Ukrainian: English
  comments are welcome, and translating old ones as you touch them is appreciated but not required.
- Privacy is a core promise: no networking code, frames are never saved. A change that breaks it will not be merged.

## Reporting bugs

Use the issue templates. Please include macOS version, Mac model, `python sit_reminder.py --doctor` output and the
engine log (`~/Library/Logs/Час пройтись/engine.log`). Remove anything you do not want to share.

By contributing you agree that your work is released under the [MIT License](LICENSE).
