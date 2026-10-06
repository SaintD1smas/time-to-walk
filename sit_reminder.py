"""Мягкое напоминание «пора пройтись».

Смотрит через камеру MacBook, сидите ли вы за столом, и если вы сидите
дольше лимита без настоящего перерыва, присылает уведомление (и повторяет его,
пока вы не встанете).

Детекция присутствия (камера, MediaPipe, сглаживание кадров) взята из проекта
Step-Away (MIT), лежит в vendor/step_away/main.py без изменений. Здесь только
подсчёт времени и уведомления: никакой блокировки экрана и оверлеев.
"""

import argparse
import importlib.util
import shutil
import subprocess
import sys
import time
from pathlib import Path

VENDOR_MAIN = Path(__file__).parent / "vendor" / "step_away" / "main.py"

DEFAULT_LIMIT_MIN = 45
DEFAULT_BREAK_MIN = 5
DEFAULT_REMIND_EVERY_MIN = 5
LOOP_SECONDS = 1.0


def load_step_away():
    spec = importlib.util.spec_from_file_location("step_away", VENDOR_MAIN)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class SitTracker:
    """Считает, как долго вы сидите без перерыва.

    Перерыв засчитывается, только если вас не было break_s подряд: короткие
    «отвернулся / нагнулся за чем-то» сессию не сбрасывают. Время передаётся
    снаружи, поэтому логику можно проверять без камеры.
    """

    def __init__(self, limit_s, break_s, remind_every_s):
        self.limit_s = limit_s
        self.break_s = break_s
        self.remind_every_s = remind_every_s
        self.sitting_since = None
        self.last_seen = None
        self.last_reminder = None

    def sitting_for(self, now):
        return None if self.sitting_since is None else now - self.sitting_since

    def away_for(self, now):
        return None if self.last_seen is None else now - self.last_seen

    def update(self, now, present):
        """Учесть очередное наблюдение. True, если пора напомнить."""
        # Долгое отсутствие наблюдений (сон ноутбука) тоже считается перерывом.
        if self.last_seen is not None and now - self.last_seen >= self.break_s:
            self.sitting_since = None
            self.last_reminder = None

        if not present:
            return False  # встали: напоминать уже некому

        self.last_seen = now
        if self.sitting_since is None:
            self.sitting_since = now

        if now - self.sitting_since < self.limit_s:
            return False
        if self.last_reminder is None or now - self.last_reminder >= self.remind_every_s:
            self.last_reminder = now
            return True
        return False


def format_duration(seconds):
    seconds = max(0, int(seconds))
    hours, rest = divmod(seconds, 3600)
    minutes, secs = divmod(rest, 60)
    return f"{hours}:{minutes:02d}:{secs:02d}" if hours else f"{minutes:02d}:{secs:02d}"


def notify(title, message, say=False):
    """Уведомление macOS со звуком; вне macOS откат на notify-send / print."""
    if sys.platform == "darwin":
        # Текст передаётся аргументами, а не склеивается в скрипт: кавычки безопасны.
        subprocess.run(
            [
                "osascript",
                "-e", "on run argv",
                "-e", 'display notification (item 2 of argv) with title (item 1 of argv) sound name "Glass"',
                "-e", "end run",
                title,
                message,
            ],
            capture_output=True,
        )
        if say:
            subprocess.run(["say", "-v", "Milena", message], capture_output=True)
    elif shutil.which("notify-send"):
        subprocess.run(["notify-send", title, message], capture_output=True)
    else:
        print(f"\n*** {title}: {message}")


def reminder_text(sitting_s, break_min):
    return f"Вы сидите уже {int(sitting_s // 60)} мин. Встаньте и пройдитесь минут {break_min:g}."


def is_present(step_away, monitor):
    """Лицо в кадре или недавний ввод с клавиатуры/мыши (сидите, но вне кадра)."""
    if monitor.face_present:
        return True
    idle = step_away._input_idle_seconds()
    return idle is not None and idle < step_away.INPUT_ACTIVITY_GRACE_SECONDS


def status_line(tracker, now):
    sitting = tracker.sitting_for(now)
    if sitting is None:
        return "Вас нет за столом. Таймер сидения не идёт."
    away = tracker.away_for(now)
    left = tracker.limit_s - sitting
    line = f"Сидите: {format_duration(sitting)}"
    line += f" | до напоминания: {format_duration(left)}" if left > 0 else " | пора пройтись!"
    if away is not None and away >= 10:
        line += f" | вне стола {format_duration(away)} (перерыв через {format_duration(tracker.break_s - away)})"
    return line


def parse_args(argv):
    parser = argparse.ArgumentParser(description="Напоминание пройтись, если долго сидите")
    parser.add_argument("--limit", type=float, default=DEFAULT_LIMIT_MIN,
                        help="сколько минут можно сидеть подряд (по умолчанию %(default)s)")
    parser.add_argument("--break-min", type=float, default=DEFAULT_BREAK_MIN,
                        help="сколько минут вне стола считается перерывом (по умолчанию %(default)s)")
    parser.add_argument("--remind-every", type=float, default=DEFAULT_REMIND_EVERY_MIN,
                        help="как часто повторять напоминание, пока сидите (по умолчанию %(default)s мин)")
    parser.add_argument("--say", action="store_true", help="произносить напоминание голосом (macOS, Milena)")
    parser.add_argument("--debug", action="store_true", help="печатать результат каждой проверки; кадры камеры сохраняются в .debug_frames/")
    parser.add_argument("--doctor", action="store_true", help="проверить камеру, модель и разрешения")
    parser.add_argument("--test-notify", action="store_true", help="показать тестовое уведомление и выйти")
    return parser.parse_args(argv)


def run(args, step_away):
    tracker = SitTracker(args.limit * 60, args.break_min * 60, args.remind_every * 60)
    monitor = step_away.PresenceMonitor(debug=args.debug)
    monitor.start()
    print(f"Слежу за камерой. Лимит {args.limit:g} мин, перерыв от {args.break_min:g} мин. Ctrl+C: выход.")
    try:
        while monitor.is_alive():
            now = time.time()
            # Пока камера не собрала хотя бы пару кадров, вердикту верить рано.
            present = is_present(step_away, monitor)
            if (monitor.vote.settled or present) and tracker.update(now, present):
                notify("Пора пройтись", reminder_text(tracker.sitting_for(now), args.break_min), args.say)
            print("\r" + status_line(tracker, now).ljust(100), end="", flush=True)
            time.sleep(LOOP_SECONDS)
    except KeyboardInterrupt:
        pass
    finally:
        monitor.stop()
        monitor.join(timeout=step_away.CHECK_INTERVAL_SECONDS * 2)
    print()
    if monitor.error:
        print(f"Остановлено: {monitor.error}")
        return 1
    return 0


def main(argv=None):
    args = parse_args(argv)
    if args.test_notify:
        notify("Пора пройтись", "Тестовое уведомление: если вы это видите, всё работает.", args.say)
        return 0
    step_away = load_step_away()
    if args.doctor:
        return step_away.run_doctor()
    return run(args, step_away)


if __name__ == "__main__":
    sys.exit(main())
