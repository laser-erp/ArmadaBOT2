"""11.12: запись письма без id (только трек) не должна теряться — иначе в карточке заказа «оригиналов» нет,
хотя письмо оформлено и отправлено. Запуск: python tests/test_letters_lookup.py"""
import json
import os
import sys
import tempfile
import types
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
cfg = types.ModuleType('config')
cfg.__dict__.update(admin=[1], token='', GS_table='', GS_macros='', TOCHKA_JWT='x')
sys.modules['config'] = cfg
import gspread  # noqa: E402
gspread.service_account = lambda **kw: types.SimpleNamespace(open_by_url=lambda u: None)

from utils import pochta_letters as pl  # noqa: E402

tmp = tempfile.mkdtemp()
pl.LETTERS = os.path.join(tmp, 'pochta_letters.json')
json.dump({'armada-23': {'track': '80204028171070', 'tids': ['23']},
           'armada-99': {'id': 1, 'track': '80200000000099', 'tids': ['99']}},
          open(pl.LETTERS, 'w', encoding='utf-8'), ensure_ascii=False)

got = pl.letter('armada-23')  # нет id, но трек есть — возвращаем как есть, без поиска в Почте
assert got.get('track') == '80204028171070' and got.get('tids') == ['23'], got
got = pl.letter('armada-99')
assert got.get('id') == 1, got
assert pl.letter('armada-77') == {}, pl.letter('armada-77')

print('ok: письмо с треком без id находится (оригиналы не теряются)')
