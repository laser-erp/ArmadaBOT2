"""Разово 3.12 (Евгений: «manager02@veterexpress.com — Логистический Путь»): почта заказчика без ИНН (заявки в боте
нет, заказ №9) — карточка по названию; по ней бот спросит дату оплаты (utils/pay_ask.by_name). ИНН появится —
перенесём в обычную карточку."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT); os.chdir(ROOT)
from utils import bank_store  # noqa: E402

KEY = 'без ИНН: Логистический Путь'
data = bank_store.load('clients')
if not any('логистический путь' in str(c.get('name', '')).lower() and c.get('email') for c in data.values()):
    data[KEY] = {'name': 'ООО «Логистический Путь»', 'email': 'manager02@veterexpress.com'}
    bank_store.save('clients', data)
print('Логистический Путь: почта', (data.get(KEY) or {}).get('email', 'уже была'))
