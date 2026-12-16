"""16.12 (Евгений: «контакты на выгрузке не подставились в свежую такую же заявку от этого же заказчика»):
новая заявка того же заказчика получает контакты/адреса/ставку из прошлой заявки (по совпадению адреса);
чужое не подставляем, заполненное не затираем. Запуск: python tests/test_zayavka_history.py"""
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from utils import zayavka_store as store, zayavka_history as zh  # noqa: E402

store.BASE = tempfile.mkdtemp()
for _z in ('20261214-182824-250', '20261216-122630-600'):
    os.makedirs(store.path(_z), exist_ok=True)
ADDR_L = 'Юнтолово, Автобусная, д 5, литера Б'
ADDR_U = '78, посёлок Металлострой, на Металлострой, д 5, к 48, литера К'
old = {'customer': "Общество с ограниченной ответственностью 'Артдекор'", 'inn': '7814717600',
       'load': ADDR_L + ' ( 60.0294, 30.2681)', 'unload': ADDR_U,
       'load_contact': 'Начальник производства Андрей +79817732186 Мастер цеха Денис +79218630238',
       'unload_contact': '', 'price': '10000', 'nds': 'без НДС'}
store.save('20261214-182824-250', fields=old, sent=True, done=True)
store.save('20261216-122630-600', fields={'customer': "ООО 'Артдекор'", 'inn': '7814717600',
                                          'load': '78, муниципальный округ Юнтолово, Автобусная, д 5, литера Б',
                                          'unload': ADDR_U, 'load_contact': '', 'unload_contact': '',
                                          'price': '10000', 'nds': 'без НДС'},
           sent=True, accepted_at='2026-12-16 12:38')
# 1) новая заявка того же заказчика (другой id — как будто вновь пришла): контакт на загрузке подставляется
new = {'customer': "ООО 'Артдекор'", 'inn': '7814717600',
       'load': '78, муниципальный округ Юнтолово, Автобусная, д 5, литера Б',
       'unload': ADDR_U, 'load_contact': '', 'unload_contact': '', 'price': '', 'nds': ''}
got, src = zh.fill(new, '20261216-120000-000')
assert got['load_contact'].startswith('Начальник производства Андрей'), got
assert src['load_contact'] == '20261214-182824-250', src
assert got['price'] == '10000' and got['nds'] == 'без НДС' and src['price'] in ('20261214-182824-250', '20261216-122630-600'), src
assert 'контакт на загрузке' in zh.note(src), zh.note(src)

# 2) контакт на выгрузке из «✏️ Дописать» (extra) прошлой заявки — тоже подставляется
store.save('20261214-182824-250', extra=['Контакт на выгрузке: Пётр +79001234567'])
got, src = zh.fill(new, '20261216-120000-000')
assert got['unload_contact'] == 'Пётр +79001234567', got
assert src['unload_contact'] == '20261214-182824-250', src

# 3) другой адрес — контакты НЕ подставляем (чтобы не дать неверный телефон), ставку — можно
new2 = dict(new, load='другой город, другая улица, д 1', unload='другой город, другая улица, д 2')
got2, src2 = zh.fill(new2, '20261216-120001-000')
assert got2['load_contact'] == '' and got2['unload_contact'] == '', got2
assert got2['price'] == '10000', got2

# 4) другой заказчик — ничего не берём
other = {'customer': 'ООО «Ромашка»', 'inn': '7800000000', 'load': ADDR_L, 'unload': ADDR_U,
         'load_contact': '', 'unload_contact': ''}
got3, src3 = zh.fill(other, '20261216-120002-000')
assert got3['load_contact'] == '' and src3 == {}, (got3, src3)

# 5) заполненное в новой заявке не затираем
have = dict(new, load_contact='Свой контакт +79990000000')
got4, src4 = zh.fill(have, '20261216-120003-000')
assert got4['load_contact'] == 'Свой контакт +79990000000' and 'load_contact' not in src4, src4

# 6) 16.12 (аудит 2.15): разные ИНН при одинаковом названии — это разные контрагенты, данные не подставляем
a = {'customer': 'ООО «Ромашка»', 'inn': '7800000001'}
b = {'customer': 'ООО «Ромашка»', 'inn': '7800000002'}
assert not zh.same_customer(a, b)
assert zh.same_customer(a, {'customer': 'Общество с ограниченной ответственностью «Ромашка»', 'inn': '7800000001'})
assert zh.same_customer({'customer': 'ООО «Ромашка»'}, {'customer': 'ООО Ромашка', 'inn': ''})  # ИНН нет — по названию
other_inn = {'customer': "ООО 'Артдекор'", 'inn': '7814717699', 'load': ADDR_L, 'unload': ADDR_U,
             'load_contact': '', 'unload_contact': '', 'price': '', 'nds': ''}
got5, src5 = zh.fill(other_inn, '20261216-120004-000')
assert got5['load_contact'] == '' and got5['unload_contact'] == '' and got5['price'] == '' and src5 == {}, (got5, src5)
print('ok: контакты/адреса/ставка подставляются из прошлой заявки того же заказчика; чужое не берём; разные ИНН — разные')
