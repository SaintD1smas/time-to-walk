import random

import pytest

from sit_reminder import SitTracker

MIN = 60
LIMIT, BREAK, REMIND = 45 * MIN, 5 * MIN, 5 * MIN


def make(**kw):
    return SitTracker(LIMIT, BREAK, REMIND, **kw)


def feed(tracker, timeline, start=0, quiet=False):
    """timeline: [(секунд, присутствие)], наблюдение раз в секунду. Возвращает (моменты напоминаний, конец)."""
    t, fired = start, []
    for seconds, present in timeline:
        end = t + seconds
        while t < end:
            if tracker.update(t, present, quiet=quiet):
                fired.append(t)
            t += 1
    return fired, t


def test_no_reminder_before_limit():
    assert feed(make(), [(LIMIT, True)])[0] == []


def test_reminder_at_limit_then_repeats_every_interval():
    fired, _ = feed(make(), [(LIMIT + 12 * MIN, True)])
    assert fired == [LIMIT, LIMIT + REMIND, LIMIT + 2 * REMIND]


def test_short_walk_pauses_the_timer_without_resetting():
    # Раньше напоминание приходило через 10 секунд после возвращения, хотя за столом было 40 минут.
    tracker = make()
    fired, _ = feed(tracker, [(40 * MIN, True), (4 * MIN + 50, False), (15 * MIN, True)])
    assert fired[0] == 49 * MIN + 50  # за столом набралось 45 минут, считая без отлучки
    assert tracker.breaks == 0


def test_walk_of_exactly_break_length_resets():
    tracker = make()
    fired, _ = feed(tracker, [(40 * MIN, True), (5 * MIN, False), (50 * MIN, True)])
    assert tracker.breaks == 1
    assert fired[0] == 90 * MIN  # 45 минут после возвращения
    assert tracker.longest_s == pytest.approx(40 * MIN, abs=2)


def test_almost_complete_breaks_add_up():
    # Четыре прогулки по 4:50 за час: раньше это давало 3 напоминания и ни одного перерыва.
    timeline = []
    for _ in range(4):
        timeline += [(10 * MIN, True), (4 * MIN + 50, False)]
    timeline.append((5 * MIN, True))
    tracker = make()
    fired, _ = feed(tracker, timeline)
    assert fired == []
    assert tracker.breaks == 2


def test_credit_expires_outside_the_window():
    # Две прогулки по 3 минуты, между ними 20 минут: окно 15 минут, вместе они не набирают 5.
    tracker = make()
    feed(tracker, [(10 * MIN, True), (3 * MIN, False), (20 * MIN, True), (3 * MIN, False), (MIN, True)])
    assert tracker.breaks == 0


def test_window_zero_requires_one_continuous_break():
    tracker = make(window_s=0)
    feed(tracker, [(10 * MIN, True), (3 * MIN, False), (10 * MIN, True), (3 * MIN, False), (MIN, True)])
    assert tracker.breaks == 0
    feed(tracker, [(5 * MIN, False)], start=40 * MIN)
    assert tracker.breaks == 1


def test_absence_time_is_not_counted_as_sitting():
    # Раньше после 30 минут и 4 минут вне стола таймер показывал 34:00.
    tracker = make()
    _, t = feed(tracker, [(30 * MIN, True), (4 * MIN, False), (5, True)])
    assert tracker.sitting_for(t - 1) == pytest.approx(30 * MIN, abs=10)


def test_looking_away_does_not_pause_the_timer():
    # Взгляд вниз на 30 секунд (детектор потерял лицо) отлучкой не считается.
    tracker = make()
    _, t = feed(tracker, [(90, True), (30, False)] * 10)
    assert tracker.sitting_for(t - 1) == pytest.approx(t - 1, abs=1)
    assert tracker.breaks == 0


def test_sleep_longer_than_break_counts_as_a_break():
    tracker = make()
    feed(tracker, [(10 * MIN, True)])
    tracker.update(10 * MIN + 8 * MIN, True)  # восемь минут ни одного наблюдения
    assert tracker.breaks == 1
    assert tracker.sitting_for(18 * MIN) == 0  # сессия началась заново


def test_sleep_shorter_than_break_pauses_the_timer():
    tracker = make()
    feed(tracker, [(10 * MIN, True)])
    tracker.update(13 * MIN, True)  # спали три минуты
    assert tracker.breaks == 0
    assert tracker.sitting_for(13 * MIN) == pytest.approx(10 * MIN, abs=2)


def test_hold_keeps_the_previous_state_and_avoids_a_false_sleep_gap():
    tracker = make()
    feed(tracker, [(10 * MIN, True)])
    for t in range(10 * MIN, 20 * MIN):
        tracker.hold(t)  # камера недоступна, наблюдать нечем
    tracker.update(20 * MIN, True)
    assert tracker.breaks == 0
    assert tracker.sitting_for(20 * MIN) == pytest.approx(20 * MIN, abs=1)


def test_the_same_silence_without_hold_looks_like_sleep():
    tracker = make()
    feed(tracker, [(10 * MIN, True)])
    tracker.update(20 * MIN, True)
    assert tracker.breaks == 1


def test_quiet_defers_the_reminder_without_spending_it():
    tracker = make()
    fired, t = feed(tracker, [(50 * MIN, True)], quiet=True)  # лимит вышел, но сейчас звонок
    assert fired == []
    assert tracker.update(t, True) is True  # звонок кончился: напоминание не потеряно


def test_reminders_stop_while_away_and_resume_on_schedule():
    fired, _ = feed(make(), [(46 * MIN, True), (2 * MIN, False), (10 * MIN, True)])
    assert fired[:2] == [45 * MIN, 50 * MIN]  # пока вас не было, ничего не пришло


def test_nothing_happens_before_the_first_sighting():
    tracker = make()
    assert tracker.update(0, False) is False
    assert tracker.sitting_for(0) is None
    assert tracker.away_for(0) is None


def test_demo_values_with_a_break_shorter_than_a_minute():
    # Порог «отлучка от минуты» не должен мешать коротким значениям для проверки (--break-min 0.1).
    tracker = SitTracker(30, 6, 6)
    feed(tracker, [(10, True), (7, False)])
    assert tracker.breaks == 1


@pytest.mark.parametrize("seed", range(25))
def test_random_timelines_keep_the_books_straight(seed):
    rng = random.Random(seed)
    limit = 30 * MIN
    tracker = SitTracker(limit, BREAK, 3 * MIN)
    t, breaks, last_fired, log = 0, 0, None, []
    for _ in range(rng.randint(5, 40)):
        present = rng.random() < 0.6
        for _ in range(rng.choice([5, 20, 45, 90, 200, 400, 900])):
            fired = tracker.update(t, present)
            if tracker.breaks != breaks:
                breaks, last_fired = tracker.breaks, None
            if fired:
                assert present and tracker.sitting_for(t) >= limit
                assert last_fired is None or t - last_fired >= 3 * MIN
                last_fired = t
            log.append((t, present))
            t += 1
    last = t - 1
    sitting = tracker.sitting_for(last)
    if tracker.session_start is None:
        assert sitting is None
        return
    # Независимый пересчёт: время с начала сессии минус отлучки от минуты и дольше.
    away, run_start = 0.0, None
    for moment, present in log:
        if moment < tracker.session_start:
            continue
        if not present and run_start is None:
            run_start = moment
        if present and run_start is not None:
            away += (moment - run_start) if moment - run_start >= MIN else 0
            run_start = None
    if run_start is not None and last - run_start >= MIN:
        away += last - run_start
    assert sitting == pytest.approx(last - tracker.session_start - away, abs=1e-6)
    assert 0 <= sitting <= last - tracker.session_start
