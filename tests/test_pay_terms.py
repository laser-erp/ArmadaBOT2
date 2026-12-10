"""2.12: срок оплаты в календаре — из заявки рейса (Лунев: «без срока» → «5–7 б.д.», K=7). Без сети.
Запуск: python tests/test_pay_terms.py"""
import os
import sys
import types
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
cfg = types.ModuleType('config')
cfg.__dict__.update(admin=[1], token='', GS_table='', GS_macros='')
sys.modules['config'] = cfg
import gspread  # noqa: E402
gspread.service_account = lambda **kw: types.SimpleNamespace(open_by_url=lambda u: None)
from utils import pay_terms as pt  # noqa: E402
ROWS = [[''] * 12 for _ in range(7)] + [
    ['1', '25.11.2026', 'ИП Лунев', '8 000 ₽', 'Счёт №77; без срока', '25.11.2026', '28.11.2026', '', '', 'Ожидает документы', '', '806'],
    ['1', '17.11.2026', 'Мидиал', '20 000 ₽', 'Наличные (уточнить)', '', '', '', '', '', '', '791'],
    ['1', '27.11.2026', 'ООО «РАТИБОР»', '4 000 ₽', 'Счёт №79; без срока', '', '', '', '27.11.2026', 'Оплачено', '', '809'],
    ['1', '01.12.2026', 'Геотех', '8 400 ₽', '5 б/д по оригиналам', '', '', '', '', '', '5', '815']]
W = []
from gs import pay_calendar as pc  # noqa: E402
pc._ws = lambda: types.SimpleNamespace(get_all_values=lambda: ROWS, update=lambda a1, v, **k: W.append((a1, v[0][0])))
import gs.gs as g  # noqa: E402
import gs.sheets as sh  # noqa: E402
g._book = lambda: None
Z = [''] * 900
Z[805] = '12'
sh.main = lambda b: types.SimpleNamespace(col_values=lambda n: Z)
from utils import zayavka_queue as zq  # noqa: E402
zq.for_track = lambda tid: ('z', {'text': 'Сроки и условия оплаты По оригиналам ТН, счёту, акту 5-7 б.д. Обязательно печати'}) \
    if tid == '12' else (None, None)
out = pt.fill()
assert W[0][0] == 'E8' and W[0][1].startswith('Счёт №77; ') and '5-7 б.д.' in W[0][1], W
assert W[1] == ('K8', 7) and len(W) == 2 and 'Лунев' in out[0], (W, out)
print('OK')
