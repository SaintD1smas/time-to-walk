import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


@pytest.fixture(autouse=True)
def ukrainian_unless_told_otherwise(monkeypatch):
    """Большинство тестов написано против украинских текстов (так программа говорила до перевода). Английский по
    умолчанию и выбор языка проверяет tests/test_l10n.py: он сам убирает эту переменную."""
    import l10n

    monkeypatch.setenv("PORA_LANG", "uk")
    l10n.set_language("uk")
    yield
    l10n.set_language(None)


@pytest.fixture(autouse=True)
def no_real_notifications(monkeypatch, tmp_path):
    """Тесты не показывают настоящих уведомлений и окон, даже если приложение-уведомитель у вас собрано.

    Тесты, которым нужны свои подмены subprocess, ставят их поверх этих."""
    import sit_reminder as sr

    monkeypatch.setattr(sr, "NOTIFIER_APP", tmp_path / "нет-приложения.app")
    monkeypatch.setattr(sr, "LOCK_FILE", tmp_path / "engine.lock")  # не мешать настоящему движку, который у вас может работать
    real_run, real_popen = subprocess.run, subprocess.Popen

    def run(command, *args, **kwargs):
        if command and command[0] in ("osascript", "open"):
            return SimpleNamespace(returncode=0, stdout="", stderr="")
        return real_run(command, *args, **kwargs)

    def popen(command, *args, **kwargs):
        if command and command[0] == "osascript":
            return SimpleNamespace()
        return real_popen(command, *args, **kwargs)

    monkeypatch.setattr(subprocess, "run", run)
    monkeypatch.setattr(subprocess, "Popen", popen)
