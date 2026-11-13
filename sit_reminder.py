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
import base64
import ctypes
import ctypes.util
import fcntl
import functools
import importlib.util
import json
import math
import os
import queue
import random
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional

AUTHOR = "SaintD1smas"
AUTHOR_URL = "https://github.com/SaintD1smas"
VERSION = "0.2"
VENDOR_MAIN = Path(__file__).parent / "vendor" / "step_away" / "main.py"
APP_NAME = "Час пройтись.app"


def find_notifier_app(env=None, folders=None, fallback=None):
    """Где лежит приложение «Час пройтись»: его задаёт хозяин (PORA_APP), иначе /Applications, ~/Applications, а потом
    папка сборки в проекте (./notifier/build.sh). Если нигде нет, возвращается путь в проекте: приложения просто нет."""
    env = os.environ if env is None else env
    if env.get("PORA_APP"):
        return Path(env["PORA_APP"])
    folders = folders if folders is not None else [Path("/Applications"), Path.home() / "Applications"]
    for folder in folders:
        if (Path(folder) / APP_NAME).exists():
            return Path(folder) / APP_NAME
    return fallback or Path(__file__).parent / "notifier" / ".build" / APP_NAME


LOCK_FILE = Path.home() / "Library" / "Application Support" / "Час пройтись" / "engine.lock"
SESSION_FILE = LOCK_FILE.with_name("session.json")  # таймер сидения переживает перезапуск движка
SESSION_SAVE_S = 10  # как часто сохранять: после аварийного завершения теряется не больше этого
NOTIFIER_APP = find_notifier_app()  # ./notifier/build.sh собирает в проект, ./notifier/build.sh --install кладёт в /Applications

DEFAULT_LIMIT_MIN = 45
DEFAULT_BREAK_MIN = 5
DEFAULT_REMIND_EVERY_MIN = 5
DEFAULT_BREAK_WINDOW_MIN = 15
DEFAULT_AFTER_CALL_MIN = 2
DEFAULT_GROW_AFTER_MIN = 10
LOOP_SECONDS = 1.0
MIN_AWAY_S = 60.0       # отлучка короче не считается: взгляд вниз, наклонились за чем-то
GAP_S = 20.0            # дольше без наблюдений: ноутбук спал, вас не было за столом
RETRY_MIN_S = 5.0       # через сколько пробовать снова, если камера пропала
RETRY_MAX_S = 60.0
FACE_CM = 14.0          # ширина лица взрослого, примерно: по ней и углу обзора камеры оценивается расстояние
CAMERA_FOV_DEG = 63.0   # горизонтальный угол обзора камеры MacBook, примерно
DESK_CM = 130           # дальше этого расстояния до камеры считаем, что вы не за столом (в комнате, но не сидите)
GROW_STEP = 0.1   # на сколько карточка крупнее с каждой ступенью (--grow-after минут игнорирования)
GROW_MAX = 1.8    # выше не растёт
BREAK_IDEAS = (
    "Ідея: випийте склянку води.",
    "Ідея: потягніться, руки вгору, плечі назад.",
    "Ідея: підійдіть до вікна й подивіться вдалину.",
    "Ідея: пройдіться до кухні й назад.",
    "Ідея: зробіть 10 присідань, не поспішаючи.",
    "Ідея: покрутіть плечима назад і вперед по 10 разів.",
    "Ідея: підніміться сходами на поверх і спустіться.",
    "Ідея: розімніть шию: нахили вліво, вправо, вперед.",
    "Ідея: 20 секунд дивіться вдалину й поморгайте.",
    "Ідея: вийдіть на балкон чи подвір’я й вдихніть свіже повітря.",
    "Ідея: постійте хвилину біля вікна, розправивши спину.",
    "Ідея: зробіть чай чи каву, але не за столом.",
    "Ідея: потягніть зап’ястя: долоні вперед, потім до себе.",
    "Ідея: 10 разів підніміться на носки.",
    "Ідея: відпишіть другові чи рідним, стоячи.",
    "Ідея: п’ять глибоких вдихів: повільно вдих, довгий видих.",
    "Ідея: пройдіться по кімнатах і провітріть одну з них.",
    "Ідея: зробіть кілька нахилів до носків, коліна не напружуйте.",
    "Ідея: помийте руки й обличчя прохолодною водою.",
    "Ідея: поговоріть по телефону на ногах, ходячи по кімнаті.",
    "Ідея: покрутіть тулубом: руки на поясі, кола в обидва боки.",
    "Ідея: з’їжте фрукт чи горіхи на кухні, не за комп’ютером.",
    "Ідея: потріть долоні, прикрийте ними очі на пів хвилини.",
    "Ідея: зробіть випади: по 8 на кожну ногу.",
    "Ідея: постійте біля стіни: спина, плечі й потилиця торкаються її.",
    "Ідея: полийте квіти чи приберіть щось на полиці.",
    "Ідея: обійдіть квартиру чи офіс по колу.",
    "Ідея: потягніть стегна: стоячи, підтягніть п’яту до сідниці.",
    "Ідея: зробіть 10 віджимань від стіни.",
    "Ідея: потягніться: сплетіть пальці й підніміть руки над головою.",
    "Ідея: обіпріться на підвіконня й розімніть литки.",
    "Ідея: зробіть кілька кіл тазом, руки на поясі.",
    "Ідея: розімніть кисті: стисніть кулаки й розтисніть 10 разів.",
    "Ідея: поверніть голову вліво й вправо, затримуючись на 5 секунд.",
    "Ідея: притисніть підборіддя до грудей і повільно підніміть голову.",
    "Ідея: зведіть лопатки разом і потримайте 5 секунд.",
    "Ідея: потягніть боки: нахили вбік з піднятою рукою.",
    "Ідея: постійте на одній нозі пів хвилини, потім на іншій.",
    "Ідея: пройдіться на носках до кухні й назад.",
    "Ідея: пройдіться на п’ятах по коридору.",
    "Ідея: зробіть 15 підйомів колін до грудей на місці.",
    "Ідея: потрусіть руками й ногами, ніби скидаєте напругу.",
    "Ідея: зробіть дихання животом: 5 повільних вдихів.",
    "Ідея: налийте собі води й випийте її біля вікна.",
    "Ідея: зробіть кілька ковтків теплого чаю, стоячи.",
    "Ідея: подивіться на найдальший предмет за вікном.",
    "Ідея: подивіться вліво, вправо, вгору й вниз, не рухаючи головою.",
    "Ідея: заплющте очі на 20 секунд і розслабте обличчя.",
    "Ідея: поморгайте швидко 10 разів, потім розплющте очі широко.",
    "Ідея: масажуйте скроні кінчиками пальців пів хвилини.",
    "Ідея: розімніть шию й плечі долонями.",
    "Ідея: потріть вуха й потилицю, щоб розігнати кров.",
    "Ідея: зробіть самомасаж долонь: великим пальцем по центру долоні.",
    "Ідея: витягніть руки вперед і потягніть пальці на себе.",
    "Ідея: зробіть планку на 20 секунд.",
    "Ідея: зробіть 10 присідань з паузою внизу.",
    "Ідея: зробіть 8 випадів уперед на кожну ногу.",
    "Ідея: пострибайте на місці пів хвилини.",
    "Ідея: зробіть кілька потягувань, як після сну.",
    "Ідея: станьте біля дверного косяка й розкрийте груди, упершись руками.",
    "Ідея: підніміться на носки й повільно опустіться 15 разів.",
    "Ідея: поставте ногу на стілець і потягніться до неї.",
    "Ідея: потягніть передпліччя: долоня вгору, пальці вниз.",
    "Ідея: прогуляйтеся до найближчого магазину за дрібницею.",
    "Ідея: вийдіть на вулицю хоча б на 3 хвилини.",
    "Ідея: обійдіть будинок чи квартал по колу.",
    "Ідея: підніміться й спустіться по сходах двічі.",
    "Ідея: пройдіться, розмовляючи вголос про те, що плануєте далі.",
    "Ідея: зателефонуйте комусь і поговоріть, ходячи по кімнаті.",
    "Ідея: напишіть голосове повідомлення, ходячи по кімнаті.",
    "Ідея: складіть список трьох справ на день, стоячи біля вікна.",
    "Ідея: запишіть одну думку, що крутиться в голові, на папері.",
    "Ідея: приберіть зі столу те, що зайве.",
    "Ідея: протріть екран і клавіатуру.",
    "Ідея: полийте рослини чи протріть листя.",
    "Ідея: розвісьте чи складіть одяг.",
    "Ідея: помийте чашку, з якої п’єте.",
    "Ідея: винесіть сміття чи сортування, якщо воно накопичилось.",
    "Ідея: з’їжте щось легке: яблуко, банан або горіхи.",
    "Ідея: зробіть воду з лимоном чи м’ятою.",
    "Ідея: перекусіть біля вікна, а не за комп’ютером.",
    "Ідея: послухайте одну улюблену пісню, стоячи й погойдуючись.",
    "Ідея: потанцюйте під пісню, поки вона грає.",
    "Ідея: постійте босоніж на підлозі й відчуйте опору.",
    "Ідея: перенесіть вагу з п’ят на носки кілька разів.",
    "Ідея: відчиніть вікно й вдихніть на повні груди п’ять разів.",
    "Ідея: зробіть дихання за квадратом: 4 вдих, 4 затримка, 4 видих, 4 пауза.",
    "Ідея: усміхніться й розслабте щелепу.",
    "Ідея: розслабте плечі й опустіть їх униз, видихніть.",
    "Ідея: перевірте посадку: спина, плечі, стопи на підлозі.",
    "Ідея: відрегулюйте висоту екрана: верхній край на рівні очей.",
    "Ідея: повісьте чи перекладіть щось на вищу полицю: потягніться.",
    "Ідея: зробіть 5 нахилів уперед із прямою спиною.",
    "Ідея: поверніть корпус вліво й вправо, тримаючись за спинку стільця.",
    "Ідея: походіть коридором швидким кроком хвилину.",
    "Ідея: потрусіть кистями й розімніть пальці перед наступним завданням.",
    "Ідея: зробіть коротку розтяжку спини: нахиліться вперед, руки звисають.",
    "Ідея: пройдіться, ставлячи стопу точно перед стопою.",
    "Ідея: постійте біля вікна й порахуйте три речі на вулиці.",
    "Ідея: подумайте про одну приємну річ, що трапилась сьогодні.",
    "Ідея: напишіть другові слова подяки, стоячи.",
    "Ідея: перегляньте план на наступну годину, не сідаючи.",
    "Ідея: зробіть коротку паузу без телефона: просто постійте.",
    "Ідея: помасажуйте стопи тенісним м’ячиком чи об підлогу.",
)
CAMERA_HINT = ("Дозвольте доступ до камери вашому терміналу: Системні налаштування → Конфіденційність і безпека → Камера "
               "(якщо macOS щойно запитала, натисніть «Дозволити» й запустіть знову). "
               "Якщо камер кілька (iPhone, зовнішня), спробуйте --camera 1.")


def acquire_instance_lock(path=None):
    """Блокировка «движок уже работает»: открытый файл (держать, пока работаем) или None, если блокировка занята."""
    path = Path(path or LOCK_FILE)
    path.parent.mkdir(parents=True, exist_ok=True)
    handle = open(path, "w")
    try:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        handle.close()
        return None
    return handle


def distance_cm(share):
    """Грубая оценка расстояния до камеры по доле ширины кадра, которую занимает лицо (точность порядка ±25%)."""
    return FACE_CM / (share * 2 * math.tan(math.radians(CAMERA_FOV_DEG / 2)))


def share_for_distance(cm):
    return FACE_CM / (cm * 2 * math.tan(math.radians(CAMERA_FOV_DEG / 2)))


DESK_SHARE = share_for_distance(DESK_CM)


def load_step_away():
    spec = importlib.util.spec_from_file_location("step_away", VENDOR_MAIN)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    _silence_camera_open(module)
    _far_range_monitor(module)
    return module


def _silence_camera_open(module):
    """AVFoundation пишет в stderr предупреждение про Continuity Camera (iPhone рядом) при каждом открытии камеры,
    и оно ложится поверх строки статуса. Прячем его так же, как Step-Away прячет шум MediaPipe.
    Причину отказа это не скрывает: она приходит исключением, и к ней добавляется CAMERA_HINT."""
    open_camera = module.open_camera

    def quiet_open_camera(index):
        with module.QuietStderr():
            return open_camera(index)

    module.open_camera = quiet_open_camera


STAND_CY = 0.33  # центр лица выше этой доли высоты кадра: вы стоите (замер 9 окт: сидя 0,4–0,65, стоя у стола 0,1–0,27)
FAST_CHECK_S = 0.4     # пока открыто окно «що бачить камера»: плавная картинка
FAST_LOOP_S = 0.2


def _throttled_vote(vote_cls, every_s, clock=time.monotonic):
    """Голосование за присутствие, в которое попадает не больше одной проверки за every_s секунд.

    Окно «що бачить камера» ускоряет саму камеру, а скорость вердикта «вы на месте» остаётся прежней: окно меняет
    картинку, а не то, как быстро программа решает, что вы ушли."""

    class ThrottledVote(vote_cls):
        def __init__(self):
            super().__init__()
            self._last = None

        def record(self, raw_present):
            now = clock()
            if self._last is not None and now - self._last < every_s - 0.05:
                return
            self._last = now
            super().record(raw_present)

    return ThrottledVote()


def _far_range_monitor(module):
    """Подменяет монитор присутствия из Step-Away: дальняя модель лица и расстояние до лица.

    Исходный монитор берёт короткую модель и теряет вас, стоит откинуться (запас примерно ×1.5 от обычной посадки);
    дальняя держит примерно ×2.5. Цикл камеры остаётся исходным, подменён только разбор кадра (_detect_face).
    Лицо засчитывается, только если оно не мельче desk_share: дальше вы в комнате, но не за столом."""
    base = module.PresenceMonitor

    class FarRangePresenceMonitor(base):
        def __init__(self, camera_index=module.CAMERA_INDEX, debug=False, desk_share=DESK_SHARE):
            super().__init__(camera_index=camera_index, debug=debug)
            # Обычный интервал проверок (3 с; в тестах короче). Пока окно камеры открыто, в модуле лежит быстрый,
            # поэтому настоящий хранится отдельно: пересозданный монитор не должен принять 0,4 с за обычный.
            self._normal_interval = getattr(module, "_pora_saved_interval", module.CHECK_INTERVAL_SECONDS)
            self.vote = _throttled_vote(module.PresenceVote, self._normal_interval)
            self.desk_share = desk_share
            self.face_share = 0.0  # доля ширины кадра у самого крупного лица на последней проверке; 0: лица нет
            self.frame_shape = None
            self.upright = False   # на последней проверке лицо есть, но высоко в кадре: вы стоите
            self.last_boxes = []  # рамки лиц на последней проверке, в пикселях кадра: (x, y, ширина, высота)
            self.checks = 0       # сколько проверок сделано (окно «что бачить камера» присылает кадр на каждую новую)
            self.seen_now = False  # на последней проверке за столом было лицо (без сглаживания, поэтому реагирует за ~3 с)
            self._detector = None

        def _detect_face(self, detector, frame):
            if self._detector is None:  # создаётся в потоке камеры: объекты MediaPipe нельзя делить между потоками
                self._detector = module.mp.solutions.face_detection.FaceDetection(
                    model_selection=1, min_detection_confidence=module.MIN_DETECTION_CONFIDENCE)
            _, boxes = super()._detect_face(self._detector, frame)
            self.frame_shape = frame.shape[:2]  # (высота, ширина) кадра: по нему рамки переводятся в доли кадра
            self.face_share = max((w for _, _, w, _ in boxes), default=0) / frame.shape[1]
            big = max(boxes, key=lambda b: b[2], default=None)
            # Стоите у стола: лицо в кадре и не мелкое, но поднялось. За столом это не считается; клавиатура и мышь по-прежнему считаются.
            self.upright = big is not None and (big[1] + big[3] / 2) / frame.shape[0] < STAND_CY
            self.seen_now = bool(boxes) and self.face_share >= self.desk_share and not self.upright
            self.last_boxes = list(boxes)
            self.checks += 1
            return self.seen_now, boxes

        def set_fast(self, fast):
            """Частые проверки для живого окна. Цикл камеры читает интервал из модуля при каждом круге."""
            if fast:
                if not hasattr(module, "_pora_saved_interval"):
                    module._pora_saved_interval = self._normal_interval
                module.CHECK_INTERVAL_SECONDS = min(FAST_CHECK_S, self._normal_interval)
            else:
                module.CHECK_INTERVAL_SECONDS = self._normal_interval
                if hasattr(module, "_pora_saved_interval"):
                    del module._pora_saved_interval

        def release(self):
            if self._detector is not None:
                self._detector.close()
                self._detector = None

        def run(self):
            try:
                super().run()
            finally:
                self.release()

    module.PresenceMonitor = FarRangePresenceMonitor


UNOBSERVED_CREDIT_S = 1800  # сон или тёмный экран дольше получаса считается отходом, даже если висела карточка
CLOSE_CM = 45        # ближе стольких сантиметров до камеры вы «слишком близко к экрану»
CLOSE_HOLD_S = 10    # столько секунд подряд надо быть так близко, чтобы это считалось
CLOSE_EVERY_S = 300  # и не чаще раза в пять минут напоминать
CALIBRATE_S = 10     # столько секунд замеряется привычная посадка
CALIBRATE_MIN_SAMPLES = 5
CLOSE_RATIO = 0.75   # порог «близко» = три четверти привычного расстояния
CLOSE_GAP_S = 10     # на столько секунд лицо может пропасть из кадра (вплотную оно не влезает), не забывая наклон
PREVIEW_SECONDS = 6  # столько висит пробная карточка из настроек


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

    def snapshot(self):
        """Состояние сессии для файла: после перезапуска движка таймер продолжается, а не начинается с нуля."""
        return {"session_start": self.session_start, "absent_since": self.absent_since, "paused_s": self.paused_s,
                "recent": [list(pair) for pair in self.recent], "last_reminder": self.last_reminder,
                "last_update": self.last_update}

    def restore(self, data, now, credit_after_s=UNOBSERVED_CREDIT_S):
        """Продолжить сохранённую сессию. Время, пока движок не работал, не сидение: до credit_after_s оно просто
        вычитается (ни сидения, ни отдыха), дольше (сон, выключенный Mac, закрытое приложение) идёт как отлучка.
        Если вас не было и в момент сохранения, отлучка продолжается."""
        try:
            start = data["session_start"]
            last = float(data["last_update"])
            if start is None or not 0 <= now - last <= 7 * 86400 or start > last:
                return False
            absent = data["absent_since"]
            recent = [(float(a), float(b)) for a, b in data["recent"]]
            paused = float(data["paused_s"])
            reminder = data["last_reminder"]
            start = float(start)
            absent = None if absent is None else float(absent)
            reminder = None if reminder is None else float(reminder)
        except (KeyError, TypeError, ValueError):
            return False
        self.session_start, self.absent_since, self.paused_s = start, absent, paused
        self.recent, self.last_reminder = recent, reminder
        self.unobserved(last, now, credit=absent is not None or now - last >= credit_after_s)
        return True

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

    def rest_progress(self, now):
        """Набранный отдых вместе с текущей отлучкой, даже если она ещё не дотянула до минуты (для карточки:
        человек видит, что программа заметила, как он встал, не дожидаясь минуты)."""
        progress = sum(end - start for start, end in self.recent)
        if self.absent_since is not None:
            progress += now - self.absent_since
        return progress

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

    def unobserved(self, start, now, credit):
        """Промежуток [start, now], когда ничего не наблюдалось (сон, блокировка, камера закрыта).

        credit=True: человек, скорее всего, ушёл, промежуток идёт как отлучка (и может засчитаться перерывом).
        credit=False: неизвестно (например, экран гасили, чтобы убрать карточку): ни сидение, ни отдых, время просто
        вычитается из сидения."""
        self.last_update = now
        if self.session_start is None:
            return
        if credit:
            if self.absent_since is None:
                self.absent_since = start
        else:
            self.paused_s += now - start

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


def timer_text(seconds):
    """Таймер для карточки: 2:30, а не 02:30 (так цифры читаются как время, а не как номер)."""
    seconds = max(0, int(seconds))
    hours, rest = divmod(seconds, 3600)
    minutes, secs = divmod(rest, 60)
    return f"{hours}:{minutes:02d}:{secs:02d}" if hours else f"{minutes}:{secs:02d}"


def plural(n, one, few, many):
    """Форма слова для числа: 1 хвилину, 2 хвилини, 5 хвилин, 11 хвилин, 21 хвилину."""
    n = abs(int(n))
    if n % 10 == 1 and n % 100 != 11:
        return one
    if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14:
        return few
    return many


def human_duration(seconds):
    """Час словами для картки: «18 секунд», «5 хвилин», «1 годину 5 хвилин».
    Короткие промежутки с секундами, длинные округляются вниз до минуты."""
    seconds = max(0, int(seconds))
    minutes, secs = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    parts = []
    if hours:
        parts.append(f"{hours} {plural(hours, 'годину', 'години', 'годин')}")
    if minutes:
        parts.append(f"{minutes} {plural(minutes, 'хвилину', 'хвилини', 'хвилин')}")
    if secs and (seconds < 600 or not parts):
        parts.append(f"{secs} {plural(secs, 'секунду', 'секунди', 'секунд')}")
    return " ".join(parts) if parts else "0 секунд"


def reminder_text(sitting_s, break_min):
    return f"Ви сидите вже {human_duration(sitting_s)}. Встаньте й пройдіться {human_duration(break_min * 60)}."


def status_line(tracker, now, quiet=False, camera_ok=True, distance_cm=None, paused=False):
    sitting = tracker.sitting_for(now)
    if sitting is None:
        line = "Вас немає за столом. Таймер сидіння не йде."
    else:
        left = tracker.limit_s - sitting
        line = f"Сидите: {format_duration(sitting)}"
        line += f" | до нагадування: {format_duration(left)}" if left > 0 else " | час пройтися!"
        credit = tracker.rest_credit(now)
        away = tracker.away_for(now)
        if credit > 0:
            line += f" | перерва: {format_duration(credit)} із {format_duration(tracker.break_s)}"
        elif away is not None and away >= 10:
            line += f" | вас немає {format_duration(away)}"
    if distance_cm:
        line += f" | до камери ~{distance_cm:.0f} см"
    if paused:
        line += " | пауза"
    elif quiet:
        line += " | дзвінок: мовчу"
    if not camera_ok:
        line += " | камера: пауза"
    return line


OK_OUTCOMES = ("delivered", "osascript-ok")
DELIVERY_TEXT = {
    "delivered": "надіслано від імені «Час пройтись». Банера немає? Перевірте режим «Фокус» і стиль у Системних налаштуваннях → "
                 "Сповіщення → Час пройтись",
    "not-determined": "дозвіл ще не видано, показано вікно. Запустіть --test-notify і натисніть «Дозволити»",
    "denied": "заборонено, показано вікно. Системні налаштування → Сповіщення → Час пройтись → Дозволити сповіщення",
    "no-banner": "дозволені, але стиль «Немає», показано вікно. Системні налаштування → Сповіщення → Час пройтись → «Банери»",
    "timeout": "не дочекалися відповіді на запит дозволу, показано вікно. Запустіть --doctor знову й натисніть «Дозволити»",
    "osascript-ok": "надіслано через osascript від імені Script Editor. На macOS 15 такі сповіщення мовчки не показуються: "
                    "зберіть застосунок-сповіщувач командою ./notifier/build.sh",
    "osascript-failed": "система не прийняла, показано вікно. Зберіть застосунок-сповіщувач: ./notifier/build.sh",
}


def describe_delivery(outcome):
    if outcome in DELIVERY_TEXT:
        return DELIVERY_TEXT[outcome]
    return f"ПОМИЛКА застосунку-сповіщувача ({outcome}), показано вікно. Перезберіть його: ./notifier/build.sh"


def run_notifier(*args, timeout):
    """Запускает приложение-уведомитель (notifier/notifier.swift) и возвращает его ответ одной строкой."""
    with tempfile.TemporaryDirectory() as folder:
        result = Path(folder) / "result"
        # Через LaunchServices (open), чтобы у процесса был пакет приложения: иначе macOS не станет спрашивать разрешение.
        command = ["open", "-W", "-g", "-j", "-n", str(NOTIFIER_APP), "--args", "--result", str(result), *args]
        try:
            subprocess.run(command, capture_output=True, timeout=timeout)
        except subprocess.TimeoutExpired:
            return "timeout"
        return result.read_text(encoding="utf-8").strip() if result.exists() else "error: застосунок не відповів"


def deliver(title, message, prompt=False):
    """Показывает уведомление и возвращает ответ системы.

    От приложения-уведомителя: delivered, not-determined, denied, no-banner, timeout, error: ...
    Если приложение не собрано, запасной путь через osascript: osascript-ok или osascript-failed.
    prompt=True разрешает системе спросить разрешение (только когда человек сам запустил --doctor или --test-notify)."""
    if NOTIFIER_APP.exists():
        args = ["--title", title, "--body", message] + (["--prompt"] if prompt else [])
        return run_notifier(*args, timeout=130 if prompt else 20)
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
    return "osascript-ok" if result.returncode == 0 else "osascript-failed"


def show_alert(title, message):
    """Окно вместо уведомления, чтобы напоминание не пропало молча."""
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


def notify_outcome(title, message, prompt=False):
    """Показать уведомление (а если не вышло, то окно) и вернуть ответ системы, см. deliver. Вне macOS всегда delivered."""
    if sys.platform == "darwin":
        outcome = deliver(title, message, prompt)
        if outcome not in OK_OUTCOMES:
            show_alert(title, message)
        return outcome
    if shutil.which("notify-send"):
        subprocess.run(["notify-send", title, message], capture_output=True)
    else:
        print(f"\n*** {title}: {message}")
    return "delivered"


def notify(title, message):
    """Показать уведомление. True, если система его показала (вне macOS всегда True)."""
    return notify_outcome(title, message) in OK_OUTCOMES


class CardWindow:
    """Карточка поверх окон в углу экрана, без кнопки закрытия (приложение-уведомитель в режиме --card).

    Это отдельный процесс: он живёт, пока ему шлют состояние строками JSON, и исчезает, когда поток закрыт."""

    def __init__(self, spawn=None, screen="cursor"):
        self.screen = screen  # на каком из экранов показывать: cursor (где курсор) или main (основной)
        self._spawn = spawn or self._spawn_process
        self.process = None

    @staticmethod
    def _binary():
        return NOTIFIER_APP / "Contents" / "MacOS" / "pora-notifier"

    @classmethod
    def available(cls):
        return sys.platform == "darwin" and cls._binary().exists()

    def _spawn_process(self):
        return subprocess.Popen([str(self._binary()), "--card", "--screen", self.screen], stdin=subprocess.PIPE,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    @property
    def is_open(self):
        return self.process is not None and self.process.poll() is None

    def show(self, title, body, status="", progress=None, idea="", scale=1.0, chime=False, mode="alert"):
        """Показать или обновить карточку. True, если состояние дошло до неё (chime: один раз сыграть звук).
        mode: alert оранжевая (вы за столом), walk зелёная (вы встали, идёт перерыв)."""
        return self._send(title=title, body=body, idea=idea, status=status, progress=progress, scale=scale,
                          chime=chime, mode=mode)

    def finish(self, title, body):
        """Зелёная карточка «перерыв засчитан»: сама закроется через пару секунд."""
        if self.is_open:
            self._send(title=title, body=body, idea="", status="", progress=None, mode="done")
            self.process = None

    def close(self):
        process, self.process = self.process, None
        if process is None:
            return
        try:
            process.stdin.close()  # конец потока: карточка исчезает
            process.wait(timeout=2)
        except subprocess.TimeoutExpired:
            process.kill()
        except OSError:
            pass

    def _send(self, **message):
        try:
            if not self.is_open:
                self.process = self._spawn()
            self.process.stdin.write((json.dumps(message, ensure_ascii=False) + "\n").encode("utf-8"))
            self.process.stdin.flush()
            return True
        except OSError:  # процесс карточки умер: напоминание важнее, следующий показ запустит её заново
            self.process = None
            return False


def jpeg_encoder(cv2):
    """Кадр камеры -> (JPEG, ширина, высота): уменьшенный и сжатый, он уходит в окно «що бачить камера» и нигде не сохраняется."""

    def encode(frame):
        height, width = frame.shape[:2]
        small = cv2.resize(frame, (480, max(1, round(height * 480 / width)))) if width > 480 else frame
        ok, data = cv2.imencode(".jpg", small, [int(cv2.IMWRITE_JPEG_QUALITY), 70])
        return (bytes(data), width, height) if ok else None

    return encode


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


MIC_IGNORED_APPS = ("Handy", "DualAudioSender")  # диктовка и свои передатчики звука: микрофон занят постоянно, но это не звонок (добавлять: --ignore-mic-app)


def _device_in_use():
    """Запущено ли где-либо устройство ввода по умолчанию (какое именно приложение, так не узнать). None: не удалось."""
    try:
        lib = _coreaudio()
        device = _read_uint32(lib, 1, "dIn ")  # объект 1: система; dIn: устройство ввода по умолчанию
        if not device:
            return None
        running = _read_uint32(lib, device, "gone")  # gone: запущено где-либо
        return None if running is None else bool(running)
    except Exception:
        return None


def input_processes():
    """Пути программ, которые сейчас слушают микрофон (macOS 14.4+), или None, если система этого не умеет.

    Спрашивает у CoreAudio список процессов-аудиообъектов (prs#) и у каждого, идёт ли ввод (piri) и какой у него pid (ppid)."""
    try:
        lib = _coreaudio()
        address = _PropertyAddress(_fourcc("prs#"), _fourcc("glob"), 0)
        size = ctypes.c_uint32(0)
        lib.AudioObjectGetPropertyDataSize.argtypes = [ctypes.c_uint32, ctypes.POINTER(_PropertyAddress), ctypes.c_uint32,
                                                       ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint32)]
        if lib.AudioObjectGetPropertyDataSize(1, ctypes.byref(address), 0, None, ctypes.byref(size)) != 0:
            return None
        objects = (ctypes.c_uint32 * (size.value // 4))()
        if size.value and lib.AudioObjectGetPropertyData(1, ctypes.byref(address), 0, None, ctypes.byref(size), objects) != 0:
            return None
        libproc = ctypes.CDLL(ctypes.util.find_library("proc") or "/usr/lib/libproc.dylib")
        buffer = ctypes.create_string_buffer(4096)
        paths = []
        for obj in objects:
            if not _read_uint32(lib, obj, "piri"):
                continue
            pid = _read_uint32(lib, obj, "ppid")
            length = libproc.proc_pidpath(ctypes.c_int(pid or 0), buffer, ctypes.sizeof(buffer)) if pid else 0
            paths.append(buffer.value.decode("utf-8", "replace") if length > 0 else "")
        return paths
    except Exception:
        return None


def _is_ignored(path, ignored):
    """Приложение из списка по имени пакета (/Имя.app/) или просто бинарь с таким именем (/путь/Имя)."""
    lowered = path.lower()
    return any(f"/{name}.app/".lower() in lowered or lowered.rsplit("/", 1)[-1] == name.lower() for name in ignored)


def _screen_locked(cg):
    """Заблокирован ли экран: у сессии тогда есть ключ CGSSessionScreenIsLocked."""
    cf = ctypes.CDLL("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
    cg.CGSessionCopyCurrentDictionary.restype = ctypes.c_void_p
    cf.CFStringCreateWithCString.restype = ctypes.c_void_p
    cf.CFStringCreateWithCString.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_uint32]
    cf.CFDictionaryGetValue.restype = ctypes.c_void_p
    cf.CFDictionaryGetValue.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    cf.CFRelease.argtypes = [ctypes.c_void_p]
    session = cg.CGSessionCopyCurrentDictionary()
    if not session:
        return False
    key = cf.CFStringCreateWithCString(None, b"CGSSessionScreenIsLocked", 0x08000100)
    try:
        return bool(cf.CFDictionaryGetValue(session, key))
    finally:
        cf.CFRelease(key)
        cf.CFRelease(session)


def screen_is_off():
    """Экран погашен или заблокирован: камера тогда не нужна и не должна гореть. False, если определить не удалось."""
    if sys.platform != "darwin":
        return False
    try:
        cg = ctypes.CDLL("/System/Library/Frameworks/ApplicationServices.framework/ApplicationServices")
        cg.CGMainDisplayID.restype = ctypes.c_uint32
        cg.CGDisplayIsAsleep.argtypes = [ctypes.c_uint32]
        cg.CGDisplayIsAsleep.restype = ctypes.c_int
        return bool(cg.CGDisplayIsAsleep(cg.CGMainDisplayID())) or _screen_locked(cg)
    except Exception:
        return False


def mic_in_use(ignored=MIC_IGNORED_APPS):
    """Занят ли микрофон звонком. Диктовка (Handy и другие из ignored) звонком не считается.

    True/False, а если определить не удалось (не macOS, ошибка системы), то None. Если система не говорит, какая именно
    программа слушает, отвечаем по устройству целиком, как раньше."""
    if sys.platform != "darwin":
        return None
    paths = input_processes()
    if paths is None:
        return _device_in_use()
    return any(not _is_ignored(path, ignored) for path in paths)


def ignored_mic_apps(args):
    """Программы, чей микрофон не считается звонком: Handy и то, что добавили флагами --ignore-mic-app."""
    return MIC_IGNORED_APPS + tuple(getattr(args, "ignore_mic_app", None) or ())


class CallGuard:
    """Решает, когда молчать из-за звонка: пока идёт и ещё after_s секунд после него."""

    def __init__(self, after_s, enabled=True):
        self.after_s = after_s
        self.enabled = enabled
        self.in_call = False
        self.ended_at = None

    def left(self, now):
        """Сколько секунд ещё молчать после закончившегося звонка (None: идёт звонок или тишины нет)."""
        if not self.enabled or self.in_call or self.ended_at is None or now - self.ended_at >= self.after_s:
            return None
        return self.after_s - (now - self.ended_at)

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

    def __init__(self, stream=None):
        self.stream = stream or sys.stdout
        self.tty = self.stream.isatty()
        self._status_shown = False

    @staticmethod
    def _width():
        # Строка шире окна переносится, и \r возвращает курсор не в её начало: статус стекал бы вниз.
        return max(20, shutil.get_terminal_size((80, 24)).columns - 1)

    def status(self, text, state=None):
        if self.tty:
            width = self._width()
            print("\r" + text[:width].ljust(width), end="", flush=True, file=self.stream)
            self._status_shown = True

    def event(self, text):
        if self._status_shown:
            print("\r" + " " * self._width() + "\r", end="", file=self.stream)
            self._status_shown = False
        print(f"[{time.strftime('%H:%M:%S')}] {text}", flush=True, file=self.stream)

    def frame(self, payload):
        """В терминале кадры не нужны: их показывает окно приложения в строке меню."""


class JsonConsole:
    """Для приложения-хозяина (значок в строке меню): каждое событие и состояние отдельной строкой JSON."""

    def __init__(self, stream=None):
        self.stream = stream or sys.stdout
        self.closed = False  # хозяин исчез (перезапущен или убит): писать больше некому, цикл должен остановиться

    def _print(self, payload):
        if self.closed:
            return
        try:
            print(json.dumps(payload, ensure_ascii=False), flush=True, file=self.stream)
        except OSError:  # BrokenPipeError: читающий конец закрыт
            self.closed = True
            if self.stream is sys.stdout:  # иначе интерпретатор при выходе ещё раз упадёт на сбросе буфера
                os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())

    def event(self, text):
        self._print({"type": "event", "time": time.strftime("%H:%M:%S"), "text": text})

    def frame(self, payload):
        self._print({"type": "frame", **payload})

    def status(self, text, state=None):
        if state is not None:
            self._print({"type": "state", **state})


def start_control_reader(stream=None):
    """Читает команды хозяина из stdin в фоне; возвращает функцию, отдающую накопившиеся строки."""
    inbox = queue.Queue()
    stream = stream or sys.stdin

    def read():
        for line in stream:
            inbox.put(line.strip())
        inbox.put("quit")  # хозяин закрыл поток или исчез: останавливаться, а не работать без присмотра

    threading.Thread(target=read, daemon=True).start()

    def drain():
        lines = []
        while not inbox.empty():
            lines.append(inbox.get_nowait())
        return lines

    return drain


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
    card: Optional[object] = None
    screen_off: Optional[Callable] = None  # погашен или заблокирован ли экран (тогда камера закрыта)
    encode: Optional[Callable] = None    # кадр -> (jpeg, ширина, высота) для окна «что бачить камера»
    near: Optional[object] = None        # отдельная маленькая карточка «вы близко к экрану»
    session_file: Optional[Path] = None  # где хранить сидение между запусками; None: не хранить (тесты)
    commands: Optional[Callable] = None  # откуда брать команды хозяина; по умолчанию stdin при --control-stdin
    lock: Optional[Callable] = None      # как занять блокировку «движок уже работает»; None из lock() значит занято


class Reminder:
    """Один шаг за другим: опрашивает сигналы, ведёт таймер, напоминает."""

    def __init__(self, args, step_away, env=None):
        env = env or Env()
        self.args = args
        self.sa = step_away
        self.clock = env.clock
        self.sleep = env.sleep
        self.notify_fn = env.notify or notify
        self.mic_fn = env.mic or (lambda: mic_in_use(ignored_mic_apps(self.args)))
        self.idle_fn = env.idle or step_away._input_idle_seconds
        self.make_monitor = env.make_monitor or (
            lambda a: step_away.PresenceMonitor(camera_index=a.camera, debug=a.debug,
                                                desk_share=share_for_distance(a.desk_cm)))
        self.console = env.console or (JsonConsole() if args.json else Console())
        self.commands_fn = env.commands or (start_control_reader() if args.control_stdin else (lambda: ()))
        self.paused_until = 0.0
        self.walk_until = 0.0  # до какого момента идёт «Іду гуляти»: отлучки от 5 секунд засчитываются
        self.stop_requested = False
        self.grace = step_away.INPUT_ACTIVITY_GRACE_SECONDS
        self.tracker = SitTracker(args.limit * 60, args.break_min * 60, args.remind_every * 60,
                                  window_s=args.break_window * 60)
        self._mic_apps = (lambda: input_processes()) if env.mic is None else (lambda: None)
        self.session_file = env.session_file
        self._session_saved = 0.0
        self.calls = CallGuard(args.after_call * 60, enabled=not args.no_call_detect)
        self.monitor = None
        self.next_start = 0.0
        self.backoff = RETRY_MIN_S
        self.ever_ok = False
        self.fatal = None
        self.quiet = False
        self._in_call = False
        self._breaks_seen = 0
        self._card_source = env.card
        self.card = None if args.no_card else self._make_card()
        self.overdue = False  # напоминание уже было, а перерыва ещё нет: карточка должна висеть
        self.overdue_since = None
        self.reminders = 0
        self._idea_deck = []    # колода тасуется: идеи не повторяются, пока не показаны все
        self._idea_key = self._idea_text = None
        self._typing = False    # последняя проверка ввода: вы что-то нажимали или двигали мышью
        self._seen_now = False  # последняя проверка камеры: за столом было лицо
        self._walking = False   # карточка была зелёной: вы были в отлучке
        self._preview_card = None
        self.near = env.near or (CardWindow(screen=args.screen) if CardWindow.available() else None)
        self._close_since = self._close_last = self._close_warned = None
        self._calib_until, self._calib_samples, self.calibration = 0.0, [], None
        self.camview, self._camview_sent = False, 0
        self.screen_off_fn = env.screen_off or screen_is_off
        self.suspend_cmd, self._suspend_start, self._last_step_at = False, None, None
        self.encode_fn = env.encode or (lambda frame: jpeg_encoder(step_away.cv2)(frame))  # cv2 берём, когда кадр понадобится
        self._preview_until = 0.0  # до какого момента висит пробная карточка из окна настроек
        self._short_until = 0.0  # до какого момента объяснять, что короткая отлучка не засчитана
        self._restore_session()  # последним: перекрывает начальные значения (сидение, карточка) сохранёнными

    def _make_card(self):
        return self._card_source or (CardWindow(screen=self.args.screen) if CardWindow.available() else None)

    def apply_setting(self, key, raw):
        """Настройка на лету, без перезапуска: таймер сидения не сбрасывается. Непонятное и недопустимое игнорируется."""
        if key == "screen":
            if raw in ("cursor", "main"):
                self.args.screen = raw
                if self.card is not None:
                    if hasattr(self.card, "screen"):
                        self.card.screen = raw
                    self.card.close()  # следующий показ откроется уже на нужном экране
            return
        try:
            number = float(raw)
        except ValueError:
            return
        tracker = self.tracker
        if key == "limit" and number > 0:
            self.args.limit, tracker.limit_s = number, number * 60
        elif key == "break_min" and number > 0:
            self.args.break_min, tracker.break_s = number, number * 60
            tracker.min_away_s = min(MIN_AWAY_S, tracker.break_s)
        elif key == "remind_every" and number > 0:
            self.args.remind_every, tracker.remind_every_s = number, number * 60
        elif key == "after_call" and number >= 0:
            self.args.after_call, self.calls.after_s = number, number * 60
        elif key == "grow_after" and number >= 0:
            self.args.grow_after = number
        elif key == "close_cm" and number > 0:
            self.args.close_cm = number
        elif key == "close_warn":
            self.args.no_close_warn = number == 0
            if number == 0:
                self._close_since = None
        elif key == "desk_cm" and number > 0:
            self.args.desk_cm = number
            if hasattr(self.monitor, "desk_share"):
                self.monitor.desk_share = share_for_distance(number)
        elif key == "detect_calls":
            self.args.no_call_detect, self.calls.enabled = number == 0, number != 0
        elif key == "card":
            self.args.no_card = number == 0
            if number == 0 and self.card is not None:
                self.card.close()
                self.card = None
            elif number != 0 and self.card is None:
                self.card = self._make_card()

    def handle_command(self, line, now=None):
        """Команды хозяина: pause [минуты] (по умолчанию час), resume, quit. Непонятное игнорируется."""
        now = self.clock() if now is None else now
        word, *rest = line.split() or [""]
        if word == "set" and len(rest) == 2:
            self.apply_setting(rest[0], rest[1])
        elif word == "pause":
            try:
                minutes = float(rest[0]) if rest else 60.0
            except ValueError:
                return
            self.paused_until = now + minutes * 60
        elif word == "resume":
            self.paused_until = 0.0
        elif word == "walk":  # человек сам сказал, что идёт гулять: короткие отлучки не отбрасываем, пока он гуляет
            self.tracker.min_away_s = min(5.0, self.tracker.break_s)
            self.walk_until = now + self.tracker.break_s + 120
        elif word == "calibrate":  # «Запам'ятати мою звичну посадку»: десять секунд меряем расстояние и ставим порог от него
            self._calib_until, self._calib_samples = now + CALIBRATE_S, []
            self.calibration = {"status": "running", "left": CALIBRATE_S}
        elif word == "camview":  # окно «що бачить камера» открыто (on) или закрыто (off)
            self.camview, self._camview_sent = bool(rest) and rest[0] == "on", 0
            if hasattr(self.monitor, "set_fast"):
                self.monitor.set_fast(self.camview)
        elif word == "suspend":  # хозяин сообщает: экран гаснет, блокируется или Mac засыпает
            self.suspend_cmd = True
        elif word == "wake":
            self.suspend_cmd = False
        elif word == "preview":  # «Показати картку» в настройках: как будет выглядеть, не дожидаясь лимита
            self._show_preview(now)
        elif word == "quit":
            self.stop_requested = True

    def state(self, now):
        """Всё, что нужно меню: время сидения, где вы, пауза, расстояние. Числа округлены, чтобы строки были короткими."""
        tracker = self.tracker
        sitting, away = tracker.sitting_for(now), tracker.away_for(now)
        face_share = getattr(self.monitor, "face_share", 0.0)
        paused = now < self.paused_until
        return {
            "sitting_s": None if sitting is None else round(sitting, 1),
            "limit_s": tracker.limit_s,
            "break_s": tracker.break_s,
            "overdue": self.overdue,
            "away_s": None if away is None else round(away, 1),
            "progress_s": round(tracker.rest_progress(now), 1),
            "min_away_s": tracker.min_away_s,
            "calibration": None if self.calibration is None else (
                {**self.calibration, "left": max(0, round(self._calib_until - now))} if self.calibration["status"] == "running"
                else self.calibration),
            "seen": self._seen_now,
            "typing": self._typing,
            "quiet": self.quiet and not paused,
            "in_call": self._in_call,  # микрофон занят прямо сейчас; иначе quiet значит «после звонка», тишина ещё идёт
            "call_left_s": None if (left := self.calls.left(now)) is None else round(left),
            "paused": paused,
            "walking": self.walk_until > now,
            "idea": self._idea() if self.overdue and self.reminders else None,
            "paused_until": self.paused_until if paused else None,
            "distance_cm": round(distance_cm(face_share)) if face_share > 0 else None,
            "breaks": tracker.breaks,
            "camera": self.monitor is not None or self._suspend_start is not None,
            "suspended": self._suspend_start is not None,
        }

    def step(self, now):
        for line in self.commands_fn():
            if line:
                self.handle_command(line, now)
        self._save_session(now)
        if self.walk_until and now >= self.walk_until:  # прогулка закончилась: снова обычный минимум отлучки
            self.tracker.min_away_s = min(MIN_AWAY_S, self.tracker.break_s)
            self.walk_until = 0.0
        if self.suspend_cmd or bool(self.screen_off_fn()):
            if self._suspend_start is None:
                self._begin_suspend(now)
            self._last_step_at = now
            self.console.status("Екран вимкнено: камера теж", self.state(now))
            return
        if self._suspend_start is not None:
            self._end_suspend(now)
        elif self._last_step_at is not None and now - self._last_step_at > GAP_S:
            self._unobserved(self._last_step_at, now)  # процесс спал вместе с Mac
        self._last_step_at = now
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
        self._typing = typing
        self._seen_now = bool(getattr(monitor, "seen_now", face)) if monitor is not None else False

        in_call = (not self.args.no_call_detect) and bool(self.mic_fn())
        quiet = self.calls.update(now, in_call) or now < self.paused_until  # пауза хозяина тише звонка: то же молчание
        self._announce_call(in_call, quiet)

        # Пока камера не собрала пару кадров, вердикту «вас нет» верить рано.
        if settled or typing:
            if self.tracker.update(now, present, quiet=quiet):
                self._remind(now)
        else:
            self.tracker.hold(now)
        if self.tracker.breaks != self._breaks_seen:
            self._breaks_seen = self.tracker.breaks
            self.console.event(f"Перерву зараховано (усього {self._breaks_seen}). Таймер сидіння скинуто.")
            self._finish_card()
        self._sync_card(now)
        self._send_camera_frame()
        self._calibrate(now)
        self._check_close(now, quiet)
        face_share = getattr(monitor, "face_share", 0.0)
        self.console.status(status_line(self.tracker, now, quiet, camera_ok=monitor is not None,
                                        distance_cm=distance_cm(face_share) if face_share > 0 else None,
                                        paused=now < self.paused_until), self.state(now))

    def _announce_call(self, in_call, quiet):
        if in_call and not self._in_call:
            self.console.event("Дзвінок розпочався: нагадування відкладено.")
            print(f"Дзвінок розпочався, мікрофон слухає: {self._mic_apps()}", file=sys.stderr, flush=True)  # в engine.log: кто держит микрофон
        elif self._in_call and not in_call:
            after = self.args.after_call
            self.console.event(f"Дзвінок закінчився, мовчу ще {after:g} хв." if after > 0 else "Дзвінок закінчився.")
        if self.quiet and not quiet:
            self.console.event("Нагадування знову ввімкнено.")
        self._in_call, self.quiet = in_call, quiet

    def _begin_suspend(self, now):
        """Экран погас или заблокирован: закрываем камеру (индикатор гаснет) и убираем карточки."""
        self._suspend_start = now
        monitor, self.monitor = self.monitor, None
        if monitor is not None:
            monitor.stop()
            monitor.join(timeout=self.sa.CHECK_INTERVAL_SECONDS * 2)
        for card in (self.card, self.near):
            if card is not None and card.is_open:
                card.close()
        self._seen_now = self._typing = False
        self.console.event("Екран вимкнено або заблоковано: камеру закрито.")

    def _end_suspend(self, now):
        start, self._suspend_start = self._suspend_start, None
        self._unobserved(start, now)
        self.console.event("Екран знову ввімкнено: камеру відкрито.")

    def _unobserved(self, start, now):
        """Промежуток без наблюдений. Засчитываем его как отход, кроме одного случая: когда висела карточка «пора
        пройтись», человек не отходил (камера не видела) и промежуток короче получаса. Так экран или сон нельзя
        использовать, чтобы убрать карточку и получить перерыв, не вставая."""
        tracker = self.tracker
        away = tracker.away_for(start)
        left_before = away is not None and away >= tracker.min_away_s
        credit = (not self.overdue) or left_before or now - start >= UNOBSERVED_CREDIT_S
        tracker.unobserved(start, now, credit)
        if not credit:
            self.console.event("Сон або вимкнений екран не зараховано як перерву: спершу треба було встати.")

    def _ensure_camera(self, now):
        monitor = self.monitor
        if monitor is not None and not monitor.is_alive():
            reason = monitor.error or "потік камери зупинився"
            self.monitor = None
            if not self.ever_ok:
                # Камера не заработала ни разу: разрешение или не та камера, повтор не поможет.
                self.fatal = f"камера не запустилася: {reason.rstrip('.')}. {CAMERA_HINT}"
                return
            self.console.event(f"Камера зникла ({reason}). Пробую знову через {self.backoff:g} с.")
            self.next_start = now + self.backoff
            self.backoff = min(self.backoff * 2, RETRY_MAX_S)
        if self.monitor is None and now >= self.next_start:
            self.monitor = self.make_monitor(self.args)
            self.monitor.start()
            if self.camview and hasattr(self.monitor, "set_fast"):  # окно камеры открыто: новый монитор тоже частит
                self.monitor.set_fast(True)

    def _remind(self, now):
        text = reminder_text(self.tracker.sitting_for(now), self.args.break_min)
        self.reminders += 1
        if not self.overdue:
            self.overdue_since = now
        self.overdue = True
        # Карточка вместо баннера: два сигнала сразу это шум. Звук играет карточка; баннер только если она не показалась.
        if self.card is not None and self._show_card(now, chime=True):
            self.console.event(text)
            return
        shown = self.notify_fn("Час пройтись", text)
        self.console.event(text if shown else text + " (сповіщення недоступні, показав вікно)")

    def _show_card(self, now, chime=False):
        """Пока вы за столом, карточка оранжевая и говорит, что программа вас видит. Как только программа решила, что вы
        встали, она зелёная («перерва йде») с прогрессом; вернулись раньше времени, снова оранжевая."""
        tracker = self.tracker
        away = tracker.away_for(now)
        gained = min(tracker.rest_progress(now), tracker.break_s * 0.99)  # 100% только когда перерыв засчитан
        left = human_duration(tracker.break_s - gained)
        if away is not None:
            mode, title, idea = "walk", "Перерва йде", ""
            body = f"Ви встали, так тримати. Пройдіться ще {left}."
            status = f"✓ Вас немає за столом: {timer_text(away)}"
            self._walking = True
        else:
            mode, title = "alert", "Час пройтись"
            idea = self._idea()
            if self._walking:  # только что вернулись
                self._walking = False
                if gained == 0:  # отлучка оказалась короче минимума и не засчитана: говорим об этом, а не молчим
                    self._short_until = now + 10
            if gained > 0:
                body = f"Ви повернулися. Перерви набрано {timer_text(gained)} із {timer_text(tracker.break_s)}. Пройдіться ще {left}."
            else:
                body = reminder_text(tracker.sitting_for(now) or 0.0, self.args.break_min)
            if now < self._short_until:
                body = f"Відлучка коротша за {human_duration(tracker.min_away_s)} не рахується. {body}"
            status = self._seen_status()
        return self.card.show(title, body, status, gained / tracker.break_s if gained > 0 else None, idea=idea,
                              scale=self._card_scale(now) if mode == "alert" else 1.0, chime=chime, mode=mode)

    def _seen_status(self):
        """Что программа видит сейчас: по последней проверке камеры, а не по сглаженному вердикту (он запаздывает)."""
        if self.monitor is None:
            return "○ Камера недоступна, таймер іде як раніше"
        if self._seen_now:
            return "● Бачу вас за столом"
        if getattr(self.monitor, "upright", False) and not self._typing:
            return "○ Бачу, що ви стоїте: це перерва"
        if self._typing:
            return "● Бачу, що ви працюєте за комп’ютером"
        return "○ Не бачу вас… перевіряю"

    def _idea(self):
        """Идея для текущего напоминания: каждое напоминание новая, подряд не повторяются; в пределах одного напоминания не меняется."""
        key = (self.overdue_since, self.reminders)
        if key != self._idea_key:
            if not self._idea_deck:
                self._idea_deck = random.sample(BREAK_IDEAS, len(BREAK_IDEAS))
                if self._idea_deck[-1] == self._idea_text:  # не начинать новую колоду с только что показанной
                    self._idea_deck.reverse()
            self._idea_key, self._idea_text = key, self._idea_deck.pop()
        return self._idea_text

    def _card_scale(self, now):
        """Чем дольше карточку игнорируют, тем она крупнее: через каждые --grow-after минут чуть больше (на GROW_STEP), до GROW_MAX."""
        grow_s = self.args.grow_after * 60
        if grow_s <= 0 or self.overdue_since is None:
            return 1.0
        return round(min(GROW_MAX, 1.0 + GROW_STEP * int((now - self.overdue_since) // grow_s)), 2)

    def loop_seconds(self):
        """Пауза между шагами: пока смотрят живой кадр, шаги чаще."""
        return FAST_LOOP_S if self.camview else LOOP_SECONDS

    def _send_camera_frame(self):
        """Пока окно «що бачить камера» открыто: на каждую новую проверку камеры шлём кадр с рамками лиц и теми, что
        значат пороги. Кадры только летят в окно, на диск они не попадают."""
        monitor = self.monitor
        checks = getattr(monitor, "checks", 0)
        frame = getattr(monitor, "latest_frame", None)
        if not self.camview or frame is None or checks == self._camview_sent:
            return
        encoded = self.encode_fn(frame)
        if encoded is None:
            return
        data, width, height = encoded
        self._camview_sent = checks
        share = getattr(monitor, "face_share", 0.0)
        self.console.frame({
            "jpeg": base64.b64encode(data).decode("ascii"), "width": width, "height": height,
            "boxes": [[x / width, y / height, w / width, h / height] for x, y, w, h in getattr(monitor, "last_boxes", [])],
            "share": round(share, 4), "seen": bool(self._seen_now),
            "distance_cm": round(distance_cm(share)) if share > 0 else None,
            "desk_cm": self.args.desk_cm, "close_cm": self.args.close_cm,
            "desk_share": getattr(monitor, "desk_share", DESK_SHARE),
        })

    def _distance_now(self):
        face_share = getattr(self.monitor, "face_share", 0.0)
        return distance_cm(face_share) if face_share > 0 and self._seen_now else None

    def _calibrate(self, now):
        """Пока идёт замер, копим расстояния; по окончании берём медиану и ставим порог. Лицо камера видит под углом
        (ноутбук стоит сбоку от монитора), так что абсолютные сантиметры лгут, а привычное значение пользователя нет."""
        if not self._calib_until:
            return
        distance = self._distance_now()
        if distance is not None:
            self._calib_samples.append(distance)
        if now < self._calib_until:
            return
        self._calib_until = 0.0
        if len(self._calib_samples) < CALIBRATE_MIN_SAMPLES:
            self.calibration = {"status": "failed"}
            self.console.event("Не вдалося виміряти звичну посадку: камера вас майже не бачила.")
            return
        samples = sorted(self._calib_samples)
        normal = round(samples[len(samples) // 2])
        close = min(80, max(25, round(normal * CLOSE_RATIO / 5) * 5))
        self.args.close_cm = close
        self.calibration = {"status": "done", "normal_cm": normal, "close_cm": close}
        self.console.event(f"Звична відстань ~{normal} см, попереджаю ближче за {close} см.")

    def _check_close(self, now, quiet):
        """Мягкое предупреждение, если вы долго сидите слишком близко к камере (а значит, к экрану).

        Расстояние оценивается по размеру лица. Считается только непрерывное приближение дольше CLOSE_HOLD_S; если лицо
        на миг пропало (вплотную оно не влезает в кадр), приближение не забывается. Молчим, пока висит карточка «пора
        пройтись» или идёт звонок: там и так внимание занято."""
        if self.args.no_close_warn or self.near is None:
            self._close_since = None
            return
        face_share = getattr(self.monitor, "face_share", 0.0)
        distance = self._distance_now()
        if distance is not None and distance < self.args.close_cm:
            self._close_last = now
            if self._close_since is None:
                self._close_since = now
        elif distance is not None or (self._close_last is not None and now - self._close_last > CLOSE_GAP_S):
            self._close_since = None
        if self._close_since is None or now - self._close_since < CLOSE_HOLD_S:
            return
        if quiet or (self.overdue and self.card is not None and self.card.is_open):
            return
        if self._close_warned is not None and now - self._close_warned < CLOSE_EVERY_S:
            return
        self._close_warned = now
        shown = round(distance_cm(face_share)) if face_share > 0 else round(self.args.close_cm)
        self.console.event(f"Ви близько до екрана (~{shown} см). Відсуньтеся, щоб очі не втомлювались.")
        self.near.show("Ви близько до екрана", f"Зараз приблизно {shown} см. Відсуньтеся: очам так легше.",
                       "", None, scale=0.9, chime=False, mode="near")

    def _show_preview(self, now):
        if self.overdue:  # настоящая карточка уже на экране, пробная была бы путаницей
            return
        card = self.card or self._make_card()
        if card is None:
            return
        self._preview_card = card
        self._preview_until = now + PREVIEW_SECONDS
        card.show("Час пройтись", "Так виглядатиме нагадування. Це лише перегляд, ваш таймер не змінився.",
                  self._seen_status(), None, idea=BREAK_IDEAS[0], chime=True, mode="alert")

    def _end_preview(self):
        self._preview_until = 0.0
        card, self._preview_card = self._preview_card, None
        if card is not None:
            card.close()

    def _sync_card(self, now):
        """Баннер легко смахнуть, поэтому после первого напоминания висит карточка без кнопки закрытия.
        Она показывает, сколько осталось до засчитанного перерыва, и исчезает вместе с ним. На звонке её нет."""
        if self._preview_until:
            if self.overdue or now >= self._preview_until:
                self._end_preview()
            else:
                return
        if self.card is None:
            return
        if not self.overdue or self.quiet:
            if self.card.is_open:
                self.card.close()
            return
        self._show_card(now)

    def _finish_card(self):
        if self.card is not None and self.overdue:
            self.card.finish("Перерву зараховано", "Таймер сидіння скинуто.")
        self.overdue, self.overdue_since = False, None
        self._walking = False

    def _restore_session(self):
        if self.session_file is None:
            return
        try:
            data = json.loads(Path(self.session_file).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        if isinstance(data, dict) and self.tracker.restore(data, self.clock()):
            try:  # карточка «пора пройтись» продолжается с того же места: не с размера ×1 и первого повтора
                if data.get("overdue"):
                    self.overdue, self.overdue_since = True, float(data["overdue_since"])
                    self.reminders = max(1, int(data["reminders"]))
            except (KeyError, TypeError, ValueError):
                self.overdue, self.overdue_since, self.reminders = False, None, 0

    def _save_session(self, now, force=False):
        if self.session_file is None or (not force and now - self._session_saved < SESSION_SAVE_S):
            return
        self._session_saved = now
        try:
            path = Path(self.session_file)
            path.parent.mkdir(parents=True, exist_ok=True)
            temp = path.with_suffix(".tmp")
            snapshot = {**self.tracker.snapshot(), "overdue": self.overdue, "overdue_since": self.overdue_since,
                        "reminders": self.reminders}
            temp.write_text(json.dumps(snapshot), encoding="utf-8")
            os.replace(temp, path)
        except OSError:
            pass

    def close(self):
        self._save_session(self.clock(), force=True)
        if self.card is not None:
            self.card.close()
        if self.near is not None:
            self.near.close()
        if self.monitor is not None:
            self.monitor.stop()
            self.monitor.join(timeout=self.sa.CHECK_INTERVAL_SECONDS * 2)

    def summary(self):
        now = self.clock()
        longest = max(self.tracker.longest_s, self.tracker.sitting_for(now) or 0.0)
        return f"Підсумок: перерв зараховано {self.tracker.breaks}, найдовша сесія {format_duration(longest)}."


def run(args, step_away, env=None):
    env = env or Env(session_file=SESSION_FILE)
    instance_lock = (env.lock or acquire_instance_lock)()  # держим до конца работы
    if instance_lock is None:
        (env.console or (JsonConsole() if args.json else Console())).event(
            "Вже запущено: застосунок у рядку меню або інший термінал. Зупиніть його й запустіть знову.")
        return 1
    app = Reminder(args, step_away, env)
    calls = "" if args.no_call_detect else ", на дзвінках мовчу"
    app.console.event(f"Час пройтись {VERSION} від {AUTHOR}. Стежу за камерою {args.camera}. Ліміт {args.limit:g} хв, перерва від {args.break_min:g} хв{calls}. Ctrl+C: вихід.")
    try:
        while app.fatal is None and not app.stop_requested and not getattr(app.console, "closed", False):
            app.step(app.clock())
            app.sleep(app.loop_seconds())
    except KeyboardInterrupt:
        pass
    finally:
        app.close()
    app.console.event(app.summary())
    if app.fatal:
        app.console.event(f"Зупинено: {app.fatal}")
        return 1
    return 0


def doctor(args, step_away, out=print, sleep=time.sleep):
    """Перевірка того, що потрібно саме цьому застосунку: камера, модель, обличчя, сповіщення, картка, дзвінки."""
    out("Діагностика")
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
            out(f"- Камера {args.camera}    : НЕМАЄ КАДРІВ. Дозвольте доступ до камери вашому терміналу: "
                "Системні налаштування → Конфіденційність і безпека → Камера")
            failures += 1
        else:
            out(f"- Камера {args.camera}    : OK, кадри йдуть ({frame.shape[1]}x{frame.shape[0]})")
    except RuntimeError as error:
        out(f"- Камера {args.camera}    : ПОМИЛКА. {error} {CAMERA_HINT}")
        failures += 1

    if frame is not None:
        monitor = None
        try:
            monitor = step_away.PresenceMonitor(camera_index=args.camera, desk_share=share_for_distance(args.desk_cm))
            found, _ = monitor._detect_face(None, frame)
            out("- Модель        : OK, завантажується й працює (модель обличчя дальнього радіуса)")
            share = monitor.face_share
            if share <= 0:
                out("- Обличчя       : не знайдено. Сядьте перед камерою як зазвичай і запустіть ще раз")
            else:
                cm = distance_cm(share)
                seen = f"займає {share:.0%} ширини кадру, це приблизно {cm:.0f} см до камери (оцінка груба)"
                if not found and getattr(monitor, "upright", False):
                    out(f"- Обличчя       : знайдено, {seen}, але високо в кадрі: програма вважає, що ви стоїте. "
                        "Сядьте як зазвичай і запустіть ще раз")
                elif not found:
                    out(f"- Обличчя       : знайдено, але далеко: {seen}. Поріг «за столом» {args.desk_cm:g} см: далі "
                        "програма вважає, що вас немає. Сядьте ближче або збільште --desk-cm")
                else:
                    reserve = args.desk_cm / cm
                    verdict = "OK" if reserve >= 1.25 else "НА МЕЖІ: трохи далі, і програма вирішить, що ви пішли"
                    out(f"- Обличчя       : знайдено, {seen}. Поріг «за столом» {args.desk_cm:g} см, запас ×{reserve:.1f}. {verdict}")
        except Exception as error:
            out(f"- Модель        : ПОМИЛКА. {error}")
            failures += 1
        finally:
            if monitor is not None and hasattr(monitor, "release"):
                monitor.release()

    outcome = notify_outcome("Час пройтись", "Перевірка: якщо ви це бачите, сповіщення працюють.", prompt=True)
    out(f"- Сповіщення    : {describe_delivery(outcome)}")
    if outcome not in OK_OUTCOMES:
        failures += 1

    if CardWindow.available():
        card = CardWindow()
        card.show("Перевірка картки", "Якщо ви бачите цю картку в куті екрана, вона працює. Зараз вона зникне.")
        sleep(3)
        card.finish("Картка працює", "")
        out("- Картка        : показано на 3 секунди у правому верхньому куті екрана; ви її бачили?")
    else:
        out("- Картка        : не зібрано (з неї складається нагадування, що висить до перерви): ./notifier/build.sh")

    mic = mic_in_use()
    names = {True: "зайнятий дзвінком (диктування в Handy не рахується)", False: "вільний", None: "визначити не вдалося"}
    out(f"- Мікрофон      : {names[mic]}. Зайдіть у дзвінок і запустіть ще раз: має бути «зайнятий»")

    idle = step_away._input_idle_seconds()
    out("- Введення      : " + ("не визначити" if idle is None else f"{idle:.0f} с від останнього натискання чи руху миші"))

    out("")
    out(f"Потрібна увага: {failures}." if failures else "Усе потрібне працює.")
    return 1 if failures else 0


def parse_args(argv):
    parser = argparse.ArgumentParser(description="Нагадування пройтися, якщо довго сидите",
                                     epilog=f"Автор: {AUTHOR} ({AUTHOR_URL})")
    parser.add_argument("--version", action="version", version=f"Час пройтись {VERSION}, автор {AUTHOR} ({AUTHOR_URL})")
    parser.add_argument("--limit", type=float, default=DEFAULT_LIMIT_MIN,
                        help="скільки хвилин можна сидіти поспіль (за замовчуванням %(default)s)")
    parser.add_argument("--break-min", type=float, default=DEFAULT_BREAK_MIN,
                        help="скільки хвилин поза столом потрібно для перерви (за замовчуванням %(default)s)")
    parser.add_argument("--break-window", type=float, default=DEFAULT_BREAK_WINDOW_MIN,
                        help="за скільки хвилин відлучки складаються в одну перерву, 0: потрібна одна безперервна (за замовчуванням %(default)s)")
    parser.add_argument("--remind-every", type=float, default=DEFAULT_REMIND_EVERY_MIN,
                        help="як часто повторювати нагадування, поки ви сидите (за замовчуванням %(default)s хв)")
    parser.add_argument("--after-call", type=float, default=DEFAULT_AFTER_CALL_MIN,
                        help="скільки хвилин мовчати після дзвінка (за замовчуванням %(default)s)")
    parser.add_argument("--no-call-detect", action="store_true",
                        help="не мовчати на дзвінках (якщо мікрофон зайнятий увесь день)")
    parser.add_argument("--ignore-mic-app", action="append", default=[], metavar="НАЗВА",
                        help="не вважати дзвінком мікрофон цієї програми (назва як у папці НАЗВА.app; Handy вже враховано), "
                             "можна повторювати")
    parser.add_argument("--camera", type=int, default=0,
                        help="номер камери; якщо ввімкнулась не та (iPhone, зовнішня), спробуйте 1 (за замовчуванням %(default)s)")
    parser.add_argument("--close-cm", type=float, default=CLOSE_CM,
                        help="ближче скількох сантиметрів від камери попереджати «ви близько до екрана» "
                             "(за замовчуванням %(default)s)")
    parser.add_argument("--no-close-warn", action="store_true",
                        help="не попереджати, що ви сидите надто близько до екрана")
    parser.add_argument("--desk-cm", type=float, default=DESK_CM,
                        help="далі скількох сантиметрів від камери (оцінка за розміром обличчя) ви не за столом "
                             "(за замовчуванням %(default)s)")
    parser.add_argument("--grow-after", type=float, default=DEFAULT_GROW_AFTER_MIN,
                        help="через скільки хвилин ігнорування картка стає більшою (і ще раз через стільки ж), "
                             "0: не рости (за замовчуванням %(default)s)")
    parser.add_argument("--screen", choices=("cursor", "main"), default="cursor",
                        help="на якому екрані показувати картку: cursor (де курсор, переходить за вами) або main "
                             "(основний) (за замовчуванням %(default)s)")
    parser.add_argument("--no-card", action="store_true",
                        help="не показувати картку, що висить до зарахованої перерви (лише сповіщення)")
    parser.add_argument("--json", action="store_true",
                        help="виводити події й стан рядками JSON (для застосунку в рядку меню)")
    parser.add_argument("--control-stdin", action="store_true",
                        help="приймати команди pause [хв], resume, quit зі stdin (для застосунку в рядку меню)")
    parser.add_argument("--debug", action="store_true",
                        help="друкувати результат кожної перевірки; кадри камери зберігаються в .debug_frames/")
    parser.add_argument("--doctor", action="store_true", help="перевірити камеру, модель, сповіщення, картку та дзвінки")
    parser.add_argument("--test-notify", action="store_true", help="показати тестове сповіщення й вийти")
    args = parser.parse_args(argv)
    for name in ("limit", "break_min", "remind_every", "desk_cm"):
        if getattr(args, name) <= 0:
            parser.error(f"--{name.replace('_', '-')} має бути більше за нуль")
    if args.grow_after < 0:
        parser.error("--grow-after не може бути від’ємним")
    return args


def main(argv=None):
    args = parse_args(argv)
    if args.test_notify:
        outcome = notify_outcome("Час пройтись", "Тестове сповіщення: якщо ви це бачите, усе працює.", prompt=True)
        print(f"Сповіщення: {describe_delivery(outcome)}")
        return 0 if outcome in OK_OUTCOMES else 1
    step_away = load_step_away()
    if args.doctor:
        return doctor(args, step_away)
    return run(args, step_away)


if __name__ == "__main__":
    sys.exit(main())
