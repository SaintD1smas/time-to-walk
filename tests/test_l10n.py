"""Languages of the engine: English by default, Ukrainian on request, and the catalog stays consistent."""

import ast
import json
import re
from pathlib import Path

import pytest

import l10n
import sit_reminder as sr
from test_app import FakeCard, FakeMonitor, drive, make_app

ROOT = Path(__file__).resolve().parent.parent
CYRILLIC = re.compile(r"[А-Яа-яІіЇїЄєҐґ]")
PLACEHOLDER = re.compile(r"\{(\w+)\}")


@pytest.fixture
def english(monkeypatch):
    """Как у человека, который ничего не настраивал: без переменной окружения и без флага."""
    monkeypatch.delenv("PORA_LANG", raising=False)
    l10n.set_language(None)


# --- каталог ---------------------------------------------------------------------------------------------------------

def test_every_language_has_the_same_keys():
    assert set(l10n.EN) == set(l10n.UK)


def test_placeholders_match_between_languages():
    for key, english_text in l10n.EN.items():
        if isinstance(english_text, tuple):
            continue
        assert set(PLACEHOLDER.findall(english_text)) - {"app"} == set(PLACEHOLDER.findall(l10n.UK[key])) - {"app"}, key


def test_plural_entries_have_the_right_number_of_forms():
    for key, forms in l10n.EN.items():
        if isinstance(forms, tuple):
            assert len(forms) == 2 and len(l10n.UK[key]) == 3, key


def test_english_texts_contain_no_cyrillic():
    for key, text in l10n.EN.items():
        if key == "app.name":
            continue
        joined = text if isinstance(text, str) else " ".join(text)
        assert not CYRILLIC.search(joined), key


def _keys_used_in_code():
    tree = ast.parse((ROOT / "sit_reminder.py").read_text(encoding="utf-8"))
    used = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str):
            func = node.func
            name = func.id if isinstance(func, ast.Name) else func.attr if isinstance(func, ast.Attribute) else ""
            if name in ("t", "plural"):
                used.add(node.args[0].value)
    used |= {f"delivery.{outcome}" for outcome in sr.DELIVERY_OUTCOMES} | {f"idea.{i}" for i in range(1, sr.IDEA_COUNT + 1)}
    return used


def test_every_key_used_in_the_code_exists():
    assert _keys_used_in_code() - set(l10n.EN) == set()


def test_no_key_is_left_unused():
    assert set(l10n.EN) - _keys_used_in_code() == set()


def test_a_missing_ukrainian_key_falls_back_to_english(monkeypatch):
    monkeypatch.delitem(l10n.UK, "event.quiet_over")
    l10n.set_language("uk")
    assert l10n.t("event.quiet_over") == l10n.EN["event.quiet_over"]


# --- выбор языка -----------------------------------------------------------------------------------------------------

def test_english_is_the_default(english):
    args = sr.parse_args([])
    assert args.lang == "en" and l10n.get_language() == "en"


def test_the_flag_picks_the_language(english):
    assert sr.parse_args(["--lang", "uk"]).lang == "uk"
    assert l10n.get_language() == "uk"


def test_the_environment_picks_the_language_and_the_flag_wins(english, monkeypatch):
    monkeypatch.setenv("PORA_LANG", "uk")
    assert sr.parse_args([]).lang == "uk"
    assert sr.parse_args(["--lang", "en"]).lang == "en"


@pytest.mark.parametrize("value,expected", [("uk", "uk"), ("UK", "uk"), ("uk_UA", "uk"), ("uk-UA", "uk"), ("ua", "uk"),
                                            ("en", "en"), ("en_US", "en"), ("EN-gb", "en"), ("de", None), ("", None), (None, None)])
def test_language_codes_are_normalized(value, expected):
    assert l10n.normalize(value) == expected


def test_an_unknown_language_in_the_environment_is_ignored(english, monkeypatch):
    monkeypatch.setenv("PORA_LANG", "klingon")
    assert sr.parse_args([]).lang == "en"


def test_an_unknown_language_flag_is_an_error(english):
    with pytest.raises(SystemExit):
        sr.parse_args(["--lang", "klingon"])


def test_help_follows_the_language(english, capsys):
    with pytest.raises(SystemExit):
        sr.parse_args(["--help"])
    assert "how many minutes you may sit in a row" in capsys.readouterr().out
    with pytest.raises(SystemExit):
        sr.parse_args(["--lang", "uk", "--help"])
    assert "скільки хвилин можна сидіти поспіль" in capsys.readouterr().out


def test_version_names_the_author_in_both_languages(english, capsys):
    for flag in ("en", "uk"):
        with pytest.raises(SystemExit):
            sr.parse_args(["--lang", flag, "--version"])
        out = capsys.readouterr().out
        assert "SaintD1smas" in out and sr.VERSION in out


def test_argument_errors_follow_the_language(english, capsys):
    with pytest.raises(SystemExit):
        sr.parse_args(["--limit", "0"])
    assert "must be greater than zero" in capsys.readouterr().err
    with pytest.raises(SystemExit):
        sr.parse_args(["--lang", "uk", "--limit", "0"])
    assert "має бути більше за нуль" in capsys.readouterr().err


# --- склонения -------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("seconds,expected", [
    (0, "0 seconds"), (1, "1 second"), (18, "18 seconds"), (21, "21 seconds"), (60, "1 minute"), (61, "1 minute 1 second"),
    (300, "5 minutes"), (3600, "1 hour"), (3725, "1 hour 2 minutes"), (7200, "2 hours"),
])
def test_english_durations(english, seconds, expected):
    assert sr.human_duration(seconds) == expected


@pytest.mark.parametrize("seconds,expected", [(1, "1 секунду"), (21, "21 секунду"), (22, "22 секунди"), (11, "11 секунд"), (3725, "1 годину 2 хвилини")])
def test_ukrainian_durations_keep_their_three_forms(seconds, expected):
    l10n.set_language("uk")
    assert sr.human_duration(seconds) == expected


# --- английский вывод целиком ----------------------------------------------------------------------------------------

def test_english_reminder_and_status_line(english):
    sr.parse_args([])
    assert sr.reminder_text(47 * 60 + 30, 5.0) == "You have been sitting for 47 minutes. Stand up and walk for 5 minutes."
    tracker = sr.SitTracker(45 * 60, 5 * 60, 5 * 60)
    for second in range(0, 40 * 60):
        tracker.update(second, True)
    line = sr.status_line(tracker, 40 * 60, quiet=True, camera_ok=False, distance_cm=74.6)
    assert line == "Sitting: 40:00 | reminder in: 05:00 | ~75 cm from the camera | on a call: silent | camera: paused"
    assert sr.status_line(sr.SitTracker(60, 60, 60), 0) == "You are away from the desk. The sitting timer is not running."


def test_the_whole_flow_speaks_english_and_never_cyrillic(english):
    monitor, card = FakeMonitor(), FakeCard()
    app, _, shown = make_app("--lang", "en", "--break-min", "2", monitors=[monitor], card=card)
    drive(app, 0, 80)                                   # лимит вышел: карточка и напоминание
    monitor.face_present = False
    drive(app, 80, 130)                                 # встали
    monitor.face_present = True
    drive(app, 130, 160)                                # вернулись раньше времени
    monitor.face_present = False
    drive(app, 160, 400)                                # ушли и перерыв засчитан
    texts = list(app.console.events) + [text for _, text in shown] + app.console.statuses
    for call in card.calls:
        texts += [str(value) for key, value in call.items() if key in ("title", "body", "status", "idea")]
    assert any("Break counted" in text for text in texts)
    assert any(call.get("title") == "Time to walk" for call in card.shows())
    assert any(call.get("title") == "Break in progress" for call in card.shows())
    assert any(call.get("title") == "Break counted" for call in card.calls)
    assert any("You have been sitting for 1 minute" in event for event in app.console.events)
    leftovers = [text for text in texts if CYRILLIC.search(text)]
    assert leftovers == []


def test_the_same_flow_in_ukrainian_still_works(english):
    monitor, card = FakeMonitor(), FakeCard()
    app, _, _ = make_app("--lang", "uk", monitors=[monitor], card=card)
    drive(app, 0, 80)
    assert card.shows()[-1]["title"] == "Час пройтись"
    assert any("Ви сидите вже" in event for event in app.console.events)


def test_the_banner_used_when_there_is_no_card_has_the_app_name_as_its_title(english):
    app, _, shown = make_app("--lang", "en", "--no-card")
    drive(app, 0, 80)
    assert shown[0][0] == "Time to Walk" and shown[0][1].startswith("You have been sitting for")
    app, _, shown = make_app("--lang", "uk", "--no-card")
    drive(app, 0, 80)
    assert shown[0][0] == "Час пройтись" and shown[0][1].startswith("Ви сидите вже")


def test_the_status_line_speaks_english_when_nobody_is_there(english):
    app, _, _ = make_app("--lang", "en", monitors=[FakeMonitor(face=False)])
    drive(app, 0, 5)
    assert app.console.statuses[-1].startswith("You are away from the desk")


def test_the_state_carries_the_idea_with_and_without_its_prefix(english):
    app, _, _ = make_app("--lang", "en", card=FakeCard())
    drive(app, 0, 80)
    state = app.state(80)
    en_ideas = {l10n.t(f"idea.{i}") for i in range(1, sr.IDEA_COUNT + 1)}
    assert state["idea_text"] in en_ideas and state["idea"] == "Idea: " + state["idea_text"]
    l10n.set_language("uk")
    state = app.state(80)
    uk_ideas = {l10n.t(f"idea.{i}") for i in range(1, sr.IDEA_COUNT + 1)}
    assert state["idea_text"] in uk_ideas and state["idea"] == "Ідея: " + state["idea_text"]


def test_ideas_wrap_around_after_the_last_one(english):
    seen = [sr.break_idea(i) for i in range(sr.IDEA_COUNT + 1)]
    assert len(set(seen[:sr.IDEA_COUNT])) == sr.IDEA_COUNT and seen[sr.IDEA_COUNT] == seen[0]


# --- хозяин узнаёт остановку не по тексту ----------------------------------------------------------------------------

def test_the_stop_event_is_marked_so_the_host_does_not_parse_text(english):
    import io

    stream = io.StringIO()
    console = sr.JsonConsole(stream)
    console.event("plain")
    console.event(sr.StoppedText("Stopped: camera failed"))
    plain, stopped = [json.loads(line) for line in stream.getvalue().splitlines()]
    assert "kind" not in plain
    assert stopped["kind"] == "stopped" and stopped["text"] == "Stopped: camera failed"


def test_a_fatal_camera_error_ends_the_run_with_a_marked_event(english):
    broken = FakeMonitor(settled=False, error="no access")
    broken.alive = False
    app, _, _ = make_app("--lang", "en", monitors=[broken])
    seen = []
    app.console.event = lambda text: seen.append(text)
    args = app.args
    env = sr.Env(sleep=lambda s: None, idle=lambda: None, mic=lambda: False, console=app.console, make_monitor=lambda a: broken,
                 notify=lambda *a, **k: True, lock=lambda: object(), card=FakeCard(), near=FakeCard(), screen_off=lambda: False)
    assert sr.run(args, make_app()[0].sa, env) == 1
    assert isinstance(seen[-1], sr.StoppedText) and seen[-1].startswith("Stopped: the camera failed to start: no access")
