"""9.12: сейф от дубля счёта — тот же заказчик, сумма, дата погрузки и маршрут уже выставлены (под любым ключом) → предупреждение.
Запуск: python tests/test_doc_dup.py"""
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
from utils import bank_store, doc_dup, zayavka_store as store

store.BASE = tempfile.mkdtemp(); bank_store.BASE = tempfile.mkdtemp()
bank_store._to_sheet = lambda *a: None

F = {'inn': '6673218065', 'customer': 'ООО ПКФ', 'price': 8000, 'date': '09.12.2026', 'load': 'СПб, Рабочая 7', 'unload': 'СПб, Софийская 86'}
old = store.new(); store.save(old, fields=F, sent=True, track_id=23)       # счёт уже есть — под ключом заказа
new = store.new(); store.save(new, fields=F, sent=True)                    # та же заявка пришла ещё раз
other = store.new(); store.save(other, fields={**F, 'unload': 'Мурино, Лесная 1'}, sent=True)  # другой маршрут
REC = {'bill': 'B', 'bill_no': '7', 'name': 'ООО ПКФ', 'inn': '6673218065', 'amount': 8000, 'load_date': '09.12.2026', 'track_id': 23}
bank_store.save('docs', {'t23': REC})


def info(zid, **kw):
    f = store.load(zid)['fields']
    from utils import zayavka_queue as zq
    return {'inn': f['inn'], 'amount': f['price'], 'load_date': f['date'], 'route': zq.route(f), 'customer': f['customer'], **kw}


# та же заявка заново (другой ключ) — дубль
d = doc_dup.similar(new, info(new), 'bill')
assert [k for k, _ in d] == ['t23'], d
assert 'счёт №7' in doc_dup.text(d, info(new)) and '8 000 ₽' in doc_dup.text(d, info(new))
# акт к существующему счёту — не дубль: акта ещё нет
assert doc_dup.similar(new, info(new), 'act') == []
# другой маршрут / другая сумма / другая дата / другой заказчик — не дубль
assert doc_dup.similar(other, info(other), 'bill') == []
assert doc_dup.similar(new, info(new, amount=9000), 'bill') == []
assert doc_dup.similar(new, info(new, load_date='10.12.2026'), 'bill') == []
assert doc_dup.similar(new, info(new, inn='7801234567'), 'bill') == []
# документы самого заказа (через заявку old ↔ t23) — не дубль
assert doc_dup.similar(old, info(old), 'bill') == []
assert doc_dup.similar('t23', info(old), 'bill') == []
# документ в общем счёте (group_of) — не считаем отдельной записью
bank_store.save('docs', {'t23': REC, 't99': {**REC, 'group_of': 't23', 'track_id': 99}})
assert [k for k, _ in doc_dup.similar(new, info(new), 'bill')] == ['t23']
# маршрут старого неизвестен — сумма+дата+заказчик достаточно
bank_store.save('docs', {'t77': {**REC, 'track_id': 77}})
assert [k for k, _ in doc_dup.similar(new, info(new), 'bill')] == ['t77']

# через экран: предупреждение вместо «Номер документа», «Всё равно выставить» продолжает
from handlers.admin import bank_dup, bank_docs
from utils import bank_docs as ub
ub.gather = lambda key: info(key)
bank_store.save('docs', {'t23': REC})
OUT = []


class M:
    async def answer(self, t, reply_markup=None, **k):
        OUT.append((t, [b.callback_data for r in reply_markup.inline_keyboard for b in r] if reply_markup else []))


class S:
    d = {}
    async def get_data(self): return dict(S.d)
    async def update_data(self, **kw): S.d.update(kw)


assert asyncio.run(bank_dup.guard(M(), S(), new, 'bill')) is True
assert OUT[-1][0].startswith('⚠️ Похоже на дубль') and OUT[-1][1] == ['bkdup_ok', 'bk_no'], OUT
S.d['bk_dup_ok'] = new
assert asyncio.run(bank_dup.guard(M(), S(), new, 'bill')) is False  # подтверждено — пропускаем
assert asyncio.run(bank_dup.guard(M(), S(), other, 'bill')) is False  # другой маршрут — без предупреждения
print('OK')
