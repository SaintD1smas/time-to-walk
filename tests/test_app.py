import io
import subprocess
from types import SimpleNamespace

import pytest

import sit_reminder as sr
from sit_reminder import CallGuard, Console, Env, Reminder, SitTracker

MIN = 60
STEP_AWAY = SimpleNamespace(INPUT_ACTIVITY_GRACE_SECONDS=5.0, CHECK_INTERVAL_SECONDS=3.0)


class FakeMonitor:
    def __init__(self, face=True, settled=True, error=None):
        self.face_present = face
        self.vote = SimpleNamespace(settled=settled)
        self.error = error
        self.alive = True
        self.started = self.stopped = False

    def start(self):
        self.started = True

    def stop(self):
        self.stopped = True

    def join(self, timeout=None):
        pass

    def is_alive(self):
        return self.alive


class FakeConsole:
    def __init__(self):
        self.events, self.statuses = [], []

    def event(self, text):
        self.events.append(text)

    def status(self, text):
        self.statuses.append(text)


def make_app(*argv, monitors=None, idle=None, mic=None):
    """Приложение с подменёнными камерой, вводом, микрофоном и уведомлениями."""
    args = sr.parse_args(["--limit", "1", "--break-min", "1", "--remind-every", "1", "--after-call", "0.5", *argv])
    monitors = list(monitors if monitors is not None else [FakeMonitor()])
    made, shown = [], []

    def make_monitor(_args):
        monitor = monitors.pop(0) if len(monitors) > 1 else monitors[0]
        made.append(monitor)
        return monitor

    env = Env(
        notify=lambda title, text, say=False: shown.append((title, text)) or True,
        mic=mic or (lambda: False),
        idle=idle or (lambda: None),
        make_monitor=make_monitor,
        console=FakeConsole(),
    )
    return Reminder(args, STEP_AWAY, env), made, shown


def drive(app, start, end):
    for t in range(start, end):
        app.step(t)
        if app.fatal:
            break


def test_reminder_fires_at_the_limit_and_repeats():
    app, _, shown = make_app()
    drive(app, 0, 200)
    assert len(shown) == 3  # на отметках 60, 120, 180 секунд
    assert shown[0][0] == "Пора пройтись" and "1 мин" in shown[0][1]


def test_no_reminder_if_nobody_is_there():
    app, _, shown = make_app(monitors=[FakeMonitor(face=False)])
    drive(app, 0, 300)
    assert shown == []


def test_typing_counts_as_presence_without_a_face():
    app, _, shown = make_app(monitors=[FakeMonitor(face=False)], idle=lambda: 1.0)
    drive(app, 0, 100)
    assert len(shown) == 1


def test_call_silences_reminders_and_they_return_after_it():
    in_call = {"on": False}
    app, _, shown = make_app(mic=lambda: in_call["on"])
    drive(app, 0, 50)
    in_call["on"] = True
    drive(app, 50, 130)
    assert shown == []  # лимит вышел на 60-й секунде, но идёт звонок
    in_call["on"] = False
    drive(app, 130, 155)
    assert shown == []  # звонок кончился на 130-й секунде, ещё полминуты тишины
    drive(app, 155, 200)
    assert len(shown) == 1 and "2 мин" in shown[0][1]  # время звонка шло в сидение
    events = " ".join(app.console.events)
    assert "Звонок начался" in events and "Звонок закончился" in events and "снова включены" in events


def test_no_call_detect_ignores_the_microphone():
    app, _, shown = make_app("--no-call-detect", mic=lambda: True)
    drive(app, 0, 100)
    assert len(shown) == 1


def test_camera_that_dies_after_working_is_restarted_with_backoff():
    first, second = FakeMonitor(), FakeMonitor()
    app, made, shown = make_app(monitors=[first, second])
    drive(app, 0, 30)
    first.alive = False
    first.error = "кадры перестали приходить"
    drive(app, 30, 80)
    assert app.fatal is None
    assert made == [first, second] and second.started
    assert any("Камера пропала" in e for e in app.console.events)
    assert len(shown) >= 1  # таймер пережил перезапуск камеры


def test_camera_that_never_worked_is_fatal():
    broken = FakeMonitor(settled=False, error="нет доступа к камере")
    app, _, _ = make_app(monitors=[broken])
    drive(app, 0, 2)
    broken.alive = False
    drive(app, 2, 5)
    assert app.fatal and "нет доступа к камере" in app.fatal


def test_run_returns_error_code_and_message_when_the_camera_never_worked():
    args = sr.parse_args([])
    broken = FakeMonitor(settled=False, error="нет доступа к камере")
    broken.alive = False
    console = FakeConsole()
    env = Env(sleep=lambda s: None, idle=lambda: None, mic=lambda: False, console=console,
              make_monitor=lambda a: broken, notify=lambda *a, **k: True)
    assert sr.run(args, STEP_AWAY, env) == 1
    assert any("Остановлено" in e and "нет доступа к камере" in e for e in console.events)


def test_run_stops_cleanly_on_ctrl_c():
    args = sr.parse_args([])
    monitor = FakeMonitor()
    calls = {"n": 0}

    def sleep(_):
        calls["n"] += 1
        if calls["n"] >= 3:
            raise KeyboardInterrupt

    console = FakeConsole()
    env = Env(sleep=sleep, idle=lambda: None, mic=lambda: False, console=console,
              make_monitor=lambda a: monitor, notify=lambda *a, **k: True)
    assert sr.run(args, STEP_AWAY, env) == 0
    assert monitor.stopped
    assert "Итог" in console.events[-1]


def test_camera_outage_is_not_mistaken_for_a_break():
    # Камера пропала, печатать некому: время идёт как раньше, перерыв не набегает.
    first, second = FakeMonitor(), FakeMonitor()
    app, _, _ = make_app("--limit", "60", "--break-min", "5", monitors=[first, second])
    drive(app, 0, 120)
    first.alive = False
    first.error = "сон"
    drive(app, 120, 700)
    assert app.tracker.breaks == 0


def test_camera_index_is_passed_to_the_monitor():
    seen = {}
    step_away = SimpleNamespace(
        INPUT_ACTIVITY_GRACE_SECONDS=5.0, CHECK_INTERVAL_SECONDS=3.0,
        PresenceMonitor=lambda camera_index, debug: seen.update(camera=camera_index, debug=debug) or FakeMonitor(),
        _input_idle_seconds=lambda: None)
    app = Reminder(sr.parse_args(["--camera", "2", "--debug"]), step_away, Env(console=FakeConsole(), mic=lambda: False))
    app.step(0)
    assert seen == {"camera": 2, "debug": True}


def test_call_guard():
    guard = CallGuard(after_s=120)
    assert guard.update(0, False) is False
    assert guard.update(10, True) is True
    assert guard.update(20, False) is True       # звонок только кончился
    assert guard.update(139, False) is True
    assert guard.update(140, False) is False     # прошло 120 секунд
    assert CallGuard(after_s=120, enabled=False).update(0, True) is False


def test_notify_falls_back_to_a_window_when_notifications_are_unavailable(monkeypatch):
    popen_calls = []
    monkeypatch.setattr(sr.sys, "platform", "darwin")
    monkeypatch.setattr(sr.subprocess, "run", lambda cmd, **kw: SimpleNamespace(returncode=1, stderr="not allowed"))
    monkeypatch.setattr(sr.subprocess, "Popen", lambda cmd, **kw: popen_calls.append(cmd))
    assert sr.notify("Заголовок", "Текст") is False
    assert popen_calls and "display alert" in " ".join(popen_calls[0])


def test_notify_passes_text_as_argv_and_returns_true_on_success(monkeypatch):
    calls = []
    monkeypatch.setattr(sr.sys, "platform", "darwin")
    monkeypatch.setattr(sr.subprocess, "run",
                        lambda cmd, **kw: calls.append(cmd) or SimpleNamespace(returncode=0, stderr=""))
    monkeypatch.setattr(sr.subprocess, "Popen", lambda *a, **k: pytest.fail("окно не нужно"))
    assert sr.notify('Ti"tle', 'He said "go"', say=True) is True
    osascript, say = calls
    assert osascript[0] == "osascript" and osascript[-2:] == ['Ti"tle', 'He said "go"']
    assert say[:3] == ["say", "-v", "Milena"]


def test_notify_outside_macos_prints(monkeypatch, capsys):
    monkeypatch.setattr(sr.sys, "platform", "linux")
    monkeypatch.setattr(sr.shutil, "which", lambda name: None)
    assert sr.notify("Заголовок", "Текст") is True
    assert "Заголовок: Текст" in capsys.readouterr().out


def test_mic_is_unknown_outside_macos():
    assert sr.mic_in_use() is None


def test_mic_is_unknown_if_coreaudio_fails(monkeypatch):
    monkeypatch.setattr(sr.sys, "platform", "darwin")

    def boom():
        raise OSError("нет CoreAudio")

    monkeypatch.setattr(sr, "_coreaudio", boom)
    assert sr.mic_in_use() is None


def test_console_prints_no_status_line_when_not_a_terminal():
    stream = io.StringIO()
    console = Console(stream)
    console.status("Сидите: 01:00")
    console.event("Перерыв засчитан")
    out = stream.getvalue()
    assert "Сидите" not in out and "Перерыв засчитан" in out


def test_status_line_variants():
    tracker = SitTracker(45 * MIN, 5 * MIN, 5 * MIN)
    assert "Вас нет за столом" in sr.status_line(tracker, 0)
    for t in range(0, 40 * MIN):
        tracker.update(t, True)
    line = sr.status_line(tracker, 40 * MIN, quiet=True, camera_ok=False)
    assert "Сидите: 40:00" in line and "до напоминания: 05:00" in line
    assert "звонок: молчу" in line and "камера: пауза" in line
    for t in range(40 * MIN, 42 * MIN + 30):
        tracker.update(t, False)
    assert "перерыв: 02:30 из 05:00" in sr.status_line(tracker, 42 * MIN + 30)


def test_status_line_says_when_it_is_time_to_walk():
    tracker = SitTracker(45 * MIN, 5 * MIN, 5 * MIN)
    for t in range(0, 46 * MIN):
        tracker.update(t, True)
    assert "пора пройтись" in sr.status_line(tracker, 46 * MIN)


@pytest.mark.parametrize("seconds,expected",
                         [(0, "00:00"), (65, "01:05"), (3599, "59:59"), (3661, "1:01:01"), (-5, "00:00")])
def test_format_duration(seconds, expected):
    assert sr.format_duration(seconds) == expected


def test_reminder_text():
    assert sr.reminder_text(47 * MIN + 30, 5.0) == "Вы сидите уже 47 мин. Встаньте и пройдитесь минут 5."


def test_cli_defaults_and_flags():
    args = sr.parse_args([])
    assert (args.limit, args.break_min, args.break_window, args.camera, args.after_call, args.no_call_detect) == (45, 5, 15, 0, 2, False)
    args = sr.parse_args(["--camera", "1", "--break-window", "0", "--no-call-detect"])
    assert (args.camera, args.break_window, args.no_call_detect) == (1, 0, True)


def test_cli_rejects_nonsense_values():
    with pytest.raises(SystemExit):
        sr.parse_args(["--limit", "0"])


def test_test_notify_exit_code(monkeypatch, capsys):
    monkeypatch.setattr(sr, "notify", lambda *a, **k: True)
    assert sr.main(["--test-notify"]) == 0
    monkeypatch.setattr(sr, "notify", lambda *a, **k: False)
    assert sr.main(["--test-notify"]) == 1
    assert "показано окно" in capsys.readouterr().out


def test_version_credits_the_author(capsys):
    with pytest.raises(SystemExit) as stop:
        sr.parse_args(["--version"])
    assert stop.value.code == 0
    assert "SaintD1smas" in capsys.readouterr().out
