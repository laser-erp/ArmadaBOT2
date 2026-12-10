import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from utils import bank_store  # noqa: E402

store = {}
bank_store.load = lambda n: dict(store.get(n) or {})
bank_store.save = lambda n, d: store.__setitem__(n, d)
from utils import refuel_dup as eto_fuel, refuel_dup as refuels  # noqa: E402

rows = [['Дата', 'Машина'], ['08.12.2026', 'М277НО198', 'x', '284905', '60', '83,84', 'нет']]
assert refuels.duplicate(rows, '08.12.2026', 'М 277 НО 198', 284905, 60)
assert not refuels.duplicate(rows, '08.12.2026', 'М277НО198', 284905, 40)   # другие литры
assert not refuels.duplicate(rows, '09.12.2026', 'М277НО198', 284905, 60)   # другой день
assert not eto_fuel.repeat(531, 60, now=1000.0)      # первая запись
assert eto_fuel.repeat(531, 60, now=1500.0)          # повтор в течение 30 минут
assert not eto_fuel.repeat(531, 60, now=1000.0 + 3600)  # через час — новая заправка
assert not eto_fuel.repeat(531, 40, now=1500.0)      # другие литры
print('ok')
