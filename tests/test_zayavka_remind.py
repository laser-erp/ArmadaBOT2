"""Заявка: когда напоминать водителю/админу (utils/zayavka_remind.py). Запуск: python tests/test_zayavka_remind.py"""
import datetime as dt
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from utils import zayavka_remind as zr

now = dt.datetime(2026, 11, 24, 15, 0)
assert zr.load_at({'date': '25.11.2026', 'time': '10:00'}, now) == (dt.date(2026, 11, 25), dt.time(10, 0))
assert zr.load_at({'date': '27.11 с 8 до 9', 'time': ''}, now) == (dt.date(2026, 11, 27), dt.time(8, 0))
assert zr.load_at({'date': '03.01', 'time': ''}, now) == (dt.date(2027, 1, 3), None)
assert zr.load_at({'date': '', 'time': ''}, now) == (None, None)

base = {'sent': True, 'message_id': 7, 'chat_id': 555, 'rider_name': 'Иванов', 'sent_at': '2026-11-24 12:00',
        'fields': {'date': '25.11.2026', 'time': '10:00', 'load': 'Салова 27', 'load_contact': 'Пётр'}}
at = lambda s: dt.datetime.strptime(s, '%Y-%m-%d %H:%M')
assert zr.due(base, at('2026-11-24 12:20')) == []
assert zr.due(base, at('2026-11-24 12:31')) == ['remind']
assert zr.due({**base, 'reminded': True}, at('2026-11-24 13:01')) == ['warn']
acc = {**base, 'accepted_at': '2026-11-24 12:05'}
assert zr.due(acc, at('2026-11-24 18:59')) == []
assert zr.due(acc, at('2026-11-24 19:02')) == ['evening']
assert zr.due({**acc, 'evening_done': True}, at('2026-11-25 08:01')) == ['before']
assert zr.due({**acc, 'evening_done': True, 'before_done': True}, at('2026-11-25 08:30')) == []
assert zr.due(acc, at('2026-11-25 10:30')) == [], 'загрузка прошла — не напоминаем'
assert zr.due({**acc, 'sent_at': '2026-11-24 20:00'}, at('2026-11-24 20:05')) == [], 'отправили после 19:00 — вечером не дублируем'
assert zr.due({**base, 'replaced_by': 'x'}, at('2026-11-24 13:01')) == []
# 16.12 (аудит 2.16): отменённая/закрытая/начатая заявка не напоминается
assert zr.due({**acc, 'cancelled': True}, at('2026-11-24 19:02')) == []
assert zr.due({**acc, 'done': True}, at('2026-11-24 19:02')) == []
assert zr.due({**acc, 'track_id': 20}, at('2026-11-24 19:02')) == []
assert zr.due({**base, 'cancelled': True}, at('2026-11-24 12:31')) == []
# is_open: отменённая заявка не считается открытой
from utils import zayavka_queue as zq  # noqa: E402
openm = {'sent': True, 'sent_at': '2026-11-24 12:00', 'message_id': 7, 'fields': {'date': '25.11.2026', 'time': '10:00'}}
assert zq.is_open(openm, now)
assert not zq.is_open({**openm, 'cancelled': True}, now)
assert not zq.is_open({**openm, 'done': True}, now)
print(zr.text('evening', acc)); print(zr.text('warn', base))
assert 'Завтра в 10:00' in zr.text('evening', acc) and 'Контакт: Пётр' in zr.text('evening', acc)
print('OK')
