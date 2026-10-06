import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import sit_reminder
from sit_reminder import SitTracker

LIMIT, BREAK, REMIND = 45 * 60, 5 * 60, 5 * 60


def make_tracker():
    return SitTracker(LIMIT, BREAK, REMIND)


def feed(tracker, start, end, present, step=3):
    """Подать наблюдения каждые step секунд; вернуть моменты напоминаний."""
    fired = []
    for t in range(start, end, step):
        if tracker.update(t, present):
            fired.append(t)
    return fired


def test_no_reminder_before_limit():
    tracker = make_tracker()
    assert feed(tracker, 0, LIMIT, True) == []


def test_reminder_at_limit_then_repeats_every_interval():
    tracker = make_tracker()
    fired = feed(tracker, 0, LIMIT + 12 * 60, True)
    assert fired[0] == LIMIT
    assert fired[1] == LIMIT + REMIND
    assert len(fired) == 3  # 45:00, 50:00, 55:00


def test_short_absence_does_not_reset_session():
    tracker = make_tracker()
    feed(tracker, 0, 30 * 60, True)
    feed(tracker, 30 * 60, 32 * 60, False)  # 2 мин вне стола < перерыва
    fired = feed(tracker, 32 * 60, 50 * 60, True)
    assert fired and fired[0] == LIMIT  # отсчёт шёл с самого начала


def test_real_break_resets_session():
    tracker = make_tracker()
    feed(tracker, 0, 30 * 60, True)
    feed(tracker, 30 * 60, 37 * 60, False)  # 7 мин >= перерыва
    assert tracker.sitting_for(37 * 60) is None
    assert feed(tracker, 37 * 60, 37 * 60 + LIMIT - 3, True) == []
    assert feed(tracker, 37 * 60 + LIMIT - 3, 37 * 60 + LIMIT + 3, True) == [37 * 60 + LIMIT]


def test_no_reminders_while_away():
    tracker = make_tracker()
    feed(tracker, 0, LIMIT + 60, True)
    # Встали на 20 минут: ни повторов в первые 5 минут (сессия ещё не сброшена), ни позже.
    assert feed(tracker, LIMIT + 60, LIMIT + 60 + 20 * 60, False) == []


def test_reminder_resumes_if_back_before_break_counts():
    tracker = make_tracker()
    feed(tracker, 0, LIMIT + 60, True)       # напоминание уже было в 45:00
    feed(tracker, LIMIT + 60, LIMIT + 3 * 60, False)  # вышли на 2 минуты
    fired = feed(tracker, LIMIT + 3 * 60, LIMIT + 10 * 60, True)
    assert fired == [LIMIT + REMIND]  # вернулись, сессия та же, напоминание по графику


def test_gap_in_observations_counts_as_break():
    # Ноутбук спал: наблюдений не было дольше перерыва, потом вы снова за столом.
    tracker = make_tracker()
    feed(tracker, 0, 40 * 60, True)
    tracker.update(40 * 60 + BREAK + 1, True)
    assert tracker.sitting_for(40 * 60 + BREAK + 1) == 0


def test_not_sitting_before_first_sighting():
    tracker = make_tracker()
    assert tracker.update(0, False) is False
    assert tracker.sitting_for(0) is None
    assert tracker.away_for(0) is None


@pytest.mark.parametrize(
    "seconds,expected",
    [(0, "00:00"), (65, "01:05"), (3599, "59:59"), (3661, "1:01:01"), (-5, "00:00")],
)
def test_format_duration(seconds, expected):
    assert sit_reminder.format_duration(seconds) == expected


def test_notify_passes_text_as_argv_on_macos(monkeypatch):
    calls = []
    monkeypatch.setattr(sit_reminder.sys, "platform", "darwin")
    monkeypatch.setattr(sit_reminder.subprocess, "run", lambda cmd, **kw: calls.append(cmd))
    sit_reminder.notify('Ti"tle', 'He said "go"', say=True)
    osascript, say = calls
    assert osascript[0] == "osascript"
    assert osascript[-2:] == ['Ti"tle', 'He said "go"']  # не вклеено в скрипт
    assert say[:3] == ["say", "-v", "Milena"]


def test_vendored_detector_sees_nobody_in_blank_frame():
    pytest.importorskip("mediapipe")
    import numpy as np

    step_away = sit_reminder.load_step_away()
    monitor = step_away.PresenceMonitor()
    blank = np.zeros((480, 640, 3), dtype=np.uint8)
    with step_away.mp.solutions.face_detection.FaceDetection(
        model_selection=0, min_detection_confidence=step_away.MIN_DETECTION_CONFIDENCE
    ) as detector:
        present, boxes = monitor._detect_face(detector, blank)
    assert present is False and boxes == []
