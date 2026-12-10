"""8.12: оплата по «Платёжному календарю» → счёт в боте оплачен. Без сети. Запуск: python tests/test_pay_sync.py"""
import os
import sys
import tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from utils import bank_store  # noqa: E402
bank_store.BASE = tempfile.mkdtemp()
from utils import pay_sync  # noqa: E402

bank_store.save('docs', {'k79': {'bill': 'b', 'bill_no': '79', 'name': 'ООО «РАТИБОР', 'status': 'waiting'},
                         'k80': {'bill': 'b', 'bill_no': '80', 'name': 'Х', 'status': 'waiting'}})
rows = [[]] * 7 + [['1', '27.11.2026', 'ООО «РАТИБОР»', '4 000 ₽', 'Счёт №79; без срока', '', '', '', '27.11.2026', 'Оплачено'],
                   ['2', '28.11.2026', 'Х', '1 000 ₽', 'Счёт №80', '', '', '', '', 'Не оплачено']]
assert pay_sync.sync(rows) == ['№79 ООО «РАТИБОР — 27.11']
docs = bank_store.load('docs')
assert docs['k79']['status'] == 'paid' and docs['k79']['paid'] == '2026-11-27' and docs['k80']['status'] == 'waiting'
assert pay_sync.sync(rows) == []
print('OK')
