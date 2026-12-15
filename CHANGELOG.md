# Changelog

## 0.2.0

- Downloadable release: universal app (Apple Silicon and Intel) with `Install.command`; the app finds its engine in
  `~/Library/Application Support/Час пройтись/engine` when it was not built from a project folder.
- Pause tile (5/15/30 min, 1/2 h, until the end of the day, custom), hover tooltips on the day and hourly charts.
- The sitting timer and the card state survive an engine restart; a face high in the frame counts as standing;
  after-call silence is shown separately; 104 break ideas; the card grows by 10 % per step.
- ⌘W closes the settings and statistics windows; the language picker is a segmented control.
- Fix: the motion check crashed when the camera changed its frame size.
- `ignoreMicApps` in `settings.json` (or `--ignore-mic-app`) lists programs whose microphone use is not a call.
- Minimum macOS is now 13.

- English is now the default language of the app and the engine; Ukrainian stays available
  (*Settings → App → Language*, `--lang`, `PORA_LANG`).
- MIT license, contribution guide, issue templates and CI.

## 0.1

- Menu bar app with a sitting ring, popover, statistics with a day score and a week view, settings, camera view.
- Corner card that grows when ignored, call detection, distance estimate, evening summary.
