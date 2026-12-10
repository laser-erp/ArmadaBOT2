"""1.12: заказ №17 «Ракета» — набросок водителю + «Дописать: Выгрузка: Новгородская 6 Контакт: …» + заявка заказчика
(«точный адрес и контакт дадут»). Маршрут и контакты — точные. Запуск: python tests/test_order_info.py"""
import os
import sys
import tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from utils import zayavka_store as store  # noqa: E402
from utils.order_info import fields_for, route  # noqa: E402
from gs.contacts import phone  # noqa: E402
import gs.contacts as contacts  # noqa: E402

store.BASE = tempfile.mkdtemp()
z = store.new()
store.save(z, track_id=17, sent=True, extra=['Выгрузка: Новгородская 6 Контакт: 89990001122'],
           fields={'load': 'д. Екатериновка, ул. Заболонского (заезд через АЗС)', 'unload': '',
                   'load_contact': '📞 Виктор Иванович: +79990003344', 'customer': ''})
z = store.new()
store.save(z, track_id=17, fields={'load': 'Л.О. Всеволожский р-н дер.Екатериновка, ул.Заболонского',
                                   'unload': 'г.Санкт-Петербург, Новгородская ул., точный адрес и контакт дадут',
                                   'customer': 'Общество с ограниченной ответственностью «Ракета»', 'price': 7500})
f = fields_for(17)
assert f['unload'] == 'Новгородская 6' and f['unload_contact'] == '89990001122', f
assert f['load'].startswith('д. Екатериновка') and f['customer'] == 'ООО «Ракета»', f
assert route(f) == 'д. Екатериновка, ул. Заболонского (заезд через АЗС) → Новгородская 6'
assert phone('Виктор Иванович: +7 (999) 000-33-44') == '+7 999 000-33-44' and phone('нет') == ''
rows = contacts.rows_for(17, '01.12.2026')
assert [r[3] for r in rows] == ['Загрузка', 'Выгрузка'] and rows[1][4] == 'Новгородская 6' and rows[1][6] == '+7 999 000-11-22', rows
# только расплывчатая выгрузка — без «точный адрес дадут»
z = store.new(); store.save(z, track_id=18, fields={'load': 'А', 'unload': 'Новгородская ул., точный адрес и контакт дадут'})
assert fields_for(18)['unload'] == 'Новгородская ул.', fields_for(18)
print('OK')
