"""2.12: рабочие дни с праздниками (производственный календарь 2026–2027). Запуск: python tests/test_holidays.py"""
import datetime
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from utils import holidays as h  # noqa: E402
h._cache['days'], h._cache['at'] = h.static_days(), 9e18  # без таблицы
D = datetime.date
assert h.add_workdays(D(2026, 12, 30), 5) == D(2027, 1, 15)  # 31.12 и 1–8 января — нерабочие
assert h.add_workdays(D(2026, 11, 3), 1) == D(2026, 11, 5)  # 4 ноября
assert h.add_workdays(D(2026, 12, 2), 1) == D(2026, 12, 3)
assert h.workdays_between(D(2026, 12, 30), D(2027, 1, 12)) == 2  # 11 и 12 января
assert not h.is_work(D(2027, 2, 22)) and h.known_year(2027) and not h.known_year(2028)
print('OK')
