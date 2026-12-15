"""Texts of the engine (terminal, card, notifications, --doctor, --help): English by default, Ukrainian as an option.

The language is chosen once at start: --lang, then the PORA_LANG environment variable, then English. The Ukrainian
strings are exactly the ones the program used before translations existed, so switching to "uk" changes nothing for
people who already use it that way.

To add a language: copy the EN dictionary, translate the values (keep the {placeholders}), add the code to LANGS and,
if its plural rules differ, teach plural() about it. tests/test_l10n.py checks that every language has the same keys
and the same placeholders, and that every key used in the code exists.
"""

import os

DEFAULT_LANG = "en"
LANGS = ("en", "uk")
ENV_VAR = "PORA_LANG"

_current = DEFAULT_LANG


def normalize(value):
    """'uk', 'UK', 'uk_UA', 'uk-UA', 'ua' -> 'uk'; 'en_US' -> 'en'; anything else -> None."""
    if not value:
        return None
    code = str(value).strip().lower().replace("-", "_").split("_")[0]
    code = {"ua": "uk"}.get(code, code)
    return code if code in LANGS else None


def resolve(value=None, env=None):
    """Explicit value, then PORA_LANG, then the default."""
    env = os.environ if env is None else env
    return normalize(value) or normalize(env.get(ENV_VAR)) or DEFAULT_LANG


def set_language(lang):
    global _current
    _current = normalize(lang) or DEFAULT_LANG


def get_language():
    return _current


def t(key, **values):
    """The text for `key` in the current language, with {placeholders} filled in. Falls back to English."""
    text = CATALOG[_current].get(key)
    if text is None:
        text = CATALOG[DEFAULT_LANG][key]
    if "{" in text:
        values.setdefault("app", CATALOG[_current]["app.name"])
        text = text.format(**values)
    return text


def plural(key, n):
    """Word form for a number. Ukrainian: 1 хвилину, 2 хвилини, 5 хвилин; English: 1 minute, 2 minutes."""
    forms = CATALOG[_current].get(key) or CATALOG[DEFAULT_LANG][key]
    n = abs(int(n))
    if len(forms) == 2:
        return forms[0] if n == 1 else forms[1]
    if n % 10 == 1 and n % 100 != 11:
        return forms[0]
    if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14:
        return forms[1]
    return forms[2]


EN = {
    "app.name": "Time to Walk",

    "idea.prefix": "Idea: ",
    "idea.1": "drink a glass of water.",
    "idea.2": "stretch, arms up, shoulders back.",
    "idea.3": "walk to a window and look into the distance.",
    "idea.4": "walk to the kitchen and back.",

    "camera.hint": "Allow camera access for your terminal: System Settings → Privacy & Security → Camera "
                   "(if macOS just asked, click “Allow” and run again). "
                   "If you have several cameras (iPhone, external), try --camera 1.",
    "camera.stream_stopped": "the camera stream stopped",

    "unit.hour": ("hour", "hours"),
    "unit.minute": ("minute", "minutes"),
    "unit.second": ("second", "seconds"),
    "duration.zero": "0 seconds",

    "reminder.text": "You have been sitting for {sitting}. Stand up and walk for {walk}.",
    "reminder.windowed": " (notifications unavailable, showed a window)",

    "status.away": "You are away from the desk. The sitting timer is not running.",
    "status.sitting": "Sitting: {time}",
    "status.until_reminder": " | reminder in: {time}",
    "status.time_to_walk": " | time to walk!",
    "status.break": " | break: {have} of {need}",
    "status.away_for": " | away for {time}",
    "status.distance": " | ~{cm} cm from the camera",
    "status.paused": " | paused",
    "status.call": " | on a call: silent",
    "status.camera_paused": " | camera: paused",
    "status.screen_off": "Screen is off: the camera is off too",

    "delivery.delivered": "sent on behalf of “{app}”. No banner? Check Focus mode and the style under "
                          "System Settings → Notifications → {app}",
    "delivery.not-determined": "permission has not been granted yet, showed a window. Run --test-notify and click “Allow”",
    "delivery.denied": "denied, showed a window. System Settings → Notifications → {app} → Allow notifications",
    "delivery.no-banner": "allowed, but the style is “None”, showed a window. "
                          "System Settings → Notifications → {app} → “Banners”",
    "delivery.timeout": "no answer to the permission prompt, showed a window. Run --doctor again and click “Allow”",
    "delivery.osascript-ok": "sent through osascript on behalf of Script Editor. On macOS 15 such notifications are "
                             "silently not shown: build the notifier app with ./notifier/build.sh",
    "delivery.osascript-failed": "the system did not accept it, showed a window. Build the notifier app: ./notifier/build.sh",
    "delivery.error": "notifier app ERROR ({outcome}), showed a window. Rebuild it: ./notifier/build.sh",

    "event.break_counted": "Break counted ({n} in total). Sitting timer reset.",
    "event.call_started": "Call started: reminders postponed.",
    "event.call_ended_quiet": "Call ended, staying quiet for {minutes} more min.",
    "event.call_ended": "Call ended.",
    "event.quiet_over": "Reminders are back on.",
    "event.screen_off": "Screen is off or locked: camera closed.",
    "event.screen_on": "Screen is on again: camera opened.",
    "event.sleep_not_counted": "Sleep or a dark screen was not counted as a break: you had to get up first.",
    "event.camera_lost": "Camera lost ({reason}). Retrying in {seconds} s.",
    "event.calibration_failed": "Could not measure your usual sitting distance: the camera hardly saw you.",
    "event.calibration_done": "Your usual distance is ~{normal} cm, I will warn you when you are closer than {close} cm.",
    "event.close_warning": "You are close to the screen (~{cm} cm). Move back so your eyes do not get tired.",
    "fatal.camera": "the camera failed to start: {reason}. {hint}",
    "run.already": "Already running: the menu bar app or another terminal. Stop it and run again.",
    "run.banner": "{app} {version} by {author}. Watching camera {camera}. Limit {limit} min, break from {brk} min{calls}. "
                  "Press Ctrl+C to quit.",
    "run.banner_calls": ", silent during calls",
    "run.stopped": "Stopped: {reason}",
    "run.summary": "Summary: {breaks} breaks counted, longest session {longest}.",

    "card.alert.title": "Time to walk",
    "card.walk.title": "Break in progress",
    "card.walk.body": "You got up, keep it up. Walk for {left} more.",
    "card.walk.status": "✓ You are away from the desk: {time}",
    "card.back.body": "You are back. Break so far: {have} of {need}. Walk for {left} more.",
    "card.short.body": "An absence shorter than {min} does not count. {rest}",
    "card.done.title": "Break counted",
    "card.done.body": "Sitting timer reset.",
    "card.near.title": "You are close to the screen",
    "card.near.body": "About {cm} cm right now. Move back: it is easier on your eyes.",
    "card.preview.body": "This is how the reminder will look. It is only a preview, your timer did not change.",
    "seen.no_camera": "○ Camera unavailable, the timer keeps going as before",
    "seen.seen": "● I see you at the desk",
    "seen.typing": "● I can see you are working at the computer",
    "seen.not_seen": "○ I don't see you… checking",

    "doctor.title": "Diagnostics",
    "doctor.camera.noframes": "- Camera {n}     : NO FRAMES. Allow camera access for your terminal: "
                              "System Settings → Privacy & Security → Camera",
    "doctor.camera.ok": "- Camera {n}     : OK, frames are arriving ({w}x{h})",
    "doctor.camera.error": "- Camera {n}     : ERROR. {error} {hint}",
    "doctor.model.ok": "- Model          : OK, loads and runs (far-range face model)",
    "doctor.model.error": "- Model          : ERROR. {error}",
    "doctor.face.none": "- Face           : not found. Sit in front of the camera as usual and run again",
    "doctor.face.share": "takes {share} of the frame width, about {cm} cm from the camera (rough estimate)",
    "doctor.face.far": "- Face           : found, but far away: {seen}. The “at the desk” limit is {desk} cm: farther than "
                       "that the program thinks you are not there. Sit closer or raise --desk-cm",
    "doctor.face.edge": "ON THE EDGE: a bit farther and the program will decide you left",
    "doctor.face.ok": "- Face           : found, {seen}. The “at the desk” limit is {desk} cm, margin ×{reserve}. {verdict}",
    "doctor.notify.title": "Time to Walk",
    "doctor.notify.body": "Check: if you can see this, notifications work.",
    "doctor.notify": "- Notification   : {text}",
    "doctor.card.title": "Card check",
    "doctor.card.body": "If you can see this card in the corner of the screen, it works. It will disappear now.",
    "doctor.card.done": "The card works",
    "doctor.card.shown": "- Card           : shown for 3 seconds in the top-right corner of the screen; did you see it?",
    "doctor.card.missing": "- Card           : not built (the reminder that stays until a break is made of it): "
                           "./notifier/build.sh",
    "doctor.mic": "- Microphone     : {state}. Join a call and run again: it should say “busy”",
    "doctor.mic.busy": "busy with a call (dictation in Handy does not count)",
    "doctor.mic.free": "free",
    "doctor.mic.unknown": "could not be determined",
    "doctor.input": "- Input          : {text}",
    "doctor.input.unknown": "cannot be determined",
    "doctor.input.idle": "{seconds} s since the last key press or mouse move",
    "doctor.attention": "Needs attention: {n}.",
    "doctor.ok": "Everything needed works.",
    "test_notify.body": "Test notification: if you can see this, everything works.",
    "test_notify.result": "Notification: {text}",
    "notifier.no_answer": "error: no answer from the notifier app",

    "cli.description": "Reminds you to walk if you sit for too long",
    "cli.epilog": "Author: {author} ({url})",
    "cli.version": "{app} {version}, author {author} ({url})",
    "help.lang": "interface language: en or uk (default: PORA_LANG, else %(default)s)",
    "help.limit": "how many minutes you may sit in a row (default %(default)s)",
    "help.break_min": "minutes away from the desk needed for a break (default %(default)s)",
    "help.break_window": "window in minutes in which absences add up to one break, 0: one continuous break is needed "
                         "(default %(default)s)",
    "help.remind_every": "how often to repeat the reminder while you keep sitting (default %(default)s min)",
    "help.after_call": "how many minutes to stay silent after a call (default %(default)s)",
    "help.no_call_detect": "do not stay silent on calls (if the microphone is busy all day)",
    "help.ignore_mic_app": "do not treat this program's microphone use as a call (name as in the NAME.app folder; "
                           "Handy is already handled), can be repeated",
    "help.metavar_name": "NAME",
    "help.camera": "camera index; if the wrong one starts (iPhone, external), try 1 (default %(default)s)",
    "help.close_cm": "warn “you are close to the screen” when closer to the camera than this many centimetres "
                     "(default %(default)s)",
    "help.no_close_warn": "do not warn that you sit too close to the screen",
    "help.desk_cm": "farther from the camera than this many centimetres (estimated from the face size) you are not at the "
                    "desk (default %(default)s)",
    "help.grow_after": "after how many minutes of being ignored the card gets bigger (and once more after the same time), "
                       "0: never grow (default %(default)s)",
    "help.screen": "which screen shows the card: cursor (where the cursor is, follows you) or main (the primary one) "
                   "(default %(default)s)",
    "help.no_card": "do not show the card that stays until a break is counted (notifications only)",
    "help.json": "print events and state as JSON lines (for the menu bar app)",
    "help.control_stdin": "read commands pause [min], resume, quit from stdin (for the menu bar app)",
    "help.debug": "print the result of every check; camera frames are saved to .debug_frames/",
    "help.doctor": "check the camera, model, notifications, card and calls",
    "help.test_notify": "show a test notification and exit",
    "error.positive": "--{name} must be greater than zero",
    "error.grow_negative": "--grow-after cannot be negative",
}

UK = {
    "app.name": "Час пройтись",

    "idea.prefix": "Ідея: ",
    "idea.1": "випийте склянку води.",
    "idea.2": "потягніться, руки вгору, плечі назад.",
    "idea.3": "підійдіть до вікна й подивіться вдалину.",
    "idea.4": "пройдіться до кухні й назад.",

    "camera.hint": "Дозвольте доступ до камери вашому терміналу: Системні налаштування → Конфіденційність і безпека → Камера "
                   "(якщо macOS щойно запитала, натисніть «Дозволити» й запустіть знову). "
                   "Якщо камер кілька (iPhone, зовнішня), спробуйте --camera 1.",
    "camera.stream_stopped": "потік камери зупинився",

    "unit.hour": ("годину", "години", "годин"),
    "unit.minute": ("хвилину", "хвилини", "хвилин"),
    "unit.second": ("секунду", "секунди", "секунд"),
    "duration.zero": "0 секунд",

    "reminder.text": "Ви сидите вже {sitting}. Встаньте й пройдіться {walk}.",
    "reminder.windowed": " (сповіщення недоступні, показав вікно)",

    "status.away": "Вас немає за столом. Таймер сидіння не йде.",
    "status.sitting": "Сидите: {time}",
    "status.until_reminder": " | до нагадування: {time}",
    "status.time_to_walk": " | час пройтися!",
    "status.break": " | перерва: {have} із {need}",
    "status.away_for": " | вас немає {time}",
    "status.distance": " | до камери ~{cm} см",
    "status.paused": " | пауза",
    "status.call": " | дзвінок: мовчу",
    "status.camera_paused": " | камера: пауза",
    "status.screen_off": "Екран вимкнено: камера теж",

    "delivery.delivered": "надіслано від імені «{app}». Банера немає? Перевірте режим «Фокус» і стиль у Системних "
                          "налаштуваннях → Сповіщення → {app}",
    "delivery.not-determined": "дозвіл ще не видано, показано вікно. Запустіть --test-notify і натисніть «Дозволити»",
    "delivery.denied": "заборонено, показано вікно. Системні налаштування → Сповіщення → {app} → Дозволити сповіщення",
    "delivery.no-banner": "дозволені, але стиль «Немає», показано вікно. "
                          "Системні налаштування → Сповіщення → {app} → «Банери»",
    "delivery.timeout": "не дочекалися відповіді на запит дозволу, показано вікно. Запустіть --doctor знову й натисніть «Дозволити»",
    "delivery.osascript-ok": "надіслано через osascript від імені Script Editor. На macOS 15 такі сповіщення мовчки не "
                             "показуються: зберіть застосунок-сповіщувач командою ./notifier/build.sh",
    "delivery.osascript-failed": "система не прийняла, показано вікно. Зберіть застосунок-сповіщувач: ./notifier/build.sh",
    "delivery.error": "ПОМИЛКА застосунку-сповіщувача ({outcome}), показано вікно. Перезберіть його: ./notifier/build.sh",

    "event.break_counted": "Перерву зараховано (усього {n}). Таймер сидіння скинуто.",
    "event.call_started": "Дзвінок розпочався: нагадування відкладено.",
    "event.call_ended_quiet": "Дзвінок закінчився, мовчу ще {minutes} хв.",
    "event.call_ended": "Дзвінок закінчився.",
    "event.quiet_over": "Нагадування знову ввімкнено.",
    "event.screen_off": "Екран вимкнено або заблоковано: камеру закрито.",
    "event.screen_on": "Екран знову ввімкнено: камеру відкрито.",
    "event.sleep_not_counted": "Сон або вимкнений екран не зараховано як перерву: спершу треба було встати.",
    "event.camera_lost": "Камера зникла ({reason}). Пробую знову через {seconds} с.",
    "event.calibration_failed": "Не вдалося виміряти звичну посадку: камера вас майже не бачила.",
    "event.calibration_done": "Звична відстань ~{normal} см, попереджаю ближче за {close} см.",
    "event.close_warning": "Ви близько до екрана (~{cm} см). Відсуньтеся, щоб очі не втомлювались.",
    "fatal.camera": "камера не запустилася: {reason}. {hint}",
    "run.already": "Вже запущено: застосунок у рядку меню або інший термінал. Зупиніть його й запустіть знову.",
    "run.banner": "{app} {version} від {author}. Стежу за камерою {camera}. Ліміт {limit} хв, перерва від {brk} хв{calls}. "
                  "Ctrl+C: вихід.",
    "run.banner_calls": ", на дзвінках мовчу",
    "run.stopped": "Зупинено: {reason}",
    "run.summary": "Підсумок: перерв зараховано {breaks}, найдовша сесія {longest}.",

    "card.alert.title": "Час пройтись",
    "card.walk.title": "Перерва йде",
    "card.walk.body": "Ви встали, так тримати. Пройдіться ще {left}.",
    "card.walk.status": "✓ Вас немає за столом: {time}",
    "card.back.body": "Ви повернулися. Перерви набрано {have} із {need}. Пройдіться ще {left}.",
    "card.short.body": "Відлучка коротша за {min} не рахується. {rest}",
    "card.done.title": "Перерву зараховано",
    "card.done.body": "Таймер сидіння скинуто.",
    "card.near.title": "Ви близько до екрана",
    "card.near.body": "Зараз приблизно {cm} см. Відсуньтеся: очам так легше.",
    "card.preview.body": "Так виглядатиме нагадування. Це лише перегляд, ваш таймер не змінився.",
    "seen.no_camera": "○ Камера недоступна, таймер іде як раніше",
    "seen.seen": "● Бачу вас за столом",
    "seen.typing": "● Бачу, що ви працюєте за комп’ютером",
    "seen.not_seen": "○ Не бачу вас… перевіряю",

    "doctor.title": "Діагностика",
    "doctor.camera.noframes": "- Камера {n}    : НЕМАЄ КАДРІВ. Дозвольте доступ до камери вашому терміналу: "
                              "Системні налаштування → Конфіденційність і безпека → Камера",
    "doctor.camera.ok": "- Камера {n}    : OK, кадри йдуть ({w}x{h})",
    "doctor.camera.error": "- Камера {n}    : ПОМИЛКА. {error} {hint}",
    "doctor.model.ok": "- Модель        : OK, завантажується й працює (модель обличчя дальнього радіуса)",
    "doctor.model.error": "- Модель        : ПОМИЛКА. {error}",
    "doctor.face.none": "- Обличчя       : не знайдено. Сядьте перед камерою як зазвичай і запустіть ще раз",
    "doctor.face.share": "займає {share} ширини кадру, це приблизно {cm} см до камери (оцінка груба)",
    "doctor.face.far": "- Обличчя       : знайдено, але далеко: {seen}. Поріг «за столом» {desk} см: далі програма вважає, "
                       "що вас немає. Сядьте ближче або збільште --desk-cm",
    "doctor.face.edge": "НА МЕЖІ: трохи далі, і програма вирішить, що ви пішли",
    "doctor.face.ok": "- Обличчя       : знайдено, {seen}. Поріг «за столом» {desk} см, запас ×{reserve}. {verdict}",
    "doctor.notify.title": "Час пройтись",
    "doctor.notify.body": "Перевірка: якщо ви це бачите, сповіщення працюють.",
    "doctor.notify": "- Сповіщення    : {text}",
    "doctor.card.title": "Перевірка картки",
    "doctor.card.body": "Якщо ви бачите цю картку в куті екрана, вона працює. Зараз вона зникне.",
    "doctor.card.done": "Картка працює",
    "doctor.card.shown": "- Картка        : показано на 3 секунди у правому верхньому куті екрана; ви її бачили?",
    "doctor.card.missing": "- Картка        : не зібрано (з неї складається нагадування, що висить до перерви): "
                           "./notifier/build.sh",
    "doctor.mic": "- Мікрофон      : {state}. Зайдіть у дзвінок і запустіть ще раз: має бути «зайнятий»",
    "doctor.mic.busy": "зайнятий дзвінком (диктування в Handy не рахується)",
    "doctor.mic.free": "вільний",
    "doctor.mic.unknown": "визначити не вдалося",
    "doctor.input": "- Введення      : {text}",
    "doctor.input.unknown": "не визначити",
    "doctor.input.idle": "{seconds} с від останнього натискання чи руху миші",
    "doctor.attention": "Потрібна увага: {n}.",
    "doctor.ok": "Усе потрібне працює.",
    "test_notify.body": "Тестове сповіщення: якщо ви це бачите, усе працює.",
    "test_notify.result": "Сповіщення: {text}",
    "notifier.no_answer": "error: застосунок не відповів",

    "cli.description": "Нагадування пройтися, якщо довго сидите",
    "cli.epilog": "Автор: {author} ({url})",
    "cli.version": "{app} {version}, автор {author} ({url})",
    "help.lang": "мова інтерфейсу: en або uk (за замовчуванням PORA_LANG, інакше %(default)s)",
    "help.limit": "скільки хвилин можна сидіти поспіль (за замовчуванням %(default)s)",
    "help.break_min": "скільки хвилин поза столом потрібно для перерви (за замовчуванням %(default)s)",
    "help.break_window": "за скільки хвилин відлучки складаються в одну перерву, 0: потрібна одна безперервна "
                         "(за замовчуванням %(default)s)",
    "help.remind_every": "як часто повторювати нагадування, поки ви сидите (за замовчуванням %(default)s хв)",
    "help.after_call": "скільки хвилин мовчати після дзвінка (за замовчуванням %(default)s)",
    "help.no_call_detect": "не мовчати на дзвінках (якщо мікрофон зайнятий увесь день)",
    "help.ignore_mic_app": "не вважати дзвінком мікрофон цієї програми (назва як у папці НАЗВА.app; Handy вже враховано), "
                           "можна повторювати",
    "help.metavar_name": "НАЗВА",
    "help.camera": "номер камери; якщо ввімкнулась не та (iPhone, зовнішня), спробуйте 1 (за замовчуванням %(default)s)",
    "help.close_cm": "ближче скількох сантиметрів від камери попереджати «ви близько до екрана» "
                     "(за замовчуванням %(default)s)",
    "help.no_close_warn": "не попереджати, що ви сидите надто близько до екрана",
    "help.desk_cm": "далі скількох сантиметрів від камери (оцінка за розміром обличчя) ви не за столом "
                    "(за замовчуванням %(default)s)",
    "help.grow_after": "через скільки хвилин ігнорування картка стає більшою (і ще раз через стільки ж), "
                       "0: не рости (за замовчуванням %(default)s)",
    "help.screen": "на якому екрані показувати картку: cursor (де курсор, переходить за вами) або main "
                   "(основний) (за замовчуванням %(default)s)",
    "help.no_card": "не показувати картку, що висить до зарахованої перерви (лише сповіщення)",
    "help.json": "виводити події й стан рядками JSON (для застосунку в рядку меню)",
    "help.control_stdin": "приймати команди pause [хв], resume, quit зі stdin (для застосунку в рядку меню)",
    "help.debug": "друкувати результат кожної перевірки; кадри камери зберігаються в .debug_frames/",
    "help.doctor": "перевірити камеру, модель, сповіщення, картку та дзвінки",
    "help.test_notify": "показати тестове сповіщення й вийти",
    "error.positive": "--{name} має бути більше за нуль",
    "error.grow_negative": "--grow-after не може бути від’ємним",
}

CATALOG = {"en": EN, "uk": UK}
