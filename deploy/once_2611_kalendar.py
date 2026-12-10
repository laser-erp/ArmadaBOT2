"""Разово 26.11: уже выставленные счета (№77 и др.) → строки в «Платёжный календарь» (Евгений: «Да делай»)."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT); os.chdir(ROOT)
from utils import bank_store, pay_cal  # noqa: E402

for key, d in bank_store.load('docs').items():
    if d.get('bill') and not d.get('cal_row'):
        pay_cal.push(key, wait=True)
        print('календарь:', d.get('bill_no'), d.get('name'), 'строка', bank_store.load('docs')[key].get('cal_row'))
