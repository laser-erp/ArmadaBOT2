"""Разово 8.12: письма Авито (noreply@avito.ru, «Закрывающие документы по договору с ООО КЕХ еКоммерц», 04–05.12) бот
принял за заявки и завёл КЕХ «заказчиком»; счёт Билайна — так же «ВымпелКом». Это поставщики, не заказчики:
1) три ложные «заявки» КЕХ — помечаем «не заявка» (не видны в «🗂 Последние заявки», не склеиваются с рейсами);
2) карточки КЕХ (7710668349) и ВымпелКом (7713076301) — из заказчиков бота убираем (реквизиты Билайна — в 'suppliers')."""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT); os.chdir(ROOT)
from utils import bank_store, zayavka_store as store  # noqa: E402

n = 0
for zid in os.listdir(store.BASE):
    m = store.load(zid)
    if 'avito.ru' in str(m.get('mail_from', '')) and (m.get('fields') or {}).get('inn') == '7710668349' and not m.get('track_id'):
        store.save(zid, replaced_by='не заявка (Авито)')
        n += 1
clients = bank_store.load('clients')
sup = bank_store.load('suppliers')
for inn in ('7710668349', '7713076301'):
    c = clients.pop(inn, None)
    if c and c.get('email') and inn == '7713076301':
        sup[c['email']] = {k: v for k, v in {'inn': inn, 'name': c.get('name'), 'kpp': c.get('kpp'),
                           **{k: v for k, v in (c.get('req') or {}).items()}}.items() if v}
bank_store.save('clients', clients)
bank_store.save('suppliers', sup)
names = bank_store.load('names')
bank_store.save('names', {k: v for k, v in names.items() if v not in ('7710668349', '7713076301')})
print(f'Поставщики: ложных заявок КЕХ — {n}; КЕХ и ВымпелКом убраны из заказчиков бота')
