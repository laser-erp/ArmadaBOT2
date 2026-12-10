"""1.12: строка календаря рейса — сумма из O/P/Q (у «Ракеты» 7 500 в Q «наличные/карта»). Запуск: python tests/test_pay_trip.py"""
import os
import sys
import tempfile
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT); os.chdir(ROOT)
cfg = types.ModuleType('config')
cfg.__dict__.update(DATABASE_URL='postgresql+asyncpg://u:p@localhost/x', GS_macros='', GS_table='', admin=[1],
                    bot_api='123:ABC', employees=[], host='', name='', password='', port='', token='', user='')
sys.modules['config'] = cfg
import gspread  # noqa: E402
gspread.service_account = lambda **kw: types.SimpleNamespace(open_by_url=lambda u: None)
import gs.gs  # noqa: E402
import gs.sheets  # noqa: E402
from utils import pay_trip, zayavka_store as store  # noqa: E402

store.BASE = tempfile.mkdtemp()
ROWS = {816: ['', '', '01.12.2026', 'М277НО198', 'Наволоцкий Е.Н.', 'ООО «Ракета»', 'Екатериновка → Новгородская 6', '2',
              '', '', '', '', '', '', '', '', '7 500,00'],
        815: ['', '', '01.12.2026', '', '', 'ООО «ГЕОТЕХНОЛОГИЯ СПБ»', '', '1', '', '', '', '', '', '', '', '8 400,00']}
gs.gs._book = lambda: None
gs.sheets.main = lambda book: types.SimpleNamespace(row_values=lambda row: list(ROWS[row]))
z = store.new()
store.save(z, track_id=17, fields={'customer': 'ООО «Ракета»'}, text='Сроки и условия оплаты: 1-2 дня на карту по факту '
           'предоставления фото ТТН и корешку об отправке оригиналов по почте РФ (трек номер обязателен) .Ответственность: *')
gs.gs.find_id = lambda i: 816
rec = pay_trip.rec_for(17)
assert rec['amount'] == 7500.0 and rec['name'] == 'ООО «Ракета»' and rec['days'] == 2, rec
assert rec['cond'].endswith('(трек номер обязателен)'), rec
gs.gs.find_id = lambda i: 815
assert pay_trip.rec_for(16)['amount'] == 8400.0
print('OK')
