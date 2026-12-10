"""Одометр по машине (Евгений 30.11: вчера У804РР198 336 120, сегодня М277НО198 284 079 — не «меньше прошлого»).
Запуск: python tests/test_odometer.py"""
import datetime
import os
import sys
import tempfile
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from utils import odometer  # noqa: E402

odometer._TODAY = os.path.join(tempfile.mkdtemp(), 'odo.json')
gs = types.ModuleType('gs.gs')
gs.find_eto = lambda car: {'М277НО198': '283938', 'У804РР198': '336102'}[car]
sys.modules['gs.gs'] = gs
assert odometer.car_last('М277НО198') == 283938 and odometer.car_last('НЕТ') is None
today = datetime.date.today().strftime('%d.%m.%Y')
T = lambda m, d=today: types.SimpleNamespace(id=1, mileage=m, time=d)  # noqa: E731
tracks = [T('336120', '27.11.2026')]
assert odometer.today_prev(5, tracks) == 336120  # ЕТО сегодня не было — как раньше
odometer.remember(5, 'М277НО198', 284079)
assert odometer.today_prev(5, tracks) == 284079  # сегодня — машина ЕТО, вчерашняя У804 не мешает
assert odometer.today_prev(5, tracks + [T('284100')]) == 284100
print('OK')
