"""1.12: водителю — закреплённая за ним сегодняшняя заявка, даже если «✅ Отправить» не нажали (не очередь, не отмена)."""
import datetime
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from utils import zayavka_queue as zq  # noqa: E402

now = datetime.datetime(2026, 12, 1, 8, 0)
F = {'date': '01.12.2026', 'time': '09:00', 'load': 'Бульвар Головнина 11', 'unload': 'Ольгинская дорога д.2'}
data = [('20261130-2148-1', {'rider_id': 7, 'fields': F, 'cancelled': True}),
        ('20261201-0800-1', {'rider_id': 7, 'fields': F}),
        ('20261201-0800-2', {'rider_id': 7, 'fields': F, 'queued': True}),
        ('20261201-0800-3', {'rider_id': 8, 'fields': F}),
        ('20261129-0800-1', {'rider_id': 7, 'fields': {**F, 'date': '29.11.2026'}})]
zq._all = lambda: data
zid, meta = zq.mine(7, now)
assert zid == '20261201-0800-1', zid
assert zq.route(meta['fields']) == 'Бульвар Головнина 11 → Ольгинская дорога д.2'
assert zq.mine(9, now) == (None, None)
print('OK')
