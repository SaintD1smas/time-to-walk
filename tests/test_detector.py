"""Проверки на настоящем детекторе (MediaPipe) с подставной камерой. Без mediapipe пропускаются."""

import re
import time
from pathlib import Path

import numpy as np
import pytest

pytest.importorskip("mediapipe")
cv2 = pytest.importorskip("cv2")

import sit_reminder as sr  # noqa: E402

FACE = Path(__file__).parent / "fixtures" / "face.jpg"


class FakeCap:
    def __init__(self, source):
        self.source = source

    def read(self):
        frame = self.source["frame"]
        return (frame is not None), (None if frame is None else frame.copy())

    def release(self):
        pass


@pytest.fixture(scope="module")
def step_away():
    return sr.load_step_away()


@pytest.fixture
def face():
    return cv2.imread(str(FACE))


def wait_for(condition, timeout=30):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if condition():
            return True
        time.sleep(0.05)
    return False


def small_face_frame(face, share, at_y=0.5):
    """Кадр 1280x720, где лицо занимает указанную долю ширины (в исходнике оно 95 из 512 пикселей)."""
    scale = share * 1280 / 95
    resized = cv2.resize(face, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    canvas = np.full((720, 1280, 3), 90, dtype=np.uint8)
    cx, cy = int((177 + 47.5) * scale), int((82 + 47.5) * scale)
    x0, y0 = 640 - cx, int(at_y * 720) - cy
    h, w = resized.shape[:2]
    xs, ys = max(0, x0), max(0, y0)
    xe, ye = min(1280, x0 + w), min(720, y0 + h)
    canvas[ys:ye, xs:xe] = resized[ys - y0:ye - y0, xs - x0:xe - x0]
    return canvas


def test_vendored_monitor_follows_the_face(step_away, face, monkeypatch):
    source = {"frame": small_face_frame(face, 0.19)}  # лицо на обычной высоте: в исходнике фото оно высоко и считалось бы «стоите»
    monkeypatch.setattr(step_away, "open_camera", lambda index: FakeCap(source))
    monkeypatch.setattr(step_away, "CHECK_INTERVAL_SECONDS", 0.05)
    monitor = step_away.PresenceMonitor()
    monitor.start()
    try:
        assert wait_for(lambda: monitor.vote.settled and monitor.face_present), "лицо на кадре не найдено"
        source["frame"] = np.zeros_like(source["frame"])
        assert wait_for(lambda: not monitor.face_present), "пустой кадр не засчитан как «вас нет»"
    finally:
        monitor.stop()
        monitor.join(timeout=10)
    assert monitor.error is None


def run_monitor(step_away, monkeypatch, frame, desk_share):
    """Запускает настоящий монитор на подставной камере; возвращает его остановленным."""
    monkeypatch.setattr(step_away, "open_camera", lambda index: FakeCap({"frame": frame}))
    monkeypatch.setattr(step_away, "CHECK_INTERVAL_SECONDS", 0.05)
    monitor = step_away.PresenceMonitor(desk_share=desk_share)
    monitor.start()
    try:
        assert wait_for(lambda: monitor.vote.settled and monitor.face_share > 0, timeout=30), "лицо вообще не найдено"
        time.sleep(0.4)  # пусть окно голосования заполнится
    finally:
        monitor.stop()
        monitor.join(timeout=10)
    return monitor


def test_motion_score_survives_a_camera_that_changes_its_frame_size(step_away):
    # Было: ValueError (120,160) vs (90,160) в engine.log, когда камера перешла с 4:3 на 16:9.
    import numpy as np

    monitor = step_away.PresenceMonitor()
    assert monitor._motion_score(np.zeros((480, 640, 3), dtype="uint8")) == 0.0
    assert monitor._motion_score(np.zeros((360, 640, 3), dtype="uint8")) == 0.0
    assert monitor._motion_score(np.full((360, 640, 3), 10, dtype="uint8")) > 0


def test_far_range_monitor_sees_a_face_the_short_range_model_misses(step_away, face, monkeypatch):
    # Лицо на 10% ширины кадра: короткая модель из исходного Step-Away его уже не видит, дальняя видит.
    monitor = run_monitor(step_away, monkeypatch, small_face_frame(face, 0.10), desk_share=0.08)
    assert monitor.face_present
    assert 0.07 < monitor.face_share < 0.15


def test_far_range_monitor_knows_how_far_you_are_and_ignores_faces_beyond_the_desk(step_away, face, monkeypatch):
    # Лицо на 7% ширины кадра, а за столом считается от 9%: человек в комнате, но не за столом.
    monitor = run_monitor(step_away, monkeypatch, small_face_frame(face, 0.07), desk_share=0.09)
    assert not monitor.face_present                       # слишком далеко: за стол не засчитывается
    assert 0.05 < monitor.face_share < 0.09               # но расстояние программа знает


def test_far_range_monitor_does_not_count_a_standing_face_as_sitting(step_away, face, monkeypatch):
    # Лицо высоко в кадре (вы встали у стола) не засчитывается за столом, на обычной высоте засчитывается.
    standing = run_monitor(step_away, monkeypatch, small_face_frame(face, 0.14, at_y=0.2), desk_share=0.09)
    assert not standing.face_present and standing.upright
    assert standing.face_share > 0.1                      # лицо при этом видно
    sitting = run_monitor(step_away, monkeypatch, small_face_frame(face, 0.14, at_y=0.5), desk_share=0.09)
    assert sitting.face_present and not sitting.upright


def test_far_range_monitor_forgets_the_distance_when_nobody_is_there(step_away, face, monkeypatch):
    source = {"frame": face}
    monkeypatch.setattr(step_away, "open_camera", lambda index: FakeCap(source))
    monkeypatch.setattr(step_away, "CHECK_INTERVAL_SECONDS", 0.05)
    monitor = step_away.PresenceMonitor(desk_share=0.08)
    monitor.start()
    try:
        assert wait_for(lambda: monitor.face_share > 0, timeout=30)
        source["frame"] = np.zeros_like(face)
        assert wait_for(lambda: monitor.face_share == 0), "расстояние осталось от прошлого кадра"
    finally:
        monitor.stop()
        monitor.join(timeout=10)


def run_doctor(step_away, monkeypatch, frame, *argv):
    monkeypatch.setattr(step_away, "open_camera", lambda index: FakeCap({"frame": frame}))
    lines = []
    code = sr.doctor(sr.parse_args(list(argv)), step_away, out=lines.append, sleep=lambda s: None)
    return code, "\n".join(lines)


def test_doctor_reports_how_much_of_the_frame_the_face_takes_and_how_far_you_are(step_away, face, monkeypatch):
    code, text = run_doctor(step_away, monkeypatch, small_face_frame(face, 0.19))
    assert code == 0
    assert re.search(r"Обличчя\s+: знайдено, займає \d+% ширини кадру, це приблизно \d+ см до камери", text)
    assert "Поріг «за столом» 130 см" in text and "запас ×" in text
    assert text.count("OK") >= 1 and "НА МЕЖІ" not in text


def test_doctor_warns_when_the_face_is_close_to_the_desk_limit(step_away, face, monkeypatch):
    # Лицо на ~10% кадра: примерно 105-115 см, порог 130 см: ещё за столом, но запас меньше 1.25.
    code, text = run_doctor(step_away, monkeypatch, small_face_frame(face, 0.09))
    assert code == 0
    assert "знайдено, займає" in text and "НА МЕЖІ" in text


def test_doctor_says_when_you_are_too_far_to_count_as_sitting(step_away, face, monkeypatch):
    code, text = run_doctor(step_away, monkeypatch, small_face_frame(face, 0.07))
    assert code == 0
    assert "знайдено, але далеко" in text and "--desk-cm" in text


def test_doctor_respects_a_custom_desk_distance(step_away, face, monkeypatch):
    code, text = run_doctor(step_away, monkeypatch, small_face_frame(face, 0.07), "--desk-cm", "250")
    assert "Поріг «за столом» 250 см" in text and "знайдено, але далеко" not in text


def test_doctor_says_so_when_there_is_no_face(step_away, face, monkeypatch):
    code, text = run_doctor(step_away, monkeypatch, np.zeros_like(face))
    assert code == 0
    assert "не знайдено" in text


def test_doctor_reports_a_camera_that_cannot_be_opened(step_away, monkeypatch):
    def broken(index):
        raise RuntimeError("Could not open camera 0.")

    monkeypatch.setattr(step_away, "open_camera", broken)
    lines = []
    code = sr.doctor(sr.parse_args([]), step_away, out=lines.append, sleep=lambda s: None)
    assert code == 1
    text = "\n".join(lines)
    assert "--camera 1" in text
    assert "Конфіденційність" in text and "запустіть знову" in text  # первый запуск: macOS спрашивает про камеру уже после сбоя


def test_doctor_reports_a_camera_without_frames(step_away, monkeypatch):
    code, text = run_doctor(step_away, monkeypatch, None)
    assert code == 1
    assert "НЕМАЄ КАДРІВ" in text


def doctor_with_notification(step_away, face, monkeypatch, outcome):
    asked = []
    monkeypatch.setattr(sr, "notify_outcome", lambda title, message, prompt=False: asked.append(prompt) or outcome)
    code, text = run_doctor(step_away, monkeypatch, face)
    return code, text, asked


def test_doctor_asks_the_notifier_for_permission(step_away, face, monkeypatch):
    code, text, asked = doctor_with_notification(step_away, face, monkeypatch, "delivered")
    assert code == 0 and asked == [True]  # --doctor запускают руками: можно показать системный запрос
    assert re.search(r"Сповіщення\s+: надіслано від імені «Час пройтись»", text)


@pytest.mark.parametrize("outcome,code,advice", [
    ("denied", 1, "Дозволити сповіщення"),
    ("no-banner", 1, "«Банери»"),
    ("timeout", 1, "натисніть «Дозволити»"),
    ("not-determined", 1, "--test-notify"),
    ("osascript-failed", 1, "notifier/build.sh"),
    ("osascript-ok", 0, "notifier/build.sh"),  # неизвестно, показано ли: код 0, но совет собрать приложение есть
    ("error: сбой", 1, "notifier/build.sh"),
])
def test_doctor_names_the_fix_for_every_notification_outcome(step_away, face, monkeypatch, outcome, code, advice):
    got_code, text, _ = doctor_with_notification(step_away, face, monkeypatch, outcome)
    assert got_code == code
    assert advice in text


def test_doctor_shows_the_card_for_a_moment_when_it_is_built(step_away, face, monkeypatch):
    calls = []

    class FakeCardWindow:
        @staticmethod
        def available():
            return True

        def show(self, title, body, footer="", progress=None):
            calls.append("show")

        def finish(self, title, body):
            calls.append("finish")

    monkeypatch.setattr(sr, "CardWindow", FakeCardWindow)
    code, text = run_doctor(step_away, monkeypatch, face)
    assert calls == ["show", "finish"]
    assert re.search(r"Картка\s+: показано", text) and "ви її бачили" in text


def test_doctor_says_how_to_get_the_card(step_away, face, monkeypatch):
    monkeypatch.setattr(sr.CardWindow, "available", staticmethod(lambda: False))
    code, text = run_doctor(step_away, monkeypatch, face)
    assert re.search(r"Картка\s+: не зібрано", text) and "notifier/build.sh" in text


def test_doctor_never_touches_system_events(step_away, face, monkeypatch):
    # Чужой --doctor спрашивал Accessibility через System Events: лишнее разрешение для нас.
    from types import SimpleNamespace

    calls = []
    monkeypatch.setattr(sr.sys, "platform", "darwin")
    monkeypatch.setattr(sr.subprocess, "run", lambda cmd, **kw: calls.append(cmd) or SimpleNamespace(returncode=0, stderr=""))
    monkeypatch.setattr(sr, "mic_in_use", lambda: None)
    code, _ = run_doctor(step_away, monkeypatch, face)
    assert code == 0
    assert calls, "уведомление должно было уйти через osascript"
    assert all("System Events" not in " ".join(cmd) for cmd in calls)


def test_doctor_says_when_the_face_is_so_high_that_it_counts_as_standing(step_away, face, monkeypatch):
    code, text = run_doctor(step_away, monkeypatch, small_face_frame(face, 0.14, at_y=0.2))
    assert "високо в кадрі" in text and "стоїте" in text


def test_doctor_speaks_english_by_default(step_away, face, monkeypatch):
    import l10n

    monkeypatch.delenv("PORA_LANG", raising=False)
    l10n.set_language(None)
    monkeypatch.setattr(step_away, "open_camera", lambda index: FakeCap({"frame": face}))
    lines = []
    code = sr.doctor(sr.parse_args([]), step_away, out=lines.append, sleep=lambda s: None)
    text = "\n".join(lines)
    assert code == 0
    assert text.startswith("Diagnostics")
    assert re.search(r"Face\s+: found, takes \d+% of the frame width, about \d+ cm from the camera", text)
    assert "Everything needed works." in text
    assert not re.search(r"[А-Яа-яІіЇїЄєҐґ]", text.replace("Час пройтись", ""))
