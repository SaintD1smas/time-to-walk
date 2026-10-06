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


def small_face_frame(face, share):
    """Кадр 1280x720, где лицо занимает указанную долю ширины (в исходнике оно 95 из 512 пикселей)."""
    scale = share * 1280 / 95
    resized = cv2.resize(face, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    canvas = np.full((720, 1280, 3), 90, dtype=np.uint8)
    cx, cy = int((177 + 47.5) * scale), int((82 + 47.5) * scale)
    x0, y0 = 640 - cx, 360 - cy
    h, w = resized.shape[:2]
    xs, ys = max(0, x0), max(0, y0)
    xe, ye = min(1280, x0 + w), min(720, y0 + h)
    canvas[ys:ye, xs:xe] = resized[ys - y0:ye - y0, xs - x0:xe - x0]
    return canvas


def test_vendored_monitor_follows_the_face(step_away, face, monkeypatch):
    source = {"frame": face}
    monkeypatch.setattr(step_away, "open_camera", lambda index: FakeCap(source))
    monkeypatch.setattr(step_away, "CHECK_INTERVAL_SECONDS", 0.05)
    monitor = step_away.PresenceMonitor()
    monitor.start()
    try:
        assert wait_for(lambda: monitor.vote.settled and monitor.face_present), "лицо на кадре не найдено"
        source["frame"] = np.zeros_like(face)
        assert wait_for(lambda: not monitor.face_present), "пустой кадр не засчитан как «вас нет»"
    finally:
        monitor.stop()
        monitor.join(timeout=10)
    assert monitor.error is None


def run_doctor(step_away, monkeypatch, frame, *argv):
    monkeypatch.setattr(step_away, "open_camera", lambda index: FakeCap({"frame": frame}))
    lines = []
    code = sr.doctor(sr.parse_args(list(argv)), step_away, out=lines.append, sleep=lambda s: None)
    return code, "\n".join(lines)


def test_doctor_reports_how_much_of_the_frame_the_face_takes(step_away, face, monkeypatch):
    code, text = run_doctor(step_away, monkeypatch, face)
    assert code == 0
    assert re.search(r"Лицо\s+: найдено, занимает 1[89]% ширины кадра\. OK", text)


def test_doctor_warns_when_the_face_is_close_to_the_detection_limit(step_away, face, monkeypatch):
    # Детектор не сообщает рамку уже ~15% кадра, даже когда лицо заметно мельче: порог выбран по измерениям.
    code, text = run_doctor(step_away, monkeypatch, small_face_frame(face, 0.13))
    assert code == 0
    assert "НА ГРАНИЦЕ" in text


def test_doctor_is_calm_when_the_face_is_comfortably_large(step_away, face, monkeypatch):
    code, text = run_doctor(step_away, monkeypatch, small_face_frame(face, 0.20))
    assert code == 0
    assert "НА ГРАНИЦЕ" not in text and "найдено" in text


def test_doctor_says_so_when_there_is_no_face(step_away, face, monkeypatch):
    code, text = run_doctor(step_away, monkeypatch, np.zeros_like(face))
    assert code == 0
    assert "не найдено" in text


def test_doctor_reports_a_camera_that_cannot_be_opened(step_away, monkeypatch):
    def broken(index):
        raise RuntimeError("Could not open camera 0.")

    monkeypatch.setattr(step_away, "open_camera", broken)
    lines = []
    code = sr.doctor(sr.parse_args([]), step_away, out=lines.append, sleep=lambda s: None)
    assert code == 1
    assert "--camera 1" in "\n".join(lines)


def test_doctor_reports_a_camera_without_frames(step_away, monkeypatch):
    code, text = run_doctor(step_away, monkeypatch, None)
    assert code == 1
    assert "НЕТ КАДРОВ" in text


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
