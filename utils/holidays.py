"""Праздники и перенесённые выходные — для сроков оплаты (Евгений 2.12: «да, праздники делай»).
Рабочий день = пн–пт, кроме нерабочих будней по производственному календарю РФ (consultant.ru, 2026–2027).
Список — в листе «Праздники» (gs/holidays_sheet; там же его можно дополнить), здесь — тот же список на случай,
если таблица недоступна. Рабочих суббот в 2026–2027 нет."""
import datetime
import time

STATIC = {
    2026: ['01.01', '02.01', '05.01', '06.01', '07.01', '08.01', '09.01', '23.02', '09.03', '01.05', '11.05', '12.06',
           '04.11', '31.12'],
    2027: ['01.01', '04.01', '05.01', '06.01', '07.01', '08.01', '22.02', '23.02', '08.03', '03.05', '10.05', '14.06',
           '04.11', '05.11', '31.12'],
}
_cache = {'at': 0, 'days': None}


def static_days():
    return {datetime.date(y, int(d[3:5]), int(d[:2])) for y, ds in STATIC.items() for d in ds}


def days():
    """Нерабочие будни: из листа «Праздники» (раз в сутки), иначе — встроенный список."""
    if _cache['days'] is None or time.time() - _cache['at'] > 86400:
        got = set()
        try:
            from gs.holidays_sheet import read
            got = read()
        except Exception:
            pass
        _cache['days'], _cache['at'] = (got | static_days()), time.time()
    return _cache['days']


def is_work(d):
    return d.weekday() < 5 and d not in days()


def add_workdays(d, n):
    while n > 0:
        d += datetime.timedelta(days=1)
        n -= is_work(d)
    return d


def workdays_between(a, b):
    n, d = 0, a
    while d < b:
        d += datetime.timedelta(days=1)
        n += is_work(d)
    return n


def known_year(y):
    return any(d.year == y for d in days())
