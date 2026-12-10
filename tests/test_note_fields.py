"""1.12: дописанное «Выгрузка: Новгородская 6 Контакт: 89324011437» — в пункты заявки (только пустые)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from utils.note_fields import fields_from, merge  # noqa: E402

assert fields_from('Выгрузка: Новгородская 6 Контакт: 89324011437') == {'unload': 'Новгородская 6',
                                                                         'unload_contact': '89324011437'}
assert fields_from('Загрузка: Обухово, Контакт Иван 8911') == {'load': 'Обухово', 'load_contact': 'Иван 8911'}
assert fields_from('Пропуск на въезд заказан') == {}
new, added = merge({'load': 'Екатериновка', 'unload': ''}, 'Выгрузка: Новгородская 6 Контакт: 89324011437')
assert new['unload'] == 'Новгородская 6' and new['load'] == 'Екатериновка' and set(added) == {'unload', 'unload_contact'}
new, added = merge({'unload': 'Шушары'}, 'Выгрузка: Парнас')
assert new['unload'] == 'Шушары' and added == []
print('OK')
