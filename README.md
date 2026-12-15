# Time to Walk

[![CI](https://github.com/SaintD1smas/time-to-walk/actions/workflows/ci.yml/badge.svg)](https://github.com/SaintD1smas/time-to-walk/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
![Platform: macOS 13+](https://img.shields.io/badge/platform-macOS%2013%2B-lightgrey)
![Status: alpha](https://img.shields.io/badge/status-alpha-orange)

**English** · [Українська](README.uk.md)

A macOS menu bar app that watches through your MacBook camera how long you sit and tells you to take a walk
(«Час пройтись» in Ukrainian). Everything runs on your Mac: no accounts, no network, no frames saved.

Watches through your MacBook camera how long you sit at the desk without a break and, if you overstay,
puts an orange card in the corner of the screen: above your windows, impossible to swipe away, it says whether the
program sees you at the desk, turns green the moment it decides you got up, grows a little if you ignore it and
disappears by itself once the break is counted (a sound plays at every reminder). Stays silent during calls.

**Languages: English and Ukrainian.** English is the default; switch to Ukrainian (or back) in
*Settings → App → Language / Мова* (the app restarts to apply it), or run the engine with `--lang uk` / `PORA_LANG=uk`.
The screenshots below are in English; the same set in Ukrainian is in [README.uk.md](README.uk.md). More languages are
welcome (see [CONTRIBUTING.md](CONTRIBUTING.md)).

Author: [SaintD1smas](https://github.com/SaintD1smas). Licensed under the [MIT License](LICENSE).

Presence detection is not written from scratch: it uses [Step-Away](https://github.com/Tarun5v/Step-Away) (MIT),
which provides the camera, face detection via MediaPipe and smoothing over several frames. Its code lives in
`vendor/step_away/` unmodified. Everything else (sitting time, calls, reminders) is in `sit_reminder.py`.
Unlike Step-Away itself, there is no screen locking, full-screen overlays, water tracking or 20-20-20 rule:
only a gentle reminder.

> **Do not run `vendor/step_away/main.py` directly.** It is the original Step-Away and locks your screen when you
> step away.

## Screenshots

Sample data, not a real day (English interface). The camera picture is a drawn placeholder: real frames are never saved.

| Menu bar popover | Time to walk | Break in progress |
|---|---|---|
| <img src="docs/screenshots/en/popover.png" width="260"> | <img src="docs/screenshots/en/popover-overdue.png" width="260"> | <img src="docs/screenshots/en/popover-break.png" width="260"> |

The card in the screen corner: stand-up reminder, break in progress, too close to the screen.

![Cards](docs/screenshots/en/cards.png)

Menu bar icon states: sitting, almost at the limit, break, time to walk, call, pause, away, problem.

![Menu bar icon](docs/screenshots/en/menubar-icon.png)

| Statistics: day | Statistics: week |
|---|---|
| <img src="docs/screenshots/en/stats-day.png" width="400"> | <img src="docs/screenshots/en/stats-week.png" width="400"> |

| Settings | What the camera sees |
|---|---|
| <img src="docs/screenshots/en/settings.png" width="400"> | <img src="docs/screenshots/en/camera.png" width="400"> |

## Status

- **Works now (alpha):** a menu bar app installed in `/Applications` (an icon with a sitting ring; a click opens a popover with
  a big ring timer, what the program sees, what to do now, a chart of the day and today's numbers; a
  right click gives a plain menu; settings and launch at login) on top of the engine in `sit_reminder.py`, which can also run from the
  terminal. Sitting timer with pause and cumulative breaks, the corner card (growing, with a break idea and progress)
  and a sound at every repeat, how far you sit from the camera, silence during calls, camera restart if it drops. The logic is covered by tests, and the live camera,
  notifications, the card and call detection were checked on one MacBook (M3, macOS 15); `--doctor` checks the same on
  yours.
- **Designed, not implemented yet:** a snooze budget for the card, configurable texts, weekly statistics. Interactive mock:
  [`docs/design/pora-proyti-makety.html`](docs/design/pora-proyti-makety.html) (open in a browser, network needed
  for fonts and the diagram).

## Install

**Easiest: download the release.** Get `TimeToWalk-<version>-macos.zip` from the
[Releases page](https://github.com/SaintD1smas/time-to-walk/releases/latest), unzip it, right-click `Install.command`
and choose *Open* (once: the app is not notarized by Apple, so macOS asks). It downloads Python and MediaPipe (about
1 GB, once), copies the app to `/Applications` and starts it. macOS 13 or newer, Apple Silicon or Intel. Run it again
to update; your settings and statistics stay.

**Or build it from source.** You need **Python 3.10–3.12** (MediaPipe 0.10.21 does not install on 3.13) and a Mac (Apple Silicon or Intel, macOS 13+).

```bash
python3.12 -m venv .venv          # no 3.12? brew install python@3.12
source .venv/bin/activate
pip install -r requirements.txt   # about 0.9 GB: MediaPipe pulls in JAX
./notifier/build.sh --install     # builds "Час пройтись.app" (the file name stays Ukrainian; the menu bar and the app name are
                                  # "Time to Walk"), puts it into /Applications and starts it (needs Xcode or xcode-select --install)
```

**The app.** The app (`Час пройтись.app`, shown as "Time to Walk") lives in `/Applications` and in the menu bar (no Dock icon). The icon is a ring that fills
as you sit, with the minutes next to it. A click opens the popover: the ring with the time, what the program sees
("I see you at the desk · 78 cm"), when it is time to walk an idea and the *I’m going for a walk* button (absences from 5 seconds
count as rest while you walk), a chart of the day (a *Pause* tile: 5 / 15 / 30 min, 1 / 2 h, until the end of the day or a custom time) and today's numbers
(breaks, sitting, longest session). The gear opens *Settings* directly (times, distance to the desk, the card, which screen it
is shown on, language, launch at login, the log, quit); changes apply at once, without a restart, and the sitting timer keeps running. A right click on the icon shows a plain menu. A quiet *Details* link under the day chart (or *Daily stats…* in the menu) opens the statistics window: a day score based on research thresholds (a break about every 30 min, sitting stretches over 30 min, total sitting vs 6 h; the sources are listed in the window; guidance, not medical advice), tips for tomorrow, hourly bars, the score breakdown (tap the score), comparison with yesterday, tips with one-tap fixes (for example a shorter limit), a daily goal of breaks (shown in the popover too), and a week view built from `history.json` (30 days kept; only minute-level numbers, never frames). In the evening (18:00 by default, changeable in settings) a notification brings the day score and the main tip. On the first
launch macOS asks for camera access for the app itself (not for Terminal) and for notifications. The engine (Python and
the 1 GB MediaPipe environment) stays in the project folder: the app starts it and restarts it if it stops. If you
move the folder, run `./notifier/build.sh --install` from the new place. Logs: `~/Library/Logs/Час пройтись/engine.log` (the folder keeps its original name so existing installs keep their data).
`./notifier/build.sh` without `--install` only builds into `notifier/.build/`, which is enough for the card and
notifications when you run the program from the terminal.

The same app draws the card and sends notifications. Why a separate app: on macOS 15 notifications sent through `osascript` come from Script Editor, which macOS cannot ask
for permission, so they are silently never shown (and `osascript` still reports success). The small app has its own
name: the first `python sit_reminder.py --test-notify` shows the standard *Allow notifications?* prompt, and afterwards
"Time to Walk" is listed in *System Settings → Notifications*. Without the app the program falls back to `osascript`
and `--doctor` says so. Or double-click `start.command` to run the program from Terminal.

## Run

```bash
python sit_reminder.py --doctor        # camera, model, face, notifications, microphone
python sit_reminder.py --test-notify   # check that the notification is visible
python sit_reminder.py                 # work: remind after 45 minutes of sitting
python sit_reminder.py --version
python sit_reminder.py --lang uk       # Ukrainian output (default: English; also PORA_LANG=uk)
```

On first run macOS asks for camera access for your terminal. If it does not:
*System Settings → Privacy & Security → Camera*, enable your terminal.

Run `--doctor` first, sitting where you usually sit. It shows whether frames arrive (if the wrong camera starts,
e.g. an iPhone, add `--camera 1`), whether your face is found, how much of the frame width it takes and roughly how
far from the camera you are (and whether that still counts as "at the desk"), whether the notification arrived (if the
system refused it, a window appears), whether the card shows (for 3 seconds in the top-right corner), and whether the
microphone is busy (join a call and run it again: it should say busy).

The terminal shows a status line: `Sitting: 32:10 | reminder in: 12:50 | break: 02:30 of 05:00`. While a face is
seen it ends with the rough distance: `| to camera ~75 cm`.
From the terminal the program runs while the window is open; the menu bar app keeps it running (and can start at login).

## Options

| Flag | Default | What it does |
| --- | --- | --- |
| `--limit MIN` | 45 | how many minutes you may sit in a row |
| `--break-min MIN` | 5 | minutes away from the desk needed for a break |
| `--break-window MIN` | 15 | window in which absences add up to one break; 0: one continuous break needed |
| `--remind-every MIN` | 5 | how often to repeat the reminder while you keep sitting |
| `--after-call MIN` | 2 | how long to stay silent after a call |
| `--no-call-detect` | off | do not stay silent on calls (if the microphone is busy all day) |
| `--camera N` | 0 | camera index |
| `--json`, `--control-stdin` | off | for the menu bar app: events and state as JSON lines, commands `pause [min]`, `resume`, `walk`, `set <key> <value>` (`limit`, `break_min`, `remind_every`, `after_call`, `desk_cm`, `grow_after`, `card`, `screen`, `detect_calls`, `close_cm`, `close_warn`), `calibrate` (measure the usual sitting distance for 10 s and set the close-warning threshold to 3/4 of it), `camview on|off` (stream live frames with face boxes to the *What the camera sees* window; the camera checks every 0.4 s while it is open, the presence verdict keeps its usual pace), `suspend` / `wake` (the host reports screen off, lock or sleep: the engine closes the camera so the indicator goes out; the unobserved time counts as a break unless the stand-up card was up, you were not seen leaving and it lasted under 30 min), `preview` (a sample card), `quit` on stdin |
| `--desk-cm CM` | 130 | farther from the camera than this (estimated from the face size) you do not count as being at the desk |
| `--grow-after MIN` | 10 | the card grows a little (10 %) after this many minutes of being ignored, and again after each further such interval, up to 1.8×; 0: never |
| `--no-card` | off | no card, only notifications |
| `--close-cm`, `--no-close-warn` | 45 | warn with a small blue card when you stay closer than this to the camera (estimated from face size) for 10 s; at most once per 5 min; silent during the stand-up card and calls |
| `--debug` | off | print every camera check; frames are saved to `.debug_frames/` |

Quick demo: `python sit_reminder.py --limit 0.5 --break-min 0.3 --remind-every 0.2` (reminder in 30 seconds).

## How it works

- **You are at the desk** if the camera sees a face closer than `--desk-cm` or you recently touched the keyboard or
  mouse. The camera stays open and looks every 3 seconds (the indicator is on). The verdict uses several recent frames
  to avoid flicker.
- **Sitting timer** counts time at the desk. An absence longer than a minute pauses it; a shorter one (looking down,
  leaning over) does not count as an absence.
- **A break** is counted when absences (each at least a minute) over the last 15 minutes add up to 5 minutes. Leave for
  3 minutes, return, leave for 2 more ten minutes later: break counted, timer reset. One 5-minute break works the same
  way. If the laptop slept, that time counts as an absence.
- **Reminder.** After 45 minutes an orange card (320 pt wide) appears in the top-right corner of every display. It stays
  above your windows, clicks pass through it (so it does not block work, but cannot be dismissed either), it fades when
  the mouse comes close and is not captured by screen recording or sharing. It says what to do (an idea for the break)
  and what the program sees right now: "● I see you at the desk", "○ I can’t see you… checking" (the last camera check found
  no face, updates within ~3 seconds) or "● I see you are working" (keyboard or mouse). The moment the program decides
  you got up the card turns green ("Break in progress") and shows the break progress; if you come back early it turns orange
  again with what you have gained, or says that an absence shorter than a minute does not count. It plays a sound at
  every repeat (every 5 minutes) and gets a bit bigger the longer it is ignored. It disappears by itself when the break
  is counted, and is hidden during calls. If the program hangs, the card closes after 2 minutes. `--no-card` switches
  it off.
- **If the camera drops** (sleep, unplugged) the program retries after 5, 10, 20 seconds up to a minute, and the timer
  keeps going. If the camera never worked, the program exits and says why.
- **If the card cannot be shown** (the notifier app is not built), a macOS notification is used instead, and a window
  if the system refuses even that.

## Calls

While another app holds the microphone the program stays silent, and for 2 more minutes afterwards (so you can write
up the notes). The reminder is not lost: if the limit has passed, it arrives right after the silence. Call time counts
as sitting.

The microphone is detected via CoreAudio (is the default input device running anywhere). It catches Zoom, Google Meet
in a browser, Teams, Slack Huddle and FaceTime. What it misses or gets wrong:

- a listen-only webinar with no microphone and a call on another device are not detected;
- if the microphone is busy all day (voice channel, dictation) you will get no reminders at all: use `--no-call-detect`;
- screen sharing without a call and in-person meetings are not detected: stop the program (Ctrl+C).

This part was written without access to a Mac and is tested only with a fake microphone. Check it on day one: join a
call and run `python sit_reminder.py --doctor`.

## Limitations

- **Distance to the screen.** The far-range face model is used (the original Step-Away short-range one lost a face
  at about 1.5 times a normal sitting distance, the far-range one at about 2.5 times). The distance is estimated from the
  face size (an average face width and a typical camera angle), so it is rough, about ±25%. A face farther than
  `--desk-cm` (130 cm by default) does not count as being at the desk: you are in the room but not sitting. `--doctor`
  shows your share of the frame width, the estimate in centimetres and the margin ("ON THE EDGE" below ×1.25). With a
  MacBook next to an external monitor the camera may see you from the side: run `--doctor` where you really sit.
- **Presence, not sitting.** It sees that you are at the computer but cannot tell sitting from standing: at a standing
  desk in frame it counts you as sitting.
- **Errors go both ways.** A false "not there" (bad or back light, looking down for long) can count a break that did
  not happen. Accuracy was measured on one photo, not on a live camera.
- **Notifications.** Focus mode suppresses the banner silently and the program cannot tell: if there is no banner, check
  Focus and the style under *System Settings → Notifications → Time to Walk*. Without the notifier app
  (`./notifier/build.sh`) notifications go through `osascript` and on macOS 15 are silently not shown.
- **No protection from yourself.** You can stop the program any time (Ctrl+C) and nothing prevents it.
- **Heavy dependencies.** MediaPipe 0.10.21 is tied to Python up to 3.12, uses a deprecating API and pulls in ~0.9 GB.

## Privacy

Everything is computed locally. Frames are never sent anywhere and not saved (except in `--debug` mode). The program has
no networking code. The green camera indicator stays on while it runs.

## Tests

```bash
pip install pytest
python -m pytest tests -q
```

The Ukrainian and English texts have their own tests (`tests/test_l10n.py`); `python tools/check_l10n.py` checks the Swift translations.
Logic and main-loop tests are fast and need no camera. The part with the real detector (`tests/test_detector.py`) is
skipped when mediapipe is not installed; it uses a public-domain NASA photo from `tests/fixtures/`.

## Contributing

Bug reports, translations and pull requests are welcome: see [CONTRIBUTING.md](CONTRIBUTING.md). Security issues: [SECURITY.md](SECURITY.md).

## Credits and licenses

Author: [SaintD1smas](https://github.com/SaintD1smas). The project's own code is under the [MIT License](LICENSE).
`vendor/step_away/`: © Step-Away, MIT license, see `vendor/step_away/LICENSE` and `vendor/step_away/UPSTREAM.md`.
