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
    "idea.5": "do 10 slow squats.",
    "idea.6": "roll your shoulders backward and forward, 10 times each.",
    "idea.7": "climb a flight of stairs and come back down.",
    "idea.8": "loosen your neck: tilt left, right, forward.",
    "idea.9": "look into the distance for 20 seconds and blink.",
    "idea.10": "step out onto a balcony or into the yard and breathe some fresh air.",
    "idea.11": "stand by the window for a minute with your back straight.",
    "idea.12": "make tea or coffee, but not at your desk.",
    "idea.13": "stretch your wrists: palms forward, then toward you.",
    "idea.14": "rise onto your toes 10 times.",
    "idea.15": "reply to a friend or family while standing.",
    "idea.16": "take five deep breaths: slow in, long out.",
    "idea.17": "walk through the rooms and air one of them out.",
    "idea.18": "bend toward your toes a few times, knees relaxed.",
    "idea.19": "wash your hands and face with cool water.",
    "idea.20": "take a phone call on your feet, pacing the room.",
    "idea.21": "rotate your torso: hands on hips, circles both ways.",
    "idea.22": "eat a piece of fruit or some nuts in the kitchen, not at the computer.",
    "idea.23": "rub your palms together and rest them over your eyes for half a minute.",
    "idea.24": "do lunges: 8 on each leg.",
    "idea.25": "stand against a wall so your back, shoulders and head touch it.",
    "idea.26": "water the plants or tidy something on a shelf.",
    "idea.27": "walk a lap around your home or office.",
    "idea.28": "stretch your thighs: standing, pull your heel toward your buttock.",
    "idea.29": "do 10 wall push-ups.",
    "idea.30": "stretch: interlace your fingers and raise your arms overhead.",
    "idea.31": "lean on the windowsill and stretch your calves.",
    "idea.32": "make a few hip circles, hands on hips.",
    "idea.33": "loosen your hands: clench your fists and open them 10 times.",
    "idea.34": "turn your head left and right, holding each side for 5 seconds.",
    "idea.35": "tuck your chin to your chest and slowly lift your head.",
    "idea.36": "squeeze your shoulder blades together and hold for 5 seconds.",
    "idea.37": "stretch your sides: bend sideways with one arm raised.",
    "idea.38": "stand on one leg for half a minute, then on the other.",
    "idea.39": "walk on tiptoe to the kitchen and back.",
    "idea.40": "walk down the hallway on your heels.",
    "idea.41": "do 15 knee raises toward your chest, on the spot.",
    "idea.42": "shake out your arms and legs as if shedding tension.",
    "idea.43": "breathe with your belly: 5 slow breaths.",
    "idea.44": "pour yourself some water and drink it by the window.",
    "idea.45": "sip some warm tea while standing.",
    "idea.46": "look at the farthest object outside the window.",
    "idea.47": "look left, right, up and down without moving your head.",
    "idea.48": "close your eyes for 20 seconds and relax your face.",
    "idea.49": "blink quickly 10 times, then open your eyes wide.",
    "idea.50": "massage your temples with your fingertips for half a minute.",
    "idea.51": "knead your neck and shoulders with your palms.",
    "idea.52": "rub your ears and the back of your head to get the blood flowing.",
    "idea.53": "massage your palms: press your thumb into the center of the other palm.",
    "idea.54": "reach your arms forward and pull your fingers back toward you.",
    "idea.55": "hold a plank for 20 seconds.",
    "idea.56": "do 10 squats with a pause at the bottom.",
    "idea.57": "do 8 forward lunges on each leg.",
    "idea.58": "jump in place for half a minute.",
    "idea.59": "stretch a few times, like after waking up.",
    "idea.60": "stand in a doorway and open your chest, hands on the frame.",
    "idea.61": "rise onto your toes and lower slowly, 15 times.",
    "idea.62": "put a foot on a chair and reach toward it.",
    "idea.63": "stretch your forearm: palm up, fingers pointing down.",
    "idea.64": "stroll to the nearest shop for something small.",
    "idea.65": "go outside for at least 3 minutes.",
    "idea.66": "walk once around the building or block.",
    "idea.67": "go up and down the stairs twice.",
    "idea.68": "walk while talking out loud about what you plan next.",
    "idea.69": "call someone and talk while walking around the room.",
    "idea.70": "record a voice message while pacing the room.",
    "idea.71": "write down three things for today while standing at the window.",
    "idea.72": "jot down on paper one thought that keeps circling in your head.",
    "idea.73": "clear off your desk what you don't need.",
    "idea.74": "wipe the screen and keyboard.",
    "idea.75": "water the plants or wipe their leaves.",
    "idea.76": "hang up or fold some clothes.",
    "idea.77": "wash the cup you drink from.",
    "idea.78": "take out the trash or recycling if it has piled up.",
    "idea.79": "eat something light: an apple, a banana or nuts.",
    "idea.80": "make water with lemon or mint.",
    "idea.81": "have a snack by the window, not at the computer.",
    "idea.82": "listen to one favorite song, standing and swaying.",
    "idea.83": "dance to a song while it plays.",
    "idea.84": "stand barefoot on the floor and feel the support.",
    "idea.85": "shift your weight from heels to toes a few times.",
    "idea.86": "open a window and take five full breaths.",
    "idea.87": "try box breathing: 4 in, 4 hold, 4 out, 4 pause.",
    "idea.88": "smile and relax your jaw.",
    "idea.89": "drop your shoulders and let them sink down as you exhale.",
    "idea.90": "check your posture: back, shoulders, feet flat on the floor.",
    "idea.91": "adjust the screen height: the top edge at eye level.",
    "idea.92": "hang or put something on a higher shelf: reach up.",
    "idea.93": "do 5 forward bends with a straight back.",
    "idea.94": "twist your torso left and right, holding the chair back.",
    "idea.95": "walk briskly down the hallway for a minute.",
    "idea.96": "shake out your hands and loosen your fingers before the next task.",
    "idea.97": "do a short back stretch: bend forward, arms hanging.",
    "idea.98": "walk placing each foot directly in front of the other.",
    "idea.99": "stand by the window and count three things outside.",
    "idea.100": "think of one pleasant thing that happened today.",
    "idea.101": "message a friend a few words of thanks, standing.",
    "idea.102": "review the plan for the next hour without sitting down.",
    "idea.103": "take a short break without your phone: just stand.",
    "idea.104": "massage your feet with a tennis ball or against the floor.",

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
    "event.call_mic": "Call started, the microphone is used by: {apps}",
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
    "seen.standing": "○ I can see you are standing: that counts as a break",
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
    "doctor.face.high": "- Face           : found, {seen}, but high in the frame: the program thinks you are standing. Sit as usual and run again",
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
    "idea.5": "зробіть 10 присідань, не поспішаючи.",
    "idea.6": "покрутіть плечима назад і вперед по 10 разів.",
    "idea.7": "підніміться сходами на поверх і спустіться.",
    "idea.8": "розімніть шию: нахили вліво, вправо, вперед.",
    "idea.9": "20 секунд дивіться вдалину й поморгайте.",
    "idea.10": "вийдіть на балкон чи подвір’я й вдихніть свіже повітря.",
    "idea.11": "постійте хвилину біля вікна, розправивши спину.",
    "idea.12": "зробіть чай чи каву, але не за столом.",
    "idea.13": "потягніть зап’ястя: долоні вперед, потім до себе.",
    "idea.14": "10 разів підніміться на носки.",
    "idea.15": "відпишіть другові чи рідним, стоячи.",
    "idea.16": "п’ять глибоких вдихів: повільно вдих, довгий видих.",
    "idea.17": "пройдіться по кімнатах і провітріть одну з них.",
    "idea.18": "зробіть кілька нахилів до носків, коліна не напружуйте.",
    "idea.19": "помийте руки й обличчя прохолодною водою.",
    "idea.20": "поговоріть по телефону на ногах, ходячи по кімнаті.",
    "idea.21": "покрутіть тулубом: руки на поясі, кола в обидва боки.",
    "idea.22": "з’їжте фрукт чи горіхи на кухні, не за комп’ютером.",
    "idea.23": "потріть долоні, прикрийте ними очі на пів хвилини.",
    "idea.24": "зробіть випади: по 8 на кожну ногу.",
    "idea.25": "постійте біля стіни: спина, плечі й потилиця торкаються її.",
    "idea.26": "полийте квіти чи приберіть щось на полиці.",
    "idea.27": "обійдіть квартиру чи офіс по колу.",
    "idea.28": "потягніть стегна: стоячи, підтягніть п’яту до сідниці.",
    "idea.29": "зробіть 10 віджимань від стіни.",
    "idea.30": "потягніться: сплетіть пальці й підніміть руки над головою.",
    "idea.31": "обіпріться на підвіконня й розімніть литки.",
    "idea.32": "зробіть кілька кіл тазом, руки на поясі.",
    "idea.33": "розімніть кисті: стисніть кулаки й розтисніть 10 разів.",
    "idea.34": "поверніть голову вліво й вправо, затримуючись на 5 секунд.",
    "idea.35": "притисніть підборіддя до грудей і повільно підніміть голову.",
    "idea.36": "зведіть лопатки разом і потримайте 5 секунд.",
    "idea.37": "потягніть боки: нахили вбік з піднятою рукою.",
    "idea.38": "постійте на одній нозі пів хвилини, потім на іншій.",
    "idea.39": "пройдіться на носках до кухні й назад.",
    "idea.40": "пройдіться на п’ятах по коридору.",
    "idea.41": "зробіть 15 підйомів колін до грудей на місці.",
    "idea.42": "потрусіть руками й ногами, ніби скидаєте напругу.",
    "idea.43": "зробіть дихання животом: 5 повільних вдихів.",
    "idea.44": "налийте собі води й випийте її біля вікна.",
    "idea.45": "зробіть кілька ковтків теплого чаю, стоячи.",
    "idea.46": "подивіться на найдальший предмет за вікном.",
    "idea.47": "подивіться вліво, вправо, вгору й вниз, не рухаючи головою.",
    "idea.48": "заплющте очі на 20 секунд і розслабте обличчя.",
    "idea.49": "поморгайте швидко 10 разів, потім розплющте очі широко.",
    "idea.50": "масажуйте скроні кінчиками пальців пів хвилини.",
    "idea.51": "розімніть шию й плечі долонями.",
    "idea.52": "потріть вуха й потилицю, щоб розігнати кров.",
    "idea.53": "зробіть самомасаж долонь: великим пальцем по центру долоні.",
    "idea.54": "витягніть руки вперед і потягніть пальці на себе.",
    "idea.55": "зробіть планку на 20 секунд.",
    "idea.56": "зробіть 10 присідань з паузою внизу.",
    "idea.57": "зробіть 8 випадів уперед на кожну ногу.",
    "idea.58": "пострибайте на місці пів хвилини.",
    "idea.59": "зробіть кілька потягувань, як після сну.",
    "idea.60": "станьте біля дверного косяка й розкрийте груди, упершись руками.",
    "idea.61": "підніміться на носки й повільно опустіться 15 разів.",
    "idea.62": "поставте ногу на стілець і потягніться до неї.",
    "idea.63": "потягніть передпліччя: долоня вгору, пальці вниз.",
    "idea.64": "прогуляйтеся до найближчого магазину за дрібницею.",
    "idea.65": "вийдіть на вулицю хоча б на 3 хвилини.",
    "idea.66": "обійдіть будинок чи квартал по колу.",
    "idea.67": "підніміться й спустіться по сходах двічі.",
    "idea.68": "пройдіться, розмовляючи вголос про те, що плануєте далі.",
    "idea.69": "зателефонуйте комусь і поговоріть, ходячи по кімнаті.",
    "idea.70": "напишіть голосове повідомлення, ходячи по кімнаті.",
    "idea.71": "складіть список трьох справ на день, стоячи біля вікна.",
    "idea.72": "запишіть одну думку, що крутиться в голові, на папері.",
    "idea.73": "приберіть зі столу те, що зайве.",
    "idea.74": "протріть екран і клавіатуру.",
    "idea.75": "полийте рослини чи протріть листя.",
    "idea.76": "розвісьте чи складіть одяг.",
    "idea.77": "помийте чашку, з якої п’єте.",
    "idea.78": "винесіть сміття чи сортування, якщо воно накопичилось.",
    "idea.79": "з’їжте щось легке: яблуко, банан або горіхи.",
    "idea.80": "зробіть воду з лимоном чи м’ятою.",
    "idea.81": "перекусіть біля вікна, а не за комп’ютером.",
    "idea.82": "послухайте одну улюблену пісню, стоячи й погойдуючись.",
    "idea.83": "потанцюйте під пісню, поки вона грає.",
    "idea.84": "постійте босоніж на підлозі й відчуйте опору.",
    "idea.85": "перенесіть вагу з п’ят на носки кілька разів.",
    "idea.86": "відчиніть вікно й вдихніть на повні груди п’ять разів.",
    "idea.87": "зробіть дихання за квадратом: 4 вдих, 4 затримка, 4 видих, 4 пауза.",
    "idea.88": "усміхніться й розслабте щелепу.",
    "idea.89": "розслабте плечі й опустіть їх униз, видихніть.",
    "idea.90": "перевірте посадку: спина, плечі, стопи на підлозі.",
    "idea.91": "відрегулюйте висоту екрана: верхній край на рівні очей.",
    "idea.92": "повісьте чи перекладіть щось на вищу полицю: потягніться.",
    "idea.93": "зробіть 5 нахилів уперед із прямою спиною.",
    "idea.94": "поверніть корпус вліво й вправо, тримаючись за спинку стільця.",
    "idea.95": "походіть коридором швидким кроком хвилину.",
    "idea.96": "потрусіть кистями й розімніть пальці перед наступним завданням.",
    "idea.97": "зробіть коротку розтяжку спини: нахиліться вперед, руки звисають.",
    "idea.98": "пройдіться, ставлячи стопу точно перед стопою.",
    "idea.99": "постійте біля вікна й порахуйте три речі на вулиці.",
    "idea.100": "подумайте про одну приємну річ, що трапилась сьогодні.",
    "idea.101": "напишіть другові слова подяки, стоячи.",
    "idea.102": "перегляньте план на наступну годину, не сідаючи.",
    "idea.103": "зробіть коротку паузу без телефона: просто постійте.",
    "idea.104": "помасажуйте стопи тенісним м’ячиком чи об підлогу.",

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
    "event.call_mic": "Дзвінок розпочався, мікрофон слухає: {apps}",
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
    "seen.standing": "○ Бачу, що ви стоїте: це перерва",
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
    "doctor.face.high": "- Обличчя       : знайдено, {seen}, але високо в кадрі: програма вважає, що ви стоїте. Сядьте як зазвичай і запустіть ще раз",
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
