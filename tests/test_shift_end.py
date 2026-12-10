import datetime
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from utils import bank_store, shift_end  # noqa: E402

store = {}
bank_store.load = lambda n: dict(store.get(n) or {})
bank_store.save = lambda n, d: store.__setitem__(n, d)

shift_end.save('М277НО198', 284803, 26, 'norm', datetime.date(2026, 12, 8))
assert shift_end.get('М 277 НО 198')['fuel'] == 26.0
assert shift_end.same_odo('М277НО198', 284803)['src'] == 'norm'
assert shift_end.same_odo('М277НО198', 284810) is None       # ездили — не предлагаем
assert shift_end.same_odo('О535МВ198', 284803) is None        # другая машина
shift_end.save('М277НО198', 284803, 24.5, 'fact')               # факт заменяет расчёт
rec = shift_end.same_odo('М277НО198', 284803)
assert rec['src'] == 'fact' and rec['fuel'] == 24.5
assert shift_end.mismatch(rec, 24.5) is None and shift_end.mismatch(rec, 26) is None   # < 3 л — сходится
assert shift_end.mismatch(rec, 40) == 15.5 and shift_end.mismatch(rec, 10) == -14.5
print('ok')
