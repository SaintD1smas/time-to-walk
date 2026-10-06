"""Мягкое напоминание «пора пройтись».

Смотрит через камеру MacBook, сидите ли вы за столом, и если вы сидите
дольше лимита без настоящего перерыва, присылает уведомление (и повторяет его,
пока вы не встанете). На звонках молчит.

Детекция присутствия (камера, MediaPipe, сглаживание кадров) взята из проекта
Step-Away (MIT), лежит в vendor/step_away/main.py без изменений. Здесь только
подсчёт времени, звонки и уведомления: никакой блокировки экрана и оверлеев.

Автор: SaintD1smas (https://github.com/SaintD1smas)
"""

import argparse
import ctypes
import ctypes.util
import functools
import importlib.util
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional

AUTHOR = "SaintD1smas"
AUTHOR_URL = "https://github.com/SaintD1smas"
VERSION = "0.2"
VENDOR_MAIN = Path(__file__).parent / "vendor" / "step_away" / "main.py"

DEFAULT_LIMIT_MIN = 45
DEFAULT_BREAK_MIN = 5
DEFAULT_REMIND_EVERY_MIN = 5
DEFAULT_BREAK_WINDOW_MIN = 15
DEFAULT_AFTER_CALL_MIN = 2
LOOP_SECONDS = 1.0
MIN_AWAY_S = 60.0       # отлучка короче не считается: взгляд вниз, наклонились за чем-то
GAP_S = 20.0            # дольше без наблюдений: ноутбук спал, вас не было за столом
RETRY_MIN_S = 5.0       # через сколько пробовать снова, если камера пропала
RETRY_MAX_S = 60.0
FACE_WIDTH_WARN = 0.16  # измеренная рамка уже не бывает меньше ~15%: чем ближе к ней, тем ближе граница видимости


def load_step_away():
    spec = importlib.util.spec_from_file_location("step_away", VENDOR_MAIN)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class SitTracker:
    """Считает время сидения и перерывы.

    Время сидения идёт, только пока вы за столом. Отлучка дольше min_away_s ставит
    таймер на паузу (в том числе и её первые секунды), а короче (взгляд вниз,
    наклонились за чем-то) за отлучку не считается вовсе.

    Перерыв засчитывается, когда сумма отлучек дольше min_away_s, закончившихся не
    раньше window_s назад (плюс текущая), дошла до break_s. Так вернувшийся за 10
    секунд до конца перерыва не теряет всё. При window_s=0 нужна одна непрерывная
    отлучка. После перерыва таймер сбрасывается и стартует, когда вас увидят снова.

    Если наблюдений не было дольше gap_s (сон ноутбука), этот промежуток считается
    отлучкой. Время передаётся снаружи, поэтому логику можно проверять без камеры.
    """

    def __init__(self, limit_s, break_s, remind_every_s,
                 window_s=DEFAULT_BREAK_WINDOW_MIN * 60, min_away_s=MIN_AWAY_S, gap_s=GAP_S):
        self.limit_s = limit_s
        self.break_s = break_s
        self.remind_every_s = remind_every_s
        self.window_s = window_s
        self.min_away_s = min(min_away_s, break_s)
        self.gap_s = gap_s
        self.breaks = 0
        self.longest_s = 0.0
        self.last_update = None
        self._reset_session()

    def _reset_session(self):
        self.session_start = None
        self.absent_since = None
        self.paused_s = 0.0
        self.recent = []  # закрытые отлучки (start, end), которые идут в зачёт перерыва
        self.last_reminder = None

    def sitting_for(self, now):
        """Секунды сидения в текущей сессии или None, если сессии нет."""
        if self.session_start is None:
            return None
        paused = self.paused_s
        if self.absent_since is not None and now - self.absent_since >= self.min_away_s:
            paused += now - self.absent_since
        return max(0.0, now - self.session_start - paused)

    def away_for(self, now):
        """Сколько вас нет за столом сейчас (None, если вы на месте или сессии нет)."""
        return None if self.absent_since is None else now - self.absent_since

    def rest_credit(self, now):
        """Сколько отдыха уже набрано для перерыва."""
        credit = sum(end - start for start, end in self.recent)
        if self.absent_since is not None and now - self.absent_since >= self.min_away_s:
            credit += now - self.absent_since
        return credit

    def hold(self, now):
        """Наблюдать нечем (камера недоступна): считаем, что ничего не изменилось.

        Без этого вызова долгая пауза между наблюдениями выглядела бы как сон ноутбука."""
        self.last_update = now

    def update(self, now, present, quiet=False):
        """Учесть наблюдение. True, если пора напомнить (при quiet напоминание не тратится)."""
        prev, self.last_update = self.last_update, now

        if self.session_start is not None:
            if prev is not None and now - prev > self.gap_s and self.absent_since is None:
                self.absent_since = prev  # наблюдений не было (сон): вас не было за столом
            if present:
                self._close_absence(now)
            elif self.absent_since is None:
                self.absent_since = now
            self._prune(now)
            if self.rest_credit(now) >= self.break_s:
                self._finish_break(now)

        if self.session_start is None:
            if present:
                self.session_start = now
            return False

        if not present or quiet or self.sitting_for(now) < self.limit_s:
            return False
        if self.last_reminder is None or now - self.last_reminder >= self.remind_every_s:
            self.last_reminder = now
            return True
        return False

    def _close_absence(self, now):
        if self.absent_since is None:
            return
        if now - self.absent_since >= self.min_away_s:
            self.paused_s += now - self.absent_since
            self.recent.append((self.absent_since, now))
        self.absent_since = None

    def _prune(self, now):
        if self.window_s > 0:
            self.recent = [(s, e) for s, e in self.recent if now - e < self.window_s]
        else:
            self.recent = []

    def _finish_break(self, now):
        self.longest_s = max(self.longest_s, self.sitting_for(now) or 0.0)
        self.breaks += 1
        self._reset_session()


def format_duration(seconds):
    seconds = max(0, int(seconds))
    hours, rest = divmod(seconds, 3600)
    minutes, secs = divmod(rest, 60)
    return f"{hours}:{minutes:02d}:{secs:02d}" if hours else f"{minutes:02d}:{secs:02d}"


def reminder_text(sitting_s, break_min):
    return f"Вы сидите уже {int(sitting_s // 60)} мин. Встаньте и пройдитесь минут {break_min:g}."


def status_line(tracker, now, quiet=False, camera_ok=True):
    sitting = tracker.sitting_for(now)
    if sitting is None:
        line = "Вас нет за столом. Таймер сидения не идёт."
    else:
        left = tracker.limit_s - sitting
        line = f"Сидите: {format_duration(sitting)}"
        line += f" | до напоминания: {format_duration(left)}" if left > 0 else " | пора пройтись!"
        credit = tracker.rest_credit(now)
        away = tracker.away_for(now)
        if credit > 0:
            line += f" | перерыв: {format_duration(credit)} из {format_duration(tracker.break_s)}"
        elif away is not None and away >= 10:
            line += f" | вас нет {format_duration(away)}"
    if quiet:
        line += " | звонок: молчу"
    if not camera_ok:
        line += " | камера: пауза"
    return line


def notify(title, message, say=False):
    """Показать уведомление. True, если система его приняла (вне macOS всегда True)."""
    if sys.platform == "darwin":
        # Текст передаётся аргументами, а не склеивается в скрипт: кавычки безопасны.
        result = subprocess.run(
            [
                "osascript",
                "-e", "on run argv",
                "-e", 'display notification (item 2 of argv) with title (item 1 of argv) sound name "Glass"',
                "-e", "end run",
                title,
                message,
            ],
            capture_output=True,
            text=True,
        )
        ok = result.returncode == 0
        if not ok:
            # Уведомления недоступны: показываем окно, чтобы напоминание не пропало молча.
            subprocess.Popen(
                [
                    "osascript",
                    "-e", "on run argv",
                    "-e", "display alert (item 1 of argv) message (item 2 of argv) giving up after 60",
                    "-e", "end run",
                    title,
                    message,
                ],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        if say:
            subprocess.run(["say", "-v", "Milena", message], capture_output=True)
        return ok
    if shutil.which("notify-send"):
        subprocess.run(["notify-send", title, message], capture_output=True)
    else:
        print(f"\n*** {title}: {message}")
    return True


def _fourcc(code):
    return int.from_bytes(code.encode("ascii"), "big")


class _PropertyAddress(ctypes.Structure):
    _fields_ = [("selector", ctypes.c_uint32), ("scope", ctypes.c_uint32), ("element", ctypes.c_uint32)]


@functools.lru_cache(maxsize=1)
def _coreaudio():
    lib = ctypes.CDLL(ctypes.util.find_library("CoreAudio")
                      or "/System/Library/Frameworks/CoreAudio.framework/CoreAudio")
    lib.AudioObjectGetPropertyData.argtypes = [
        ctypes.c_uint32, ctypes.POINTER(_PropertyAddress), ctypes.c_uint32,
        ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint32), ctypes.c_void_p,
    ]
    lib.AudioObjectGetPropertyData.restype = ctypes.c_int32
    return lib


def _read_uint32(lib, obj, selector):
    address = _PropertyAddress(_fourcc(selector), _fourcc("glob"), 0)
    value = ctypes.c_uint32(0)
    size = ctypes.c_uint32(ctypes.sizeof(value))
    status = lib.AudioObjectGetPropertyData(obj, ctypes.byref(address), 0, None, ctypes.byref(size), ctypes.byref(value))
    return value.value if status == 0 else None


def mic_in_use():
    """Занят ли микрофон каким-то приложением (звонок, диктовка).

    True/False, а если определить не удалось (не macOS, ошибка системы), то None.
    Спрашивает у CoreAudio, запущено ли где-либо устройство ввода по умолчанию.
    """
    if sys.platform != "darwin":
        return None
    try:
        lib = _coreaudio()
        device = _read_uint32(lib, 1, "dIn ")  # объект 1: система; dIn: устройство ввода по умолчанию
        if not device:
            return None
        running = _read_uint32(lib, device, "gone")  # gone: запущено где-либо
        return None if running is None else bool(running)
    except Exception:
        return None


class CallGuard:
    """Решает, когда молчать из-за звонка: пока идёт и ещё after_s секунд после него."""

    def __init__(self, after_s, enabled=True):
        self.after_s = after_s
        self.enabled = enabled
        self.in_call = False
        self.ended_at = None

    def update(self, now, in_call):
        if not self.enabled:
            return False
        if in_call:
            self.in_call, self.ended_at = True, None
            return True
        if self.in_call:
            self.in_call, self.ended_at = False, now
        return self.ended_at is not None and now - self.ended_at < self.after_s


class Console:
    """Строка состояния (только в терминале) и события с отметкой времени."""

    WIDTH = 110

    def __init__(self, stream=None):
        self.stream = stream or sys.stdout
        self.tty = self.stream.isatty()
        self._status_shown = False

    def status(self, text):
        if self.tty:
            print("\r" + text.ljust(self.WIDTH), end="", flush=True, file=self.stream)
            self._status_shown = True

    def event(self, text):
        if self._status_shown:
            print("\r" + " " * self.WIDTH + "\r", end="", file=self.stream)
            self._status_shown = False
        print(f"[{time.strftime('%H:%M:%S')}] {text}", flush=True, file=self.stream)


@dataclass
class Env:
    """Зависимости цикла. Всё необязательное: по умолчанию настоящие, в тестах подменяются."""

    clock: Callable = time.time
    sleep: Callable = time.sleep
    notify: Optional[Callable] = None
    mic: Optional[Callable] = None
    idle: Optional[Callable] = None
    make_monitor: Optional[Callable] = None
    console: Optional[object] = None


class Reminder:
    """Один шаг за другим: опрашивает сигналы, ведёт таймер, напоминает."""

    def __init__(self, args, step_away, env=None):
        env = env or Env()
        self.args = args
        self.sa = step_away
        self.clock = env.clock
        self.sleep = env.sleep
        self.notify_fn = env.notify or notify
        self.mic_fn = env.mic or mic_in_use
        self.idle_fn = env.idle or step_away._input_idle_seconds
        self.make_monitor = env.make_monitor or (
            lambda a: step_away.PresenceMonitor(camera_index=a.camera, debug=a.debug))
        self.console = env.console or Console()
        self.grace = step_away.INPUT_ACTIVITY_GRACE_SECONDS
        self.tracker = SitTracker(args.limit * 60, args.break_min * 60, args.remind_every * 60,
                                  window_s=args.break_window * 60)
        self.calls = CallGuard(args.after_call * 60, enabled=not args.no_call_detect)
        self.monitor = None
        self.next_start = 0.0
        self.backoff = RETRY_MIN_S
        self.ever_ok = False
        self.fatal = None
        self.quiet = False
        self._in_call = False
        self._breaks_seen = 0

    def step(self, now):
        self._ensure_camera(now)
        if self.fatal:
            return
        monitor = self.monitor
        settled = bool(monitor is not None and monitor.vote.settled)
        if settled:
            self.ever_ok, self.backoff = True, RETRY_MIN_S
        face = bool(monitor is not None and monitor.face_present)
        idle = self.idle_fn()
        typing = idle is not None and idle < self.grace
        present = face or typing

        in_call = (not self.args.no_call_detect) and bool(self.mic_fn())
        quiet = self.calls.update(now, in_call)
        self._announce_call(in_call, quiet)

        # Пока камера не собрала пару кадров, вердикту «вас нет» верить рано.
        if settled or typing:
            if self.tracker.update(now, present, quiet=quiet):
                self._remind(now)
        else:
            self.tracker.hold(now)
        if self.tracker.breaks != self._breaks_seen:
            self._breaks_seen = self.tracker.breaks
            self.console.event(f"Перерыв засчитан (всего {self._breaks_seen}). Таймер сидения сброшен.")
        self.console.status(status_line(self.tracker, now, quiet, camera_ok=monitor is not None))

    def _announce_call(self, in_call, quiet):
        if in_call and not self._in_call:
            self.console.event("Звонок начался: напоминания отложены.")
        elif self._in_call and not in_call:
            after = self.args.after_call
            self.console.event(f"Звонок закончился, молчу ещё {after:g} мин." if after > 0 else "Звонок закончился.")
        if self.quiet and not quiet:
            self.console.event("Напоминания снова включены.")
        self._in_call, self.quiet = in_call, quiet

    def _ensure_camera(self, now):
        monitor = self.monitor
        if monitor is not None and not monitor.is_alive():
            reason = monitor.error or "поток камеры остановился"
            self.monitor = None
            if not self.ever_ok:
                # Камера не заработала ни разу: разрешение или не та камера, повтор не поможет.
                self.fatal = f"камера не запустилась: {reason}"
                return
            self.console.event(f"Камера пропала ({reason}). Пробую снова через {self.backoff:g} с.")
            self.next_start = now + self.backoff
            self.backoff = min(self.backoff * 2, RETRY_MAX_S)
        if self.monitor is None and now >= self.next_start:
            self.monitor = self.make_monitor(self.args)
            self.monitor.start()

    def _remind(self, now):
        text = reminder_text(self.tracker.sitting_for(now), self.args.break_min)
        shown = self.notify_fn("Пора пройтись", text, self.args.say)
        self.console.event(text if shown else text + " (уведомления недоступны, показал окно)")

    def close(self):
        if self.monitor is not None:
            self.monitor.stop()
            self.monitor.join(timeout=self.sa.CHECK_INTERVAL_SECONDS * 2)

    def summary(self):
        now = self.clock()
        longest = max(self.tracker.longest_s, self.tracker.sitting_for(now) or 0.0)
        return f"Итог: перерывов засчитано {self.tracker.breaks}, самая долгая сессия {format_duration(longest)}."


def run(args, step_away, env=None):
    app = Reminder(args, step_away, env)
    calls = "" if args.no_call_detect else ", на звонках молчу"
    app.console.event(f"Пора пройтись {VERSION} by {AUTHOR}. Слежу за камерой {args.camera}. Лимит {args.limit:g} мин, перерыв от {args.break_min:g} мин{calls}. Ctrl+C: выход.")
    try:
        while app.fatal is None:
            app.step(app.clock())
            app.sleep(LOOP_SECONDS)
    except KeyboardInterrupt:
        pass
    finally:
        app.close()
    app.console.event(app.summary())
    if app.fatal:
        app.console.event(f"Остановлено: {app.fatal}")
        return 1
    return 0


def doctor(args, step_away, out=print, sleep=time.sleep):
    """Проверка того, что нужно именно этому приложению: камера, модель, лицо, уведомления, звонки."""
    out("Диагностика")
    out(f"  Python    : {sys.version.split()[0]}")
    out(f"  OpenCV    : {step_away.cv2.__version__}")
    out(f"  MediaPipe : {step_away.mp.__version__}")
    failures = 0

    frame = None
    try:
        capture = step_away.open_camera(args.camera)
        for _ in range(10):  # первые кадры часто тёмные: камера подстраивает экспозицию
            grabbed, candidate = capture.read()
            if grabbed:
                frame = candidate
            sleep(0.1)
        capture.release()
        if frame is None:
            out(f"- Камера {args.camera}    : НЕТ КАДРОВ. Разрешите доступ к камере вашему терминалу: "
                "Системные настройки → Конфиденциальность и безопасность → Камера")
            failures += 1
        else:
            out(f"- Камера {args.camera}    : OK, кадры идут ({frame.shape[1]}x{frame.shape[0]})")
    except RuntimeError as error:
        out(f"- Камера {args.camera}    : ОШИБКА. {error} Если у вас несколько камер (iPhone, внешняя), попробуйте --camera 1")
        failures += 1

    if frame is not None:
        try:
            monitor = step_away.PresenceMonitor(camera_index=args.camera)
            with step_away.mp.solutions.face_detection.FaceDetection(
                    model_selection=0, min_detection_confidence=step_away.MIN_DETECTION_CONFIDENCE) as detector:
                found, boxes = monitor._detect_face(detector, frame)
            out("- Модель        : OK, загружается и работает")
            if found:
                share = max(w for _, _, w, _ in boxes) / frame.shape[1]
                verdict = "OK" if share >= FACE_WIDTH_WARN else "НА ГРАНИЦЕ: детектор вот-вот потеряет лицо, сядьте ближе"
                out(f"- Лицо          : найдено, занимает {share:.0%} ширины кадра. {verdict}")
            else:
                out("- Лицо          : не найдено. Сядьте перед камерой как обычно и запустите ещё раз")
        except Exception as error:
            out(f"- Модель        : ОШИБКА. {error}")
            failures += 1

    shown = notify("Пора пройтись", "Проверка: если вы это видите, уведомления работают.")
    out("- Уведомление  : отправлено, проверьте, что вы его увидели" if shown else
        "- Уведомление  : система не приняла, показано окно. Включите уведомления для Script Editor")

    mic = mic_in_use()
    names = {True: "занят другим приложением (звонок или диктовка)", False: "свободен", None: "определить не удалось"}
    out(f"- Микрофон      : {names[mic]}. Зайдите в звонок и запустите ещё раз: должно быть «занят»")

    idle = step_away._input_idle_seconds()
    out("- Ввод          : " + ("не определить" if idle is None else f"{idle:.0f} с с последнего нажатия или движения мыши"))

    out("")
    out(f"Нужно внимание: {failures}." if failures else "Всё необходимое работает.")
    return 1 if failures else 0


def parse_args(argv):
    parser = argparse.ArgumentParser(description="Напоминание пройтись, если долго сидите",
                                     epilog=f"Автор: {AUTHOR} ({AUTHOR_URL})")
    parser.add_argument("--version", action="version", version=f"Пора пройтись {VERSION}, автор {AUTHOR} ({AUTHOR_URL})")
    parser.add_argument("--limit", type=float, default=DEFAULT_LIMIT_MIN,
                        help="сколько минут можно сидеть подряд (по умолчанию %(default)s)")
    parser.add_argument("--break-min", type=float, default=DEFAULT_BREAK_MIN,
                        help="сколько минут вне стола нужно для перерыва (по умолчанию %(default)s)")
    parser.add_argument("--break-window", type=float, default=DEFAULT_BREAK_WINDOW_MIN,
                        help="за сколько минут отлучки складываются в один перерыв, 0: нужен один непрерывный (по умолчанию %(default)s)")
    parser.add_argument("--remind-every", type=float, default=DEFAULT_REMIND_EVERY_MIN,
                        help="как часто повторять напоминание, пока сидите (по умолчанию %(default)s мин)")
    parser.add_argument("--after-call", type=float, default=DEFAULT_AFTER_CALL_MIN,
                        help="сколько минут молчать после звонка (по умолчанию %(default)s)")
    parser.add_argument("--no-call-detect", action="store_true",
                        help="не молчать на звонках (если микрофон занят весь день)")
    parser.add_argument("--camera", type=int, default=0,
                        help="номер камеры; если включилась не та (iPhone, внешняя), попробуйте 1 (по умолчанию %(default)s)")
    parser.add_argument("--say", action="store_true", help="произносить напоминание голосом (macOS, Milena)")
    parser.add_argument("--debug", action="store_true",
                        help="печатать результат каждой проверки; кадры камеры сохраняются в .debug_frames/")
    parser.add_argument("--doctor", action="store_true", help="проверить камеру, модель, уведомления и звонки")
    parser.add_argument("--test-notify", action="store_true", help="показать тестовое уведомление и выйти")
    args = parser.parse_args(argv)
    for name in ("limit", "break_min", "remind_every"):
        if getattr(args, name) <= 0:
            parser.error(f"--{name.replace('_', '-')} должно быть больше нуля")
    return args


def main(argv=None):
    args = parse_args(argv)
    if args.test_notify:
        shown = notify("Пора пройтись", "Тестовое уведомление: если вы это видите, всё работает.", args.say)
        print("Уведомление отправлено." if shown else "Система не приняла уведомление, показано окно.")
        return 0 if shown else 1
    step_away = load_step_away()
    if args.doctor:
        return doctor(args, step_away)
    return run(args, step_away)


if __name__ == "__main__":
    sys.exit(main())
