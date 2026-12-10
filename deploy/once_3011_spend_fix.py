"""Разово 30.11: правила статей поправлены (покупки картой — по терминалу, переводы в фонды и снятие наличных —
не расход, почта — своя статья) → пересчитать статьи в «Расчётный счёт» (ответы админа не трогаем). Итог — админам."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT); os.chdir(ROOT)
from utils import bank_store, spend  # noqa: E402
from utils.spend_rules import NOT_SPEND  # noqa: E402

fixed = spend.reclassify()
recs = list(bank_store.load('spend').values())
real = sum(float(r['amount']) for r in recs if r.get('cat') not in NOT_SPEND)
ask = sum(1 for r in recs if r.get('ask'))
text = (f'💸 Статьи пересчитал: исправил {fixed}. Расходы с 01.11 без переводов в фонды и снятия наличных: '
        f'{real:,.0f} ₽.'.replace(',', ' ') + (f'\nНе понял {ask} — спрошу кнопками.' if ask else ''))
print(text)
try:
    import requests
    import config
    for a in config.admin:
        requests.post(f'https://api.telegram.org/bot{config.bot_api}/sendMessage', data={'chat_id': a, 'text': text},
                      timeout=10)
except Exception as e:
    print('в бот не отправил:', e)
