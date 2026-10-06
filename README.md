# Time to walk (Пора пройтись)

**English** · [Українська](README.uk.md)

Watches through your MacBook camera how long you sit at the desk without a break and, if you overstay,
sends a notification with a sound (and repeats it until you get up). Stays silent during calls.

Author: [SaintD1smas](https://github.com/SaintD1smas)

Presence detection is not written from scratch: it uses [Step-Away](https://github.com/Tarun5v/Step-Away) (MIT),
which provides the camera, face detection via MediaPipe and smoothing over several frames. Its code lives in
`vendor/step_away/` unmodified. Everything else (sitting time, calls, reminders) is in `sit_reminder.py`.
Unlike Step-Away itself, there is no screen locking, full-screen overlays, water tracking or 20-20-20 rule:
only a gentle reminder.

> **Do not run `vendor/step_away/main.py` directly.** It is the original Step-Away and locks your screen when you
> step away.

## Status

- **Works now:** a first version run from the terminal (`sit_reminder.py`). Sitting timer with pause and cumulative
  breaks, banner with sound and repeats, silence during calls, camera restart if it drops. The logic is covered by
  tests, but **it has not been run on a real MacBook yet**: live camera, notification display and call detection
  need to be checked on your machine (see `--doctor`).
- **Designed, not implemented yet:** a menu bar app with an icon and popover, a corner card that cannot be dismissed
  (snooze budget), a Ukrainian interface with configurable thresholds and texts. Interactive mock:
  [`docs/design/pora-proyti-makety.html`](docs/design/pora-proyti-makety.html) (open in a browser, network needed
  for fonts and the diagram).

## Install

You need **Python 3.10–3.12** (MediaPipe 0.10.21 does not install on 3.13) and a Mac (Apple Silicon or Intel, macOS 12+).

```bash
python3.12 -m venv .venv          # no 3.12? brew install python@3.12
source .venv/bin/activate
pip install -r requirements.txt   # about 0.9 GB: MediaPipe pulls in JAX
```

## Run

```bash
python sit_reminder.py --doctor        # camera, model, face, notifications, microphone
python sit_reminder.py --test-notify   # check that the notification is visible
python sit_reminder.py                 # work: remind after 45 minutes of sitting
python sit_reminder.py --version
```

On first run macOS asks for camera access for your terminal. If it does not:
*System Settings → Privacy & Security → Camera*, enable your terminal.

Run `--doctor` first, sitting where you usually sit. It shows whether frames arrive (if the wrong camera starts,
e.g. an iPhone, add `--camera 1`), whether your face is found and how much of the frame width it takes, whether
the notification arrived (if the system refused it, a window appears), and whether the microphone is busy (join a
call and run it again: it should say busy).

The terminal shows a status line: `Сидите: 32:10 | до напоминания: 12:50 | перерыв: 02:30 из 05:00`.
The program runs while the terminal window is open. There is no autostart yet.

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
| `--say` | off | also speak the reminder (macOS, Milena voice) |
| `--debug` | off | print every camera check; frames are saved to `.debug_frames/` |

Quick demo: `python sit_reminder.py --limit 0.5 --break-min 0.3 --remind-every 0.2` (reminder in 30 seconds).

## How it works

- **You are at the desk** if the camera sees a face or you recently touched the keyboard or mouse. The camera stays
  open and looks every 3 seconds (the indicator is on). The verdict uses several recent frames to avoid flicker.
- **Sitting timer** counts time at the desk. An absence longer than a minute pauses it; a shorter one (looking down,
  leaning over) does not count as an absence.
- **A break** is counted when absences (each at least a minute) over the last 15 minutes add up to 5 minutes. Leave for
  3 minutes, return, leave for 2 more ten minutes later: break counted, timer reset. One 5-minute break works the same
  way. If the laptop slept, that time counts as an absence.
- **Reminder** comes after 45 minutes and repeats every 5 while you are at the desk. It does not bother you while you walk.
- **If the camera drops** (sleep, unplugged) the program retries after 5, 10, 20 seconds up to a minute, and the timer
  keeps going. If the camera never worked, the program exits and says why.
- **If the system refuses the notification**, a window with the same text appears.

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

- **Distance to the screen.** A short-range detector is used. `--doctor` shows what share of the frame width the face
  box takes. From about 17% you have a comfortable margin, at 15-16% you are at the edge (you get an "НА ГРАНИЦЕ"
  warning), and smaller faces are not detected. Roughly, the edge is about a meter from the screen: lean back further and
  the program decides you left. Sit closer or touch the keyboard more often.
- **Presence, not sitting.** It sees that you are at the computer but cannot tell sitting from standing: at a standing
  desk in frame it counts you as sitting.
- **Errors go both ways.** A false "not there" (bad or back light, looking down for long) can count a break that did
  not happen. Accuracy was measured on one photo, not on a live camera.
- **Notifications.** Focus mode suppresses the banner silently and the program cannot tell. If there is no banner, check
  *System Settings → Notifications* for Script Editor.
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

Logic and main-loop tests are fast and need no camera. The part with the real detector (`tests/test_detector.py`) is
skipped when mediapipe is not installed; it uses a public-domain NASA photo from `tests/fixtures/`.

## Credits and licenses

Author: [SaintD1smas](https://github.com/SaintD1smas). No license has been chosen for the project's own code yet.
`vendor/step_away/`: © Step-Away, MIT license, see `vendor/step_away/LICENSE` and `vendor/step_away/UPSTREAM.md`.
