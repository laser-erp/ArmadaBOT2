"""Разово 25.11: контрагенты из files/bank/clients.json → лист «Заказчики» (столбцы E–N), как просил Евгений."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT); os.chdir(ROOT)
from utils import bank_store  # noqa: E402
from gs.customers import put_client  # noqa: E402

for inn, rec in bank_store.load('clients').items():
    if inn and inn != 'None':
        print('строка', put_client(inn, rec), rec.get('name'), inn)
