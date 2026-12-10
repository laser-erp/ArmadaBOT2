"""Разово 7.12 вечером: «Геотехнология» №82 бот всё ещё считает оплаченным (запись paid от календаря, пока в строке 28 стояла
ошибочная дата) и держит неверные номера строк календаря (№81 → 26 вместо 27). Платёж был один — по №81."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT); os.chdir(ROOT)
from utils import bank_store  # noqa: E402

for key, d in bank_store.load('docs').items():
    n = str(d.get('bill_no'))
    if n == '82' and d.get('status') == 'paid':
        bank_store.save_doc(key, status='waiting', paid=None, paid_by=None, paid_at=None, paid_how=None, cal_row=28)
        print('Счёт №82: снова «ждём оплату», строка календаря 28')
    elif n == '81' and d.get('cal_row') != 27:
        bank_store.save_doc(key, cal_row=27)
        print('Счёт №81: строка календаря 27 (была', d.get('cal_row'), ')')
