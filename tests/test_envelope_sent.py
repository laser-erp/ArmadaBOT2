"""12.12: конверт, у которого есть статус Почты, считается отправленным — в него больше не предлагают класть.
Запуск: python tests/test_envelope_sent.py"""
import datetime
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
from utils import bank_store  # noqa: E402
bank_store.BASE = tempfile.mkdtemp()

from utils import open_letter  # noqa: E402

TODAY = datetime.date(2026, 12, 12)
letter = {'id': 1, 'track': '80204028171063', 'tids': ['22']}
docs = {'K': {'inn': '7805412063', 'bill': 1, 'docs_sent': '2026-12-08', 'track_id': '22',
              'bill_no': '86', 'track': '80204028171063'}}

# 1. статуса нет — конверт ещё у нас, предлагаем положить документы
bank_store.save('post_status', {})
got = open_letter.open_for('7805412063', today=TODAY, docs=docs, letters={'armada-22': letter})
assert got and got['bill_no'] == '86', got

# 2. появился статус «Принято в отделении» — конверт уехал, второго предложения быть не должно
bank_store.save('post_status', {'80204028171063': 'Принято в отделении связи'})
got = open_letter.open_for('7805412063', today=TODAY, docs=docs, letters={'armada-22': letter})
assert got is None, got

# 3. ваша отметка «сдал» тоже исключает
bank_store.save('post_status', {})
letter2 = dict(letter, handed='08.12.2026')
assert open_letter.open_for('7805412063', today=TODAY, docs=docs, letters={'armada-22': letter2}) is None

print('ok: отправленный конверт не предлагается повторно')
