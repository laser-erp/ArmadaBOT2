"""9.12: счёт выставлен «с другой стороны» (по заказу — 't23', по заявке — zid): экран «Документы» его видит, второй не создаётся.
Запуск: python tests/test_doc_key.py"""
import asyncio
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
import gspread
gspread.service_account = lambda **kw: types.SimpleNamespace(open_by_url=lambda u: None)
from utils import bank_store, tochka, zayavka_store as store
from utils import bank_docs as ub
store.BASE = tempfile.mkdtemp(); bank_store.BASE = tempfile.mkdtemp()
bank_store._to_sheet = lambda *a: None
tochka.enabled = lambda: True
ub.gather = lambda key: {'key': key, 'track_id': '23', 'customer': 'ООО ПКФ', 'amount': 8000, 'inn': '6673218065', 'req': {}}
ub.text_line = lambda info: ''
from handlers.admin import bank_docs
from utils.doc_key import find

z = store.new(); store.save(z, fields={'inn': '6673218065', 'customer': 'ООО ПКФ', 'price': 8000, 'load': 'А'}, sent=True, track_id=23)
z2 = store.new(); store.save(z2, fields={'inn': '1'}, sent=True, track_id=99)  # другой заказ, документов нет
assert find(z) == z and find('t23') == 't23'  # документов нет — ключ как был

OUT = []


class M:
    async def answer(self, t, reply_markup=None, **k):
        OUT.append((t, [b.callback_data for r in reply_markup.inline_keyboard for b in r] if reply_markup else []))


def show(key):
    asyncio.run(bank_docs.menu(M(), key))
    return OUT[-1]


# счёт и акт выставлены по заказу; открываем через заявку
bank_store.save('docs', {'t23': {'bill': 'B', 'act': 'A', 'bill_no': '7', 'name': 'ООО ПКФ', 'inn': '6673218065'}})
assert find(z) == 't23'
text, cbs = show(z)
assert '✅ Счёт №7 выставлен' in text and not any(c.startswith(('bk_b_', 'bk_a_', 'bk_2_')) for c in cbs), (text, cbs)
assert 'bkm_t23' in cbs  # отправка — под найденным ключом

# наоборот: документы по заявке, открываем по заказу
bank_store.save('docs', {z: {'bill': 'B', 'bill_no': '8', 'name': 'ООО ПКФ', 'inn': '6673218065'}})
assert find('t23') == z
text, cbs = show('t23')
assert '✅ Счёт №8 выставлен' in text and f'bk_b_{z}' not in cbs and f'bk_a_{z}' in cbs, (text, cbs)  # акта ещё нет — его предложить можно

# другой заказ — не задет
assert find(z2) == z2

# старая кнопка «Счёт» под другим ключом — второй счёт не создаётся
class Q:
    data = f'bk_b_t23'
    from_user = types.SimpleNamespace(id=1)
    message = M()


class S:
    async def update_data(self, **kw): raise AssertionError('создание счёта не должно начинаться')
    async def get_data(self): return {}


n = len(OUT)
asyncio.run(bank_docs.choose(Q(), S()))
assert 'уже выставлено: счёт №8' in OUT[n][0] and OUT[-1][0].startswith('🧾 Документы'), OUT[n:]
print('OK')
