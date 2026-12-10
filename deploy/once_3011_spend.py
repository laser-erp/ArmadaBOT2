"""Разово 30.11: списания по р/с с 01.11.2026 → лист «Расчётный счёт» (Евгений: «Да, делай, с 1.11»).
Понятные — сразу со статьёй, непонятные — бот спросит кнопками (по 5 в час). Итог — админам."""
import datetime
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT); os.chdir(ROOT)
from utils import bank_store, spend, tochka  # noqa: E402

st = bank_store.load('state')
if not st.get('account'):
    st['account'], st['code'] = tochka.account()
out = tochka.outgoing(tochka.statement(st['account'], '2026-11-01', datetime.date.today().isoformat(), wait=120))
n = spend.process(out)
recs = bank_store.load('spend').values()
ask = sum(1 for r in recs if r.get('ask'))
total = sum(float(r['amount']) for r in recs)
text = (f'💸 Расходы по р/с с 01.11: {n} списаний на {total:,.0f} ₽ → лист «Расчётный счёт».'.replace(',', ' ') +
        (f'\nНе понял {ask} — спрошу кнопками, по 5 в час.' if ask else ''))
print(text)
try:
    import requests
    import config
    for a in config.admin:
        requests.post(f'https://api.telegram.org/bot{config.bot_api}/sendMessage', data={'chat_id': a, 'text': text},
                      timeout=10)
except Exception as e:
    print('в бот не отправил:', e)
