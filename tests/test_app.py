import base64
import io
import json
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

import sit_reminder as sr
from sit_reminder import CallGuard, Console, Env, Reminder, SitTracker

MIN = 60
STEP_AWAY = SimpleNamespace(INPUT_ACTIVITY_GRACE_SECONDS=5.0, CHECK_INTERVAL_SECONDS=3.0)


class FakeMonitor:
    def __init__(self, face=True, settled=True, error=None):
        self.face_present = face
        self.latest_frame, self.last_boxes, self.checks = None, [], 0  # последний кадр, где в нём лица (в пикселях) и сколько было проверок
        self.face_share = 0.0  # доля кадра, которую занимает лицо (по ней считается расстояние); 0: неизвестно
        self.seen_override = None  # None: последняя проверка камеры совпадает со сглаженным вердиктом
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

    @property
    def seen_now(self):
        return self.face_present if self.seen_override is None else self.seen_override


class FakeConsole:
    def __init__(self):
        self.events, self.statuses = [], []

    def event(self, text):
        self.events.append(text)

    def frame(self, payload):
        self.frames = getattr(self, "frames", []) + [payload]

    def status(self, text, state=None):
        self.statuses.append(text)
        self.states = getattr(self, "states", []) + [state]


class FakeCard:
    """Карточка поверх окон: запоминает, что ей велели показать (fail=True: показать не получается)."""

    def __init__(self, fail=False):
        self.calls, self.is_open, self.fail = [], False, fail

    def show(self, title, body, status="", progress=None, idea="", scale=1.0, chime=False, mode="alert"):
        self.calls.append({"op": "show", "title": title, "body": body, "status": status, "progress": progress,
                           "idea": idea, "scale": scale, "chime": chime, "mode": mode})
        self.is_open = not self.fail
        return not self.fail

    def finish(self, title, body):
        self.calls.append({"op": "finish", "title": title, "body": body})
        self.is_open = False

    def close(self):
        self.calls.append({"op": "close"})
        self.is_open = False

    def shows(self):
        return [call for call in self.calls if call["op"] == "show"]

    def ops(self):
        return [call["op"] for call in self.calls]


def make_app(*argv, monitors=None, idle=None, mic=None, card=None, commands=None, near=None, screen_off=None,
             session_file=None, clock=None):
    """Приложение с подменёнными камерой, вводом, микрофоном, уведомлениями и карточкой."""
    args = sr.parse_args(["--limit", "1", "--break-min", "1", "--remind-every", "1", "--after-call", "0.5", *argv])
    monitors = list(monitors if monitors is not None else [FakeMonitor()])
    made, shown = [], []

    def make_monitor(_args):
        monitor = monitors.pop(0) if len(monitors) > 1 else monitors[0]
        made.append(monitor)
        return monitor

    env = Env(
        notify=lambda title, text: shown.append((title, text)) or True,
        mic=mic or (lambda: False),
        idle=idle or (lambda: None),
        make_monitor=make_monitor,
        console=FakeConsole(),
        card=card,
        commands=commands,
        near=near if near is not None else FakeCard(),
        encode=lambda frame: (b"JPEGDATA", 640, 480),
        screen_off=screen_off or (lambda: False),
        session_file=session_file,
        **({"clock": clock} if clock else {}),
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
    assert shown[0][0] == "Час пройтись" and "1 хвилин" in shown[0][1]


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
    assert len(shown) == 1 and "2 хвилин" in shown[0][1]  # время звонка шло в сидение
    events = " ".join(app.console.events)
    assert "Дзвінок розпочався" in events and "Дзвінок закінчився" in events and "знову ввімкнено" in events


def test_no_call_detect_ignores_the_microphone():
    app, _, shown = make_app("--no-call-detect", mic=lambda: True)
    drive(app, 0, 100)
    assert len(shown) == 1


def test_card_hangs_from_the_first_reminder_until_a_break_is_counted():
    # Баннер легко смахнуть и не заметить; карточка без кнопки закрытия висит, пока перерыв не засчитан.
    monitor, card = FakeMonitor(), FakeCard()
    app, _, _ = make_app("--break-min", "2", monitors=[monitor], card=card)
    drive(app, 0, 50)
    assert card.calls == []                                    # лимит ещё не вышел
    drive(app, 50, 130)
    assert card.is_open                                        # лимит вышел на 60-й секунде
    last = card.shows()[-1]
    assert last["mode"] == "alert" and last["title"] == "Час пройтись" and "хвилин" in last["body"]
    assert last["progress"] is None and "Бачу вас" in last["status"]   # программа говорит, что видит вас
    monitor.face_present = False                               # встали и ушли
    drive(app, 130, 200)
    last = card.shows()[-1]
    assert card.is_open and last["mode"] == "walk"             # перерыв идёт, карточка зелёная
    assert last["progress"] == pytest.approx(0.58, abs=0.1)    # прошло ~70 с из 120
    drive(app, 200, 300)
    assert card.ops().count("finish") == 1 and not card.is_open
    assert any("Перерву зараховано" in event for event in app.console.events)


def test_card_turns_green_as_soon_as_the_program_decides_you_left():
    # Не дожидаясь минуты отсутствия: человек сразу видит, что программа заметила, как он встал.
    monitor, card = FakeMonitor(), FakeCard()
    app, _, _ = make_app("--break-min", "2", monitors=[monitor], card=card)
    drive(app, 0, 100)
    assert card.shows()[-1]["mode"] == "alert"
    monitor.face_present = False
    drive(app, 100, 110)
    last = card.shows()[-1]
    assert last["mode"] == "walk" and last["title"] == "Перерва йде"
    assert "Вас немає за столом" in last["status"] and last["progress"] > 0
    assert last["scale"] == 1.0 and last["idea"] == ""         # зелёная карточка спокойная: без роста и подсказок


def test_card_says_what_the_program_sees_right_now():
    monitor, card, idle = FakeMonitor(), FakeCard(), {"seconds": None}
    app, _, _ = make_app(monitors=[monitor], card=card, idle=lambda: idle["seconds"])
    drive(app, 0, 70)
    assert "Бачу вас за столом" in card.shows()[-1]["status"]
    monitor.seen_override = False                              # последняя проверка камеры лица не нашла, вердикт ещё «на месте»
    drive(app, 70, 72)
    assert "Не бачу вас" in card.shows()[-1]["status"]
    idle["seconds"] = 1.0                                      # но вы печатаете
    drive(app, 72, 74)
    assert "працюєте" in card.shows()[-1]["status"]


def test_card_turns_orange_again_if_you_come_back_before_the_break_is_counted():
    monitor, card = FakeMonitor(), FakeCard()
    app, _, _ = make_app("--break-min", "2", monitors=[monitor], card=card)
    drive(app, 0, 100)
    monitor.face_present = False
    drive(app, 100, 175)                                       # отсутствовали 75 с: это уже засчитано как отдых
    monitor.face_present = True
    drive(app, 175, 185)
    last = card.shows()[-1]
    assert last["mode"] == "alert" and "Ви повернулися" in last["body"]
    assert "1:15 із 2:00" in last["body"] and last["progress"] == pytest.approx(0.63, abs=0.1)


def test_card_explains_why_a_short_absence_did_not_count():
    monitor, card = FakeMonitor(), FakeCard()
    app, _, _ = make_app("--break-min", "2", monitors=[monitor], card=card)
    drive(app, 0, 100)
    monitor.face_present = False
    drive(app, 100, 130)                                       # встали на полминуты: короче минуты не считается
    monitor.face_present = True
    drive(app, 130, 135)
    last = card.shows()[-1]
    assert last["mode"] == "alert" and "не рахується" in last["body"]
    drive(app, 135, 160)
    assert "не рахується" not in card.shows()[-1]["body"]      # пояснение показывается недолго


def test_card_stays_if_you_come_back_before_the_break_is_counted():
    monitor, card = FakeMonitor(), FakeCard()
    app, _, _ = make_app("--break-min", "2", monitors=[monitor], card=card)
    drive(app, 0, 100)
    monitor.face_present = False
    drive(app, 100, 190)                                       # отошли на 90 секунд из 120
    monitor.face_present = True
    drive(app, 190, 260)
    assert card.is_open and "finish" not in card.ops()


def test_card_replaces_the_banner_and_carries_the_sound():
    # Два сигнала сразу (баннер и карточка) это шум: пока карточка работает, баннера нет, а звук играет карточка.
    card = FakeCard()
    app, _, shown = make_app(card=card)
    drive(app, 0, 200)
    assert shown == []
    chimes = [call["chime"] for call in card.shows()]
    assert chimes.count(True) == 3                             # на отметках 60, 120, 180 секунд
    assert card.shows()[0]["chime"] is True                    # звук на самом первом показе
    assert any("Ви сидите вже" in event for event in app.console.events)


def test_banner_comes_back_if_the_card_cannot_be_shown():
    card = FakeCard(fail=True)
    app, _, shown = make_app(card=card)
    drive(app, 0, 100)
    assert len(shown) == 1                                     # напоминание не должно пропасть молча


def test_card_grows_while_it_is_ignored():
    # Игнорировать крупную карточку труднее: через каждые --grow-after минут она растёт.
    card = FakeCard()
    app, _, _ = make_app("--grow-after", "2", card=card)
    drive(app, 0, 100)
    assert {call["scale"] for call in card.shows()} == {1.0}
    drive(app, 100, 200)                                       # прошло больше 2 минут после первого напоминания
    assert card.shows()[-1]["scale"] == 1.1
    drive(app, 200, 330)
    assert card.shows()[-1]["scale"] == 1.2                    # каждая ступень чуть больше предыдущей
    drive(app, 330, 3000)
    assert card.shows()[-1]["scale"] == 1.8                    # дальше не растёт


def test_card_does_not_grow_if_told_not_to():
    card = FakeCard()
    app, _, _ = make_app("--grow-after", "0", card=card)
    drive(app, 0, 900)
    assert {call["scale"] for call in card.shows()} == {1.0}


def test_card_suggests_something_to_do_and_changes_the_idea_with_each_reminder():
    card = FakeCard()
    app, _, _ = make_app(card=card)
    drive(app, 0, 200)
    ideas = [call["idea"] for call in card.shows()]
    assert all(ideas)                                          # идея есть всегда
    assert len(set(ideas)) == 3                                # напоминания на 60, 120, 180 с: три разные идеи
    assert ideas == sorted(ideas, key=ideas.index)             # и внутри одного напоминания она не мигает


def test_card_is_hidden_during_a_call_and_comes_back_after_it():
    in_call, card = {"on": False}, FakeCard()
    app, _, _ = make_app(mic=lambda: in_call["on"], card=card)
    drive(app, 0, 100)
    assert card.is_open
    in_call["on"] = True
    drive(app, 100, 130)
    assert not card.is_open and "close" in card.ops()          # на звонке на экране нет ничего
    shows = len(card.shows())
    in_call["on"] = False
    drive(app, 130, 150)                                       # после звонка ещё 30 с тишины
    assert len(card.shows()) == shows
    drive(app, 150, 200)
    assert card.is_open and len(card.shows()) > shows          # тишина кончилась: карточка вернулась


def test_no_card_flag_keeps_the_card_away():
    card = FakeCard()
    app, _, shown = make_app("--no-card", card=card)
    drive(app, 0, 200)
    assert shown and card.calls == []


def test_closing_the_program_closes_the_card():
    card = FakeCard()
    app, _, _ = make_app(card=card)
    drive(app, 0, 100)
    app.close()
    assert not card.is_open and card.ops()[-1] == "close"


def test_without_the_notifier_app_there_is_no_card():
    env = Env(console=FakeConsole(), mic=lambda: False, idle=lambda: None, make_monitor=lambda a: FakeMonitor(),
              notify=lambda *a, **k: True)
    app = Reminder(sr.parse_args(["--limit", "1"]), STEP_AWAY, env)
    assert app.card is None
    drive(app, 0, 100)


def test_camera_that_dies_after_working_is_restarted_with_backoff():
    first, second = FakeMonitor(), FakeMonitor()
    app, made, shown = make_app(monitors=[first, second])
    drive(app, 0, 30)
    first.alive = False
    first.error = "кадры перестали приходить"
    drive(app, 30, 80)
    assert app.fatal is None
    assert made == [first, second] and second.started
    assert any("Камера зникла" in e for e in app.console.events)
    assert len(shown) >= 1  # таймер пережил перезапуск камеры


def test_camera_that_never_worked_is_fatal():
    broken = FakeMonitor(settled=False, error="нет доступа к камере")
    app, _, _ = make_app(monitors=[broken])
    drive(app, 0, 2)
    broken.alive = False
    drive(app, 2, 5)
    assert app.fatal and "нет доступа к камере" in app.fatal


def test_fatal_camera_error_tells_what_to_do_about_the_permission():
    # Первый запуск: macOS спрашивает про камеру, но OpenCV в этот раз всё равно сообщает лишь «не открылась».
    broken = FakeMonitor(settled=False, error="Could not open camera 0. Make sure it exists.")
    app, _, _ = make_app(monitors=[broken])
    drive(app, 0, 2)
    broken.alive = False
    drive(app, 2, 5)
    assert "Конфіденційність" in app.fatal and "запустіть знову" in app.fatal and "--camera 1" in app.fatal
    assert ".." not in app.fatal


def test_opening_the_camera_is_quiet_on_stderr():
    # AVFoundation пишет в stderr предупреждение про Continuity Camera (iPhone рядом) прямо поверх строки статуса.
    calls = []

    class FakeQuiet:
        def __enter__(self):
            calls.append("тишина включена")
            return self

        def __exit__(self, *exc):
            calls.append("тишина выключена")
            return False

    module = SimpleNamespace(QuietStderr=FakeQuiet, open_camera=lambda index: calls.append(("открыть", index)) or "камера")
    sr._silence_camera_open(module)
    assert module.open_camera(2) == "камера"
    assert calls == ["тишина включена", ("открыть", 2), "тишина выключена"]


def test_run_returns_error_code_and_message_when_the_camera_never_worked():
    args = sr.parse_args([])
    broken = FakeMonitor(settled=False, error="нет доступа к камере")
    broken.alive = False
    console = FakeConsole()
    env = Env(sleep=lambda s: None, idle=lambda: None, mic=lambda: False, console=console,
              make_monitor=lambda a: broken, notify=lambda *a, **k: True)
    assert sr.run(args, STEP_AWAY, env) == 1
    assert any("Зупинено" in e and "нет доступа к камере" in e for e in console.events)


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
    assert "Підсумок" in console.events[-1]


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
        PresenceMonitor=lambda camera_index, debug, desk_share: seen.update(camera=camera_index, debug=debug, desk=desk_share) or FakeMonitor(),
        _input_idle_seconds=lambda: None)
    app = Reminder(sr.parse_args(["--camera", "2", "--debug"]), step_away, Env(console=FakeConsole(), mic=lambda: False))
    app.step(0)
    assert seen["camera"] == 2 and seen["debug"] is True
    assert seen["desk"] == pytest.approx(sr.share_for_distance(130))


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
    assert sr.notify('Ti"tle', 'He said "go"') is True
    (osascript,) = calls
    assert osascript[0] == "osascript" and osascript[-2:] == ['Ti"tle', 'He said "go"']


class FakeProcess:
    """Процесс карточки: stdin принимает строки, пока процесс жив."""

    def __init__(self):
        self.lines, self.alive, self.broken, self.stdin_closed, self.killed = [], True, False, False, False
        self.hangs = False
        self.stdin = self

    def write(self, data):
        if not self.alive or self.broken:
            raise BrokenPipeError
        self.lines.append(data)

    def flush(self):
        pass

    def close(self):
        self.stdin_closed = True

    def poll(self):
        return None if self.alive else 0

    def wait(self, timeout=None):
        if self.hangs:
            raise subprocess.TimeoutExpired("card", timeout)
        self.alive = False

    def kill(self):
        self.killed, self.alive = True, False


def make_card_window():
    processes = []
    return sr.CardWindow(spawn=lambda: processes.append(FakeProcess()) or processes[-1]), processes


def test_card_window_sends_state_as_json_lines():
    card, processes = make_card_window()
    assert card.show("Час пройтись", "Ви сидите вже 47 хвилин.", "● Бачу вас за столом", 0.2, "Ідея", 1.3, True, "walk") is True
    card.show("Час пройтись", "Ви сидите вже 48 хвилин.")
    assert len(processes) == 1                                 # один процесс на всё время показа
    lines = processes[0].lines
    assert json.loads(lines[0]) == {"title": "Час пройтись", "body": "Ви сидите вже 47 хвилин.", "idea": "Ідея",
                                    "status": "● Бачу вас за столом", "progress": 0.2, "scale": 1.3,
                                    "chime": True, "mode": "walk"}
    second = json.loads(lines[1])
    assert lines[0].endswith(b"\n") and second["progress"] is None and second["chime"] is False and second["scale"] == 1.0 and second["mode"] == "alert"


def test_card_window_restarts_after_the_process_dies():
    card, processes = make_card_window()
    card.show("Пора пройтись", "текст")
    processes[0].alive = False
    card.show("Пора пройтись", "текст")
    assert len(processes) == 2 and len(processes[1].lines) == 1


def test_card_window_survives_a_broken_pipe():
    card, processes = make_card_window()
    card.show("Пора пройтись", "текст")
    processes[0].broken = True
    assert card.show("Пора пройтись", "текст") is False        # не падает: напоминание важнее карточки
    assert not card.is_open


def test_card_window_finish_shows_done_and_lets_it_go():
    card, processes = make_card_window()
    card.show("Пора пройтись", "текст")
    card.finish("Перерву зараховано", "Таймер сидіння скинуто.")
    last = json.loads(processes[0].lines[-1])
    assert last["mode"] == "done" and last["title"] == "Перерву зараховано"
    assert not card.is_open and not processes[0].stdin_closed  # закроется сама через пару секунд


def test_card_window_finish_does_nothing_when_no_card_is_shown():
    card, processes = make_card_window()
    card.finish("Перерву зараховано", "Таймер сидіння скинуто.")
    assert processes == []


def test_card_window_close_ends_the_stream_and_kills_a_stuck_process():
    card, processes = make_card_window()
    card.show("Пора пройтись", "текст")
    card.close()
    assert processes[0].stdin_closed and not processes[0].killed and not card.is_open
    card.show("Пора пройтись", "текст")
    processes[1].hangs = True
    card.close()
    assert processes[1].killed


def test_card_window_starts_the_card_on_the_chosen_screen(monkeypatch):
    # Два дисплея: одна карточка на одном экране. cursor: где курсор (и переходит за вами), main: основной.
    commands = []
    monkeypatch.setattr(sr.subprocess, "Popen", lambda command, **kwargs: commands.append(command) or FakeProcess())
    for choice in ("cursor", "main"):
        sr.CardWindow(screen=choice).show("Час пройтись", "текст")
        assert commands[-1][1:] == ["--card", "--screen", choice]
    sr.CardWindow().show("Час пройтись", "текст")
    assert commands[-1][-1] == "cursor"                        # по умолчанию карточка идёт за курсором


def test_reminder_makes_the_card_for_the_chosen_screen(monkeypatch):
    seen = {}

    class FakeWindow:
        @staticmethod
        def available():
            return True

        def __init__(self, screen="cursor"):
            seen["screen"] = screen

    monkeypatch.setattr(sr, "CardWindow", FakeWindow)
    env = Env(console=FakeConsole(), mic=lambda: False, idle=lambda: None, make_monitor=lambda a: FakeMonitor(),
              notify=lambda *a, **k: True)
    Reminder(sr.parse_args(["--screen", "main"]), STEP_AWAY, env)
    assert seen["screen"] == "main"


def test_card_is_available_only_when_the_notifier_is_built(tmp_path, monkeypatch):
    bundle = tmp_path / "Пора пройтись.app"
    monkeypatch.setattr(sr, "NOTIFIER_APP", bundle)
    monkeypatch.setattr(sr.sys, "platform", "darwin")
    assert sr.CardWindow.available() is False
    binary = bundle / "Contents" / "MacOS" / "pora-notifier"
    binary.parent.mkdir(parents=True)
    binary.write_text("")
    assert sr.CardWindow.available() is True


@pytest.fixture
def notifier_app(tmp_path, monkeypatch):
    """Приложение-уведомитель «собрано» (для проверок хватает пустой папки), платформа macOS."""
    bundle = tmp_path / "Пора пройтись.app"
    bundle.mkdir()
    monkeypatch.setattr(sr, "NOTIFIER_APP", bundle)
    monkeypatch.setattr(sr.sys, "platform", "darwin")
    return bundle


def fake_notifier(monkeypatch, answer, commands, windows):
    """open запускает приложение, а то отвечает строкой в файл --result (answer=None: молчит); osascript-окна копятся в windows."""
    def run(command, **kwargs):
        commands.append((command, kwargs))
        if answer is not None and command[0] == "open":
            Path(command[command.index("--result") + 1]).write_text(answer, encoding="utf-8")
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    monkeypatch.setattr(sr.subprocess, "run", run)
    monkeypatch.setattr(sr.subprocess, "Popen", lambda command, **kwargs: windows.append(command))


def test_notify_goes_through_the_app_when_it_is_built(notifier_app, monkeypatch):
    # На macOS 15 osascript шлёт от имени Script Editor, которого нельзя спросить про разрешение: уведомления молча не показываются.
    commands, windows = [], []
    fake_notifier(monkeypatch, "delivered", commands, windows)
    assert sr.notify("Заголовок", "Текст") is True
    command, _ = commands[0]
    assert command[:5] == ["open", "-W", "-g", "-j", "-n"] and str(notifier_app) in command
    assert command[command.index("--title") + 1] == "Заголовок"
    assert command[command.index("--body") + 1] == "Текст"
    assert "--prompt" not in command  # посреди работы разрешение не спрашиваем
    assert windows == []


@pytest.mark.parametrize("answer", ["not-determined", "denied", "no-banner", "timeout", "error: сбой", None])
def test_notify_shows_a_window_when_the_app_could_not_show_it(notifier_app, monkeypatch, answer):
    commands, windows = [], []
    fake_notifier(monkeypatch, answer, commands, windows)
    assert sr.notify("Заголовок", "Текст") is False
    assert windows and "display alert" in " ".join(windows[0])


def test_notify_asks_for_the_permission_only_when_told_to(notifier_app, monkeypatch):
    commands, windows = [], []
    fake_notifier(monkeypatch, "delivered", commands, windows)
    assert sr.notify_outcome("Заголовок", "Текст", prompt=True) == "delivered"
    assert "--prompt" in commands[0][0]
    assert commands[0][1]["timeout"] > 60  # человеку нужно время нажать «Разрешить»


def test_notify_survives_an_app_that_hangs(notifier_app, monkeypatch):
    windows = []

    def hang(command, **kwargs):
        raise subprocess.TimeoutExpired(command, kwargs.get("timeout"))

    monkeypatch.setattr(sr.subprocess, "run", hang)
    monkeypatch.setattr(sr.subprocess, "Popen", lambda command, **kwargs: windows.append(command))
    assert sr.notify_outcome("Заголовок", "Текст") == "timeout"
    assert windows


def test_notify_outside_macos_prints(monkeypatch, capsys):
    monkeypatch.setattr(sr.sys, "platform", "linux")
    monkeypatch.setattr(sr.shutil, "which", lambda name: None)
    assert sr.notify("Заголовок", "Текст") is True
    assert "Заголовок: Текст" in capsys.readouterr().out


def test_mic_is_unknown_outside_macos(monkeypatch):
    monkeypatch.setattr(sr.sys, "platform", "linux")
    assert sr.mic_in_use() is None


def test_mic_is_unknown_if_coreaudio_fails(monkeypatch):
    monkeypatch.setattr(sr.sys, "platform", "darwin")

    def boom():
        raise OSError("нет CoreAudio")

    monkeypatch.setattr(sr, "_coreaudio", boom)
    assert sr.mic_in_use() is None


HANDY = "/Applications/Handy.app/Contents/MacOS/handy"
ZOOM = "/Applications/zoom.us.app/Contents/MacOS/zoom.us"


def test_dictation_in_handy_is_not_a_call(monkeypatch):
    monkeypatch.setattr(sr.sys, "platform", "darwin")
    monkeypatch.setattr(sr, "input_processes", lambda: [HANDY])
    assert sr.mic_in_use() is False


def test_a_real_call_still_counts_even_if_handy_is_listening_too(monkeypatch):
    monkeypatch.setattr(sr.sys, "platform", "darwin")
    monkeypatch.setattr(sr, "input_processes", lambda: [HANDY, ZOOM])
    assert sr.mic_in_use() is True


def test_nobody_listening_is_not_a_call(monkeypatch):
    monkeypatch.setattr(sr.sys, "platform", "darwin")
    monkeypatch.setattr(sr, "input_processes", lambda: [])
    assert sr.mic_in_use() is False


def test_without_per_process_info_the_old_device_level_answer_is_used(monkeypatch):
    monkeypatch.setattr(sr.sys, "platform", "darwin")
    monkeypatch.setattr(sr, "input_processes", lambda: None)
    monkeypatch.setattr(sr, "_device_in_use", lambda: True)
    assert sr.mic_in_use() is True


def test_ignored_apps_can_be_extended_from_the_command_line():
    args = sr.parse_args(["--ignore-mic-app", "Wispr Flow", "--ignore-mic-app", "SuperWhisper"])
    assert sr.ignored_mic_apps(args) == (*sr.MIC_IGNORED_APPS, "Wispr Flow", "SuperWhisper")
    assert sr.ignored_mic_apps(sr.parse_args([])) == sr.MIC_IGNORED_APPS


def test_a_custom_ignored_app_is_matched_by_its_bundle_folder(monkeypatch):
    monkeypatch.setattr(sr.sys, "platform", "darwin")
    flow = "/Applications/Wispr Flow.app/Contents/MacOS/Wispr Flow"
    monkeypatch.setattr(sr, "input_processes", lambda: [flow])
    assert sr.mic_in_use() is True                             # по умолчанию игнорируется только Handy
    assert sr.mic_in_use(("Handy", "Wispr Flow")) is False


def test_console_prints_no_status_line_when_not_a_terminal():
    stream = io.StringIO()
    console = Console(stream)
    console.status("Сидите: 01:00")
    console.event("Перерыв засчитан")
    out = stream.getvalue()
    assert "Сидите" not in out and "Перерыв засчитан" in out


class FakeTTY(io.StringIO):
    def isatty(self):
        return True


def test_console_status_fits_the_terminal_width(monkeypatch):
    # Строка шире окна переносится, и \r возвращает курсор не в её начало: статус «стекал» бы вниз по строке в секунду.
    monkeypatch.setattr(sr.shutil, "get_terminal_size", lambda fallback=(80, 24): SimpleNamespace(columns=80, lines=24))
    stream = FakeTTY()
    console = Console(stream)
    console.status("Сидите: 32:10 | до напоминания: 12:50 | перерыв: 02:30 из 05:00 | звонок: молчу | камера: пауза")
    console.event("Перерыв засчитан")
    assert all(len(chunk.split("\n")[0]) < 80 for chunk in stream.getvalue().split("\r"))


def test_status_line_variants():
    tracker = SitTracker(45 * MIN, 5 * MIN, 5 * MIN)
    assert "Вас немає за столом" in sr.status_line(tracker, 0)
    for t in range(0, 40 * MIN):
        tracker.update(t, True)
    line = sr.status_line(tracker, 40 * MIN, quiet=True, camera_ok=False)
    assert "Сидите: 40:00" in line and "до нагадування: 05:00" in line
    assert "дзвінок: мовчу" in line and "камера: пауза" in line
    for t in range(40 * MIN, 42 * MIN + 30):
        tracker.update(t, False)
    assert "перерва: 02:30 із 05:00" in sr.status_line(tracker, 42 * MIN + 30)


def test_status_line_shows_the_distance_when_a_face_is_seen():
    tracker = SitTracker(45 * MIN, 5 * MIN, 5 * MIN)
    for t in range(0, 10 * MIN):
        tracker.update(t, True)
    assert "до камери ~75 см" in sr.status_line(tracker, 10 * MIN, distance_cm=74.6)
    assert "до камери" not in sr.status_line(tracker, 10 * MIN)


def test_distance_estimate_matches_a_hand_calculation():
    # Лицо 14 см; кадр камеры 63° по горизонтали: ширина кадра на расстоянии d равна 2*d*tan(31.5°) = 1.2256*d.
    assert sr.distance_cm(0.16) == pytest.approx(14 / (0.16 * 1.2256), abs=0.3)
    assert sr.distance_cm(0.08) == pytest.approx(2 * sr.distance_cm(0.16))      # вдвое меньше лицо: вдвое дальше
    assert sr.share_for_distance(sr.distance_cm(0.12)) == pytest.approx(0.12)
    assert sr.share_for_distance(130) == pytest.approx(0.0879, abs=0.001)


def test_cli_distance_and_card_options():
    args = sr.parse_args([])
    assert (args.desk_cm, args.grow_after, args.no_card, args.screen) == (130, 10, False, "cursor")
    args = sr.parse_args(["--desk-cm", "90", "--grow-after", "0", "--no-card", "--screen", "main"])
    assert (args.desk_cm, args.grow_after, args.no_card, args.screen) == (90, 0, True, "main")
    for bad in (["--desk-cm", "0"], ["--grow-after", "-1"], ["--screen", "both"]):
        with pytest.raises(SystemExit):
            sr.parse_args(bad)


def test_status_line_says_when_it_is_time_to_walk():
    tracker = SitTracker(45 * MIN, 5 * MIN, 5 * MIN)
    for t in range(0, 46 * MIN):
        tracker.update(t, True)
    assert "час пройтися" in sr.status_line(tracker, 46 * MIN)


@pytest.mark.parametrize("seconds,expected",
                         [(0, "00:00"), (65, "01:05"), (3599, "59:59"), (3661, "1:01:01"), (-5, "00:00")])
def test_format_duration(seconds, expected):
    assert sr.format_duration(seconds) == expected


def test_reminder_text():
    assert sr.reminder_text(47 * MIN + 30, 5.0) == "Ви сидите вже 47 хвилин. Встаньте й пройдіться 5 хвилин."


@pytest.mark.parametrize("seconds,expected", [
    (0, "0 секунд"), (1, "1 секунду"), (2, "2 секунди"), (18, "18 секунд"), (21, "21 секунду"), (59, "59 секунд"),
    (60, "1 хвилину"), (120, "2 хвилини"), (300, "5 хвилин"), (11 * 60, "11 хвилин"), (12 * 60, "12 хвилин"),
    (21 * 60, "21 хвилину"), (22 * 60, "22 хвилини"), (111 * 60, "1 годину 51 хвилину"),
    (150, "2 хвилини 30 секунд"),            # короткие промежутки с секундами: так читаются демо-пороги
    (47 * 60 + 30, "47 хвилин"),             # длинные округляются вниз до минуты
    (3600, "1 годину"), (3600 + 5 * 60, "1 годину 5 хвилин"), (2 * 3600 + 60, "2 години 1 хвилину"), (5 * 3600, "5 годин"),
    (-5, "0 секунд"),
])
def test_human_duration_reads_naturally_in_ukrainian(seconds, expected):
    assert sr.human_duration(seconds) == expected


def test_reminder_text_for_the_short_demo_thresholds():
    # --limit 0.5 --break-min 0.3 раньше давали «сидите уже 0 мин ... минут 0.3»
    assert sr.reminder_text(30, 0.3) == "Ви сидите вже 30 секунд. Встаньте й пройдіться 18 секунд."


def test_cli_defaults_and_flags():
    args = sr.parse_args([])
    assert (args.limit, args.break_min, args.break_window, args.camera, args.after_call, args.no_call_detect) == (45, 5, 15, 0, 2, False)
    args = sr.parse_args(["--camera", "1", "--break-window", "0", "--no-call-detect"])
    assert (args.camera, args.break_window, args.no_call_detect) == (1, 0, True)


def test_cli_rejects_nonsense_values():
    with pytest.raises(SystemExit):
        sr.parse_args(["--limit", "0"])


def test_test_notify_exit_code(monkeypatch, capsys):
    asked = []
    monkeypatch.setattr(sr, "notify_outcome", lambda title, message, prompt=False: asked.append(prompt) or "delivered")
    assert sr.main(["--test-notify"]) == 0
    assert asked == [True]  # --test-notify и есть то место, где можно спросить разрешение
    monkeypatch.setattr(sr, "notify_outcome", lambda *a, **k: "denied")
    assert sr.main(["--test-notify"]) == 1
    out = capsys.readouterr().out
    assert "показано вікно" in out and "Дозволити сповіщення" in out


def test_version_credits_the_author(capsys):
    with pytest.raises(SystemExit) as stop:
        sr.parse_args(["--version"])
    assert stop.value.code == 0
    assert "SaintD1smas" in capsys.readouterr().out


# ---- движок как часть меню-бар приложения: состояние в JSON, команды, поиск приложения ----

def test_json_console_prints_state_and_events_as_json_lines():
    stream = io.StringIO()
    console = sr.JsonConsole(stream)
    console.event("Перерву зараховано")
    console.status("Сидите: 01:00", {"sitting_s": 60.0, "overdue": False})
    lines = [json.loads(line) for line in stream.getvalue().splitlines()]
    assert lines[0]["type"] == "event" and lines[0]["text"] == "Перерву зараховано" and lines[0]["time"]
    assert lines[1] == {"type": "state", "sitting_s": 60.0, "overdue": False}


def test_state_describes_what_the_menu_needs():
    monitor = FakeMonitor()
    app, _, _ = make_app(monitors=[monitor], card=FakeCard())
    drive(app, 0, 30)
    state = app.state(30)
    assert state["sitting_s"] == pytest.approx(30, abs=1) and state["limit_s"] == 60 and state["break_s"] == 60
    assert state["overdue"] is False and state["away_s"] is None and state["seen"] is True
    assert state["paused"] is False and state["quiet"] is False and state["camera"] is True
    drive(app, 30, 70)
    assert app.state(70)["overdue"] is True
    monitor.face_present = False
    drive(app, 70, 80)
    assert app.state(80)["away_s"] == pytest.approx(9, abs=2) and app.state(80)["seen"] is False


def test_every_step_reports_the_state_to_the_console():
    app, _, _ = make_app()
    drive(app, 0, 5)
    assert len(app.console.states) == 5 and all(state["limit_s"] == 60 for state in app.console.states)


def test_pause_silences_reminders_and_hides_the_card_until_it_ends():
    card = FakeCard()
    app, _, shown = make_app(card=card)
    drive(app, 0, 50)
    app.handle_command("pause 2", now=50)                      # две минуты
    assert app.state(50)["paused"] is True
    drive(app, 50, 170)
    assert shown == [] and card.calls == []                    # лимит прошёл на 60-й секунде, но на паузе тихо
    drive(app, 170, 200)
    assert card.is_open                                        # пауза кончилась: напоминание не потеряно


def test_pause_without_a_number_is_an_hour_and_resume_cancels_it():
    app, _, _ = make_app()
    app.handle_command("pause", now=0)
    assert app.state(0)["paused"] is True and app.state(3599)["paused"] is True and app.state(3601)["paused"] is False
    app.handle_command("resume", now=10)
    assert app.state(10)["paused"] is False


def test_unknown_commands_are_ignored():
    app, _, _ = make_app()
    app.handle_command("что-то непонятное", now=0)
    app.handle_command("pause abc", now=0)
    assert app.state(0)["paused"] is False and not app.stop_requested


def test_commands_from_the_host_are_applied_on_the_next_step():
    inbox = []
    app, _, _ = make_app(commands=lambda: [inbox.pop(0)] if inbox else [])
    drive(app, 0, 3)
    inbox.append("pause 30")
    app.step(3)
    assert app.state(3)["paused"] is True


def test_quit_command_stops_the_loop_cleanly():
    sent = ["quit"]
    env = Env(sleep=lambda s: None, idle=lambda: None, mic=lambda: False, console=FakeConsole(),
              make_monitor=lambda a: FakeMonitor(), notify=lambda *a, **k: True,
              commands=lambda: [sent.pop()] if sent else [])
    assert sr.run(sr.parse_args([]), STEP_AWAY, env) == 0
    assert any("Підсумок" in event for event in env.console.events)


def test_status_line_says_when_paused():
    tracker = SitTracker(45 * MIN, 5 * MIN, 5 * MIN)
    for t in range(0, 10 * MIN):
        tracker.update(t, True)
    assert "пауза" in sr.status_line(tracker, 10 * MIN, paused=True)
    assert "пауза" not in sr.status_line(tracker, 10 * MIN)


def test_notifier_app_is_looked_for_in_applications_before_the_project(tmp_path):
    system, user, project = tmp_path / "Applications", tmp_path / "home" / "Applications", tmp_path / "build"
    for folder in (system, user, project):
        (folder / "Час пройтись.app").mkdir(parents=True)
    folders = [system, user, project]
    assert sr.find_notifier_app({}, folders) == system / "Час пройтись.app"
    (system / "Час пройтись.app").rmdir()
    assert sr.find_notifier_app({}, folders) == user / "Час пройтись.app"
    assert sr.find_notifier_app({"PORA_APP": "/tmp/свой.app"}, folders) == Path("/tmp/свой.app")  # хозяин задаёт сам


def test_notifier_app_falls_back_to_the_project_build_folder_even_if_missing(tmp_path):
    assert sr.find_notifier_app({}, [tmp_path / "нет", tmp_path / "и-тут-нет"], tmp_path / "build" / "Час пройтись.app") \
        == tmp_path / "build" / "Час пройтись.app"


def test_cli_host_options():
    args = sr.parse_args([])
    assert (args.json, args.control_stdin) == (False, False)
    args = sr.parse_args(["--json", "--control-stdin"])
    assert (args.json, args.control_stdin) == (True, True)


def test_a_second_engine_refuses_to_start(tmp_path):
    # Приложение в строке меню и привычный запуск из Terminal не должны работать вдвоём: две камеры, две карточки.
    first = sr.acquire_instance_lock(tmp_path / "engine.lock")
    assert first is not None
    assert sr.acquire_instance_lock(tmp_path / "engine.lock") is None
    first.close()                                              # закрыли: блокировка свободна
    again = sr.acquire_instance_lock(tmp_path / "engine.lock")
    assert again is not None
    again.close()


def test_run_says_so_when_another_engine_is_already_running():
    env = Env(sleep=lambda s: None, idle=lambda: None, mic=lambda: False, console=FakeConsole(),
              make_monitor=lambda a: FakeMonitor(), notify=lambda *a, **k: True, lock=lambda: None)
    assert sr.run(sr.parse_args([]), STEP_AWAY, env) == 1
    assert any("Вже запущено" in event for event in env.console.events)


class BrokenStream:
    """stdout, у которого закрыли читающий конец: так выглядит хозяин, которого убили или перезапустили."""

    def write(self, text):
        raise BrokenPipeError(32, "Broken pipe")

    def flush(self):
        raise BrokenPipeError(32, "Broken pipe")


def test_json_console_survives_a_host_that_went_away():
    # В журнале был Traceback BrokenPipeError: движок падал, когда приложение в строке меню перезапускали.
    console = sr.JsonConsole(BrokenStream())
    console.event("что-то")                                    # не должно падать
    console.status("текст", {"sitting_s": 1.0})
    assert console.closed is True


def test_engine_stops_quietly_when_the_host_is_gone():
    env = Env(sleep=lambda s: None, idle=lambda: None, mic=lambda: False, console=sr.JsonConsole(BrokenStream()),
              make_monitor=lambda a: FakeMonitor(), notify=lambda *a, **k: True)
    assert sr.run(sr.parse_args(["--json"]), STEP_AWAY, env) == 0   # без исключения и без вечного цикла


def test_walk_command_makes_a_short_absence_count_as_rest():
    # «Іду гуляти»: человек сам сказал, что идёт, поэтому отлучка от 5 секунд (а не от минуты) идёт в зачёт.
    monitor, card = FakeMonitor(), FakeCard()
    app, _, _ = make_app("--break-min", "2", monitors=[monitor], card=card)
    drive(app, 0, 100)
    app.handle_command("walk", now=100)
    assert app.state(100)["walking"] is True
    monitor.face_present = False
    drive(app, 100, 130)                                       # 30 секунд: без команды это не засчиталось бы
    monitor.face_present = True
    drive(app, 130, 135)
    last = card.shows()[-1]
    assert "Ви повернулися" in last["body"] and "0:30 із 2:00" in last["body"]


def test_without_the_walk_command_a_short_absence_still_does_not_count():
    monitor, card = FakeMonitor(), FakeCard()
    app, _, _ = make_app("--break-min", "2", monitors=[monitor], card=card)
    drive(app, 0, 100)
    monitor.face_present = False
    drive(app, 100, 130)
    monitor.face_present = True
    drive(app, 130, 135)
    assert "не рахується" in card.shows()[-1]["body"]


def test_walk_mode_expires_and_the_usual_minimum_returns():
    app, _, _ = make_app("--break-min", "2")
    app.handle_command("walk", now=0)
    assert app.tracker.min_away_s == 5
    drive(app, 0, 60)
    assert app.tracker.min_away_s == 5                         # break 120 с + запас 120 с ещё не вышли
    drive(app, 60, 300)
    assert app.tracker.min_away_s == 60 and app.state(300)["walking"] is False


def test_state_carries_the_idea_while_it_is_time_to_walk():
    app, _, _ = make_app(card=FakeCard())
    drive(app, 0, 30)
    assert app.state(30)["idea"] is None
    drive(app, 30, 70)
    assert app.state(70)["idea"].startswith("Ідея")


def test_state_tells_the_host_how_long_an_absence_must_last_to_count():
    app, _, _ = make_app()
    assert app.state(0)["min_away_s"] == 60
    app.handle_command("walk", now=0)
    assert app.state(1)["min_away_s"] == 5                     # на прогулке счёт идёт от 5 секунд


def test_preview_shows_a_sample_card_for_a_few_seconds_and_then_closes_it():
    card = FakeCard()
    app, _, _ = make_app(card=card)
    drive(app, 0, 10)                                          # лимит ещё не вышел: настоящей карточки нет
    app.handle_command("preview", now=10)
    drive(app, 10, 12)
    assert card.is_open and card.shows()[-1]["mode"] == "alert" and "перегляд" in card.shows()[-1]["body"]
    drive(app, 12, 20)
    assert not card.is_open                                    # сама исчезла через несколько секунд
    assert app.state(20)["overdue"] is False                   # настоящего напоминания это не вызвало и счёт не трогало


def test_preview_does_not_disturb_a_real_reminder():
    card = FakeCard()
    app, _, _ = make_app(card=card)
    drive(app, 0, 70)
    assert app.overdue
    before = len(card.shows())
    app.handle_command("preview", now=70)
    drive(app, 70, 80)
    assert card.is_open and all("перегляд" not in call["body"] for call in card.shows()[before:])


# ---- предупреждение «вы слишком близко к экрану»

def close_app(**kw):
    near, card = FakeCard(), FakeCard()
    monitor = FakeMonitor()
    monitor.face_share = sr.share_for_distance(kw.pop("cm", 35))
    app, _, _ = make_app("--limit", "999", *kw.pop("argv", []), monitors=[monitor], card=card, near=near)
    return app, monitor, near, card


def test_leaning_in_for_ten_seconds_shows_a_gentle_warning_once():
    app, _, near, _ = close_app()
    drive(app, 0, 8)
    assert near.shows() == []                                  # меньше 10 секунд: мало ли, наклонились на миг
    drive(app, 8, 15)
    assert len(near.shows()) == 1
    shown = near.shows()[0]
    assert shown["mode"] == "near" and "близько" in shown["title"].lower() and "см" in shown["body"] + shown["status"]
    drive(app, 40, 300)
    assert len(near.shows()) == 1                              # не повторяет каждую секунду


def test_the_warning_repeats_only_after_five_minutes():
    app, _, near, _ = close_app()
    drive(app, 0, 300)
    assert len(near.shows()) == 1                              # первое на 10-й секунде
    drive(app, 300, 320)
    assert len(near.shows()) == 2                              # второе через пять минут после первого


def test_sitting_at_a_normal_distance_never_warns():
    app, _, near, _ = close_app(cm=70)
    drive(app, 0, 200)
    assert near.shows() == []


def test_moving_back_resets_the_ten_seconds():
    app, monitor, near, _ = close_app()
    drive(app, 0, 6)
    monitor.face_share = sr.share_for_distance(70)
    drive(app, 6, 16)
    monitor.face_share = sr.share_for_distance(35)
    drive(app, 16, 24)                                         # от нового приближения прошло лишь 8 секунд
    assert near.shows() == []
    drive(app, 24, 32)
    assert len(near.shows()) == 1


def test_a_lost_face_at_very_close_range_does_not_forget_the_lean():
    app, monitor, near, _ = close_app(cm=30)
    drive(app, 0, 5)
    monitor.face_present = False                               # слишком близко, лицо частично вышло из кадра
    monitor.face_share = 0.0
    drive(app, 5, 9)
    monitor.face_present = True
    monitor.face_share = sr.share_for_distance(30)
    drive(app, 9, 25)
    assert len(near.shows()) == 1


def test_the_warning_can_be_switched_off_and_the_threshold_changed_live():
    app, _, near, _ = close_app(argv=["--no-close-warn"])
    drive(app, 0, 100)
    assert near.shows() == []
    app.handle_command("set close_warn 1", now=100)
    drive(app, 100, 140)
    assert len(near.shows()) == 1
    app.handle_command("set close_cm 20", now=140)             # теперь 35 см уже далеко
    drive(app, 140, 900)
    assert len(near.shows()) == 1


def test_no_warning_while_the_stand_up_card_or_a_call_is_on():
    app, monitor, near, card = close_app(argv=["--limit", "1"])
    monitor.face_share = sr.share_for_distance(70)
    drive(app, 0, 70)                                          # лимит 1 минута: висит карточка «пора пройтись»
    assert card.is_open
    monitor.face_share = sr.share_for_distance(35)
    drive(app, 70, 140)
    assert card.is_open and near.shows() == []
    quiet_app, monitor, quiet_near, _ = close_app()
    quiet_app.mic_fn = lambda: True
    drive(quiet_app, 0, 100)
    assert quiet_near.shows() == []


def test_calibration_measures_the_usual_seat_for_ten_seconds_and_sets_the_warning_threshold():
    app, monitor, near, _ = close_app(cm=80)
    drive(app, 0, 5)
    app.handle_command("calibrate", now=5)
    assert app.state(5)["calibration"]["status"] == "running"
    drive(app, 5, 12)
    assert app.state(12)["calibration"]["status"] == "running" and app.state(12)["calibration"]["left"] > 0
    drive(app, 12, 17)
    result = app.state(17)["calibration"]
    assert result["status"] == "done" and result["normal_cm"] == pytest.approx(80, abs=2)
    assert result["close_cm"] == 60                            # три четверти от привычной, шаг 5 см
    assert app.args.close_cm == 60
    monitor.face_share = sr.share_for_distance(50)             # наклон заметно ближе привычного
    drive(app, 17, 60)
    assert len(near.shows()) == 1


def test_calibration_fails_politely_if_the_face_is_not_seen():
    app, monitor, near, _ = close_app()
    monitor.face_present, monitor.face_share = False, 0.0
    before = app.args.close_cm
    app.handle_command("calibrate", now=0)
    drive(app, 0, 15)
    assert app.state(15)["calibration"]["status"] == "failed"
    assert app.args.close_cm == before


# ---- «что бачить камера»: живой кадр с рамками для окна в приложении

def camera_app():
    monitor = FakeMonitor()
    monitor.face_share = sr.share_for_distance(80)
    monitor.latest_frame, monitor.last_boxes, monitor.checks = object(), [(200, 100, 160, 200)], 1
    app, _, _ = make_app(monitors=[monitor])
    return app, monitor


def test_camera_frames_flow_only_while_the_window_asks_for_them():
    app, monitor = camera_app()
    drive(app, 0, 5)
    assert getattr(app.console, "frames", []) == []            # окно закрыто: кадры никуда не шлются
    app.handle_command("camview on", now=5)
    drive(app, 5, 8)
    frames = app.console.frames
    assert len(frames) == 1                                    # проверка камеры одна: один кадр, а не по кадру в секунду
    frame = frames[0]
    assert base64.b64decode(frame["jpeg"]) == b"JPEGDATA"
    assert frame["width"] == 640 and frame["height"] == 480
    assert frame["boxes"] == [[200 / 640, 100 / 480, 160 / 640, 200 / 480]]
    assert frame["seen"] is True and frame["distance_cm"] == pytest.approx(80, abs=2)
    assert frame["desk_cm"] == app.args.desk_cm and frame["close_cm"] == app.args.close_cm
    monitor.checks = 2                                         # камера сделала новую проверку: приходит новый кадр
    drive(app, 8, 10)
    assert len(app.console.frames) == 2
    app.handle_command("camview off", now=10)
    monitor.checks = 3
    drive(app, 10, 14)
    assert len(app.console.frames) == 2


def test_no_frame_is_sent_when_the_camera_has_not_produced_one():
    app, monitor = camera_app()
    monitor.latest_frame = None
    app.handle_command("camview on", now=0)
    drive(app, 0, 5)
    assert getattr(app.console, "frames", []) == []


def test_the_loop_and_the_camera_speed_up_only_while_the_camera_window_is_open():
    app, monitor = camera_app()
    drive(app, 0, 2)                                           # монитор создаётся на первом шаге
    calls = []
    monitor.set_fast = calls.append
    assert app.loop_seconds() == sr.LOOP_SECONDS
    app.handle_command("camview on", now=0)
    assert app.loop_seconds() < sr.LOOP_SECONDS and calls == [True]
    app.handle_command("camview off", now=1)
    assert app.loop_seconds() == sr.LOOP_SECONDS and calls == [True, False]


def test_fast_checks_do_not_change_how_fast_the_presence_vote_moves():
    now = [0.0]

    class Vote:
        def __init__(self):
            self.recorded = []

        def record(self, present):
            self.recorded.append(present)

    vote = sr._throttled_vote(Vote, 3.0, clock=lambda: now[0])
    for tick in range(30):                                     # проверки идут каждые 0,4 с, то есть 12 секунд
        now[0] = tick * 0.4
        vote.record(True)
    assert len(vote.recorded) == 4                             # в голосование попадает по одной за три секунды, как и раньше


# ---- экран погашен или заблокирован: камера закрывается (индикатор гаснет), а непросмотренное время считается честно

def screen_app(*argv, **kw):
    state = {"off": False}
    monitors = [FakeMonitor(), FakeMonitor()]            # второй монитор нужен, когда камера откроется заново
    card = FakeCard()
    app, made, _ = make_app("--limit", "1", "--break-min", "1", *argv, monitors=monitors, card=card, screen_off=lambda: state["off"], **kw)
    return app, state, made, card


def test_camera_is_released_while_the_screen_is_off_and_reopened_after():
    app, state, made, card = screen_app()
    drive(app, 0, 20)
    first = made[0]
    state["off"] = True
    drive(app, 20, 25)
    assert first.stopped and app.monitor is None               # камера закрыта: индикатор не горит
    assert app.state(25)["suspended"] is True and app.state(25)["camera"] is True
    state["off"] = False
    drive(app, 25, 30)
    assert len(made) == 2 and made[1].started                  # после разблокировки камера снова открыта


def test_a_short_blackout_before_the_reminder_counts_as_a_break_like_sleep_always_did():
    app, state, _, _ = screen_app()
    drive(app, 0, 20)                                          # лимит 60 с ещё не вышел
    state["off"] = True
    drive(app, 20, 200)                                        # три минуты тёмного экрана
    state["off"] = False
    drive(app, 200, 205)
    assert app.tracker.breaks == 1


def test_blacking_out_the_screen_to_dodge_the_card_is_not_a_break():
    app, state, _, card = screen_app()
    drive(app, 0, 70)
    assert app.overdue and card.is_open                        # карточка «пора пройтись» висит
    state["off"] = True
    drive(app, 70, 700)                                        # десять минут «сна»
    assert not card.is_open                                    # пока экран тёмный, карточки нет
    state["off"] = False
    drive(app, 700, 710)
    assert app.tracker.breaks == 0 and app.overdue and card.is_open   # долг остался, карточка вернулась
    assert any("не зараховано" in event for event in app.console.events)


def test_a_long_sleep_counts_even_if_the_card_was_up():
    app, state, _, _ = screen_app()
    drive(app, 0, 70)
    state["off"] = True
    drive(app, 70, 70 + 1900)                                  # больше 30 минут: человек явно ушёл
    state["off"] = False
    drive(app, 1970, 1975)
    assert app.tracker.breaks == 1


def test_leaving_before_the_blackout_keeps_the_break():
    app, state, _, _ = screen_app("--break-min", "5")
    drive(app, 0, 70)
    app.monitor.face_present, app.monitor.seen_override = False, False   # человек отошёл, программа это увидела
    drive(app, 70, 140)
    assert app.tracker.away_for(140) is not None
    state["off"] = True
    drive(app, 140, 400)
    state["off"] = False
    drive(app, 400, 405)
    assert app.tracker.breaks == 1


def test_system_sleep_is_judged_by_the_same_rule():
    app, _, _, card = screen_app()
    drive(app, 0, 70)
    assert app.overdue
    app.step(70 + 600)                                         # процесс «проспал» десять минут между двумя шагами
    drive(app, 671, 676)
    assert app.tracker.breaks == 0 and app.overdue


def test_suspend_and_wake_commands_from_the_host_work_without_polling():
    app, state, made, _ = screen_app()
    drive(app, 0, 5)
    app.handle_command("suspend", now=5)
    drive(app, 5, 8)
    assert app.monitor is None and app.state(8)["suspended"]
    app.handle_command("wake", now=8)
    drive(app, 8, 11)
    assert app.monitor is not None and not app.state(11)["suspended"]


# ---- настройки на лету: окно настроек ничего не перезапускает, таймер сидения не сбрасывается ----

def test_set_limit_applies_live_and_keeps_the_timer():
    card = FakeCard()
    app, _, _ = make_app(card=card)                            # лимит 1 минута
    drive(app, 0, 30)
    app.handle_command("set limit 2", now=30)
    drive(app, 30, 100)
    assert card.calls == []                                    # прежний лимит 60 с уже прошёл бы, новый 120 с ещё нет
    assert app.state(100)["sitting_s"] == pytest.approx(100, abs=2) and app.state(100)["limit_s"] == 120
    drive(app, 100, 130)
    assert card.is_open


def test_set_break_remind_and_after_call_change_the_tracker_and_the_texts():
    app, _, _ = make_app()
    app.handle_command("set break_min 3", now=0)
    app.handle_command("set remind_every 4", now=0)
    app.handle_command("set after_call 5", now=0)
    assert app.tracker.break_s == 180 and app.tracker.min_away_s == 60 and app.tracker.remind_every_s == 240
    assert app.calls.after_s == 300
    assert "3 хвилини" in sr.reminder_text(60, app.args.break_min)


def test_set_desk_distance_reaches_the_running_monitor():
    monitor = FakeMonitor()
    monitor.desk_share = sr.share_for_distance(130)
    app, _, _ = make_app(monitors=[monitor])
    app.step(0)
    app.handle_command("set desk_cm 90", now=1)
    assert monitor.desk_share == pytest.approx(sr.share_for_distance(90))


def test_set_card_off_closes_it_and_set_screen_reopens_it_on_the_new_screen():
    card = FakeCard()
    card.screen = "cursor"
    app, _, _ = make_app(card=card)
    drive(app, 0, 100)
    assert card.is_open
    app.handle_command("set screen main", now=100)
    assert card.screen == "main" and "close" in card.ops() and app.args.screen == "main"
    drive(app, 100, 105)
    assert card.is_open                                        # следующий показ пошёл уже на новый экран
    app.handle_command("set card 0", now=105)
    assert app.card is None and not card.is_open and app.args.no_card is True


def test_set_detect_calls_switches_the_microphone_rule():
    app, _, _ = make_app(mic=lambda: True)
    app.handle_command("set detect_calls 0", now=0)
    assert app.calls.enabled is False and app.args.no_call_detect is True


def test_set_ignores_nonsense():
    app, _, _ = make_app()
    for line in ("set limit abc", "set limit -5", "set limit 0", "set unknown 1", "set screen both", "set", "set limit"):
        app.handle_command(line, now=0)
    assert app.tracker.limit_s == 60 and app.args.screen == "cursor"


# ---- быстрый режим камеры не должен залипать при пересоздании монитора

def far_range_module():
    class Base:
        def __init__(self, camera_index=0, debug=False):
            pass
    class Vote:
        def record(self, present):
            pass
    module = SimpleNamespace(PresenceMonitor=Base, PresenceVote=Vote,
                             CAMERA_INDEX=0, CHECK_INTERVAL_SECONDS=3.0)
    sr._far_range_monitor(module)
    return module


def test_a_monitor_created_during_fast_mode_still_knows_the_normal_interval():
    module = far_range_module()
    first = module.PresenceMonitor()
    first.set_fast(True)
    assert module.CHECK_INTERVAL_SECONDS == sr.FAST_CHECK_S
    second = module.PresenceMonitor()                          # пересоздан (сон экрана), пока окно камеры открыто
    second.set_fast(True)
    second.set_fast(False)
    assert module.CHECK_INTERVAL_SECONDS == 3.0                # быстрый режим закончился, а не залип на 0,4 с
    assert not hasattr(module, "_pora_saved_interval")


def test_recreated_camera_goes_fast_again_while_the_camera_window_is_open(monkeypatch):
    calls = []
    monkeypatch.setattr(FakeMonitor, "set_fast", lambda self, fast: calls.append(fast), raising=False)
    app, state, made, _ = screen_app()
    drive(app, 0, 20)
    app.handle_command("camview on", now=20)
    state["off"] = True
    drive(app, 20, 25)
    state["off"] = False
    drive(app, 25, 30)
    assert len(made) == 2 and calls.count(True) == 2           # новый монитор тоже получил быстрый режим


def test_ideas_do_not_repeat_until_the_whole_deck_is_used():
    card = FakeCard()
    app, _, _ = make_app("--remind-every", "0.1", card=card)
    drive(app, 0, 1500)
    ideas = []
    for call in card.shows():
        if not ideas or call["idea"] != ideas[-1]:
            ideas.append(call["idea"])
    assert len(ideas) > sr.IDEA_COUNT
    assert len(set(ideas[:sr.IDEA_COUNT])) == sr.IDEA_COUNT  # пока колода не кончилась, повторов нет
    assert all(a != b for a, b in zip(ideas, ideas[1:]))


def test_sitting_survives_an_engine_restart(tmp_path):
    # Перезапуск движка (обновление, сбой) не должен обнулять таймер сидения и открывать лазейку в напоминании.
    path, now = tmp_path / "session.json", {"t": 0}
    clock = lambda: now["t"]
    first, _, _ = make_app("--limit", "10", session_file=path, clock=clock)
    for t in range(0, 500):
        now["t"] = t
        first.step(t)
    first.close()
    now["t"] = 520                                             # движок был выключен 20 секунд
    second, _, _ = make_app("--limit", "10", session_file=path, clock=clock)
    assert 495 <= second.tracker.sitting_for(520) <= 502        # около 499 с, что было: простой не считается сидением
    drive(second, 520, 640)
    assert second.tracker.sitting_for(639) > 590                # продолжает, а не начинает с нуля


def test_a_long_gap_between_runs_counts_as_a_break(tmp_path):
    path, now = tmp_path / "session.json", {"t": 0}
    clock = lambda: now["t"]
    first, _, _ = make_app("--limit", "10", session_file=path, clock=clock)
    for t in range(0, 300):
        now["t"] = t
        first.step(t)
    first.close()
    now["t"] = 300 + sr.UNOBSERVED_CREDIT_S + 10               # приложение не работало больше получаса
    second, _, _ = make_app("--limit", "10", session_file=path, clock=clock)
    second.step(now["t"])
    assert second.tracker.sitting_for(now["t"]) in (None, 0.0) or second.tracker.sitting_for(now["t"]) < 5


def test_a_broken_session_file_is_ignored(tmp_path):
    path = tmp_path / "session.json"
    path.write_text("{not json")
    app, _, _ = make_app(session_file=path)
    assert app.tracker.sitting_for(0) is None
    path.write_text('{"session_start": 5, "last_update": "x"}')
    app, _, _ = make_app(session_file=path)
    assert app.tracker.sitting_for(0) is None


def test_state_tells_a_live_call_from_the_silence_after_it():
    in_call = {"on": True}
    app, _, _ = make_app("--after-call", "1", mic=lambda: in_call["on"])
    drive(app, 0, 30)
    state = app.state(29)
    assert state["quiet"] and state["in_call"] and state["call_left_s"] is None
    in_call["on"] = False
    drive(app, 30, 50)
    state = app.state(49)
    assert state["quiet"] and not state["in_call"] and 35 <= state["call_left_s"] <= 45   # звонок закончился, тишина ещё идёт
    drive(app, 50, 100)
    assert not app.state(99)["quiet"] and app.state(99)["call_left_s"] is None


def test_the_card_and_its_growth_survive_an_engine_restart(tmp_path):
    path, now = tmp_path / "session.json", {"t": 0}
    clock = lambda: now["t"]
    card = FakeCard()
    first, _, _ = make_app("--grow-after", "2", session_file=path, clock=clock, card=card)
    for t in range(0, 330):
        now["t"] = t
        first.step(t)
    assert card.shows()[-1]["scale"] == 1.2                    # карточку уже игнорируют больше четырёх минут
    first.close()
    now["t"] = 335
    card2 = FakeCard()
    second, _, _ = make_app("--grow-after", "2", session_file=path, clock=clock, card=card2)
    drive(second, 335, 350)
    assert card2.is_open and card2.shows()[-1]["scale"] == 1.2  # продолжила с того же размера, а не с ×1
    assert second.reminders >= 3


@pytest.mark.parametrize("lang", ["uk", "en"])
def test_break_ideas_are_unique_short_and_in_the_same_format(lang):
    import l10n

    l10n.set_language(lang)
    ideas = [sr.break_idea(i) for i in range(sr.IDEA_COUNT)]
    prefix = "Ідея: " if lang == "uk" else "Idea: "
    assert len(ideas) >= 100 and len(set(ideas)) == len(ideas)
    assert all(i.startswith(prefix) and i.endswith(".") and len(i) <= 80 for i in ideas), \
        [i for i in ideas if len(i) > 80 or not i.startswith(prefix)]


def test_ignored_mic_apps_match_bundles_and_plain_binaries():
    ignored = sr.MIC_IGNORED_APPS
    assert sr._is_ignored("/Applications/Handy.app/Contents/MacOS/handy", ignored)
    assert sr._is_ignored("/Users/x/Claudecode/dualaudio/DualAudioSender", ignored)       # голый бинарь без .app
    assert not sr._is_ignored("/Applications/Telegram.app/Contents/MacOS/Telegram", ignored)
    assert not sr._is_ignored("/Applications/Google Chrome.app/Contents/Frameworks/Helper", ignored)
