"""Разово 25.11: Евгений удалил в банке счёт и акт №1 (без реквизитов) — стираем их у бота, чтобы по заявке можно
было выставить заново; нумерация продолжается с 77 (state.doc_no = 76). Запускает deploy/self_update.sh один раз."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT); os.chdir(ROOT)
from utils import bank_store  # noqa: E402

docs = bank_store.load('docs')
gone = [k for k, d in docs.items() if str(d.get('bill_no')) in ('1', '2') or (d.get('act') and not d.get('bill_no'))]
for k in gone:
    docs.pop(k)
bank_store.save('docs', docs)
st = bank_store.load('state')
st['doc_no'] = 76
bank_store.save('state', st)
print('стёрты записи об удалённых в банке документах:', gone, '— дальше номер 77')
