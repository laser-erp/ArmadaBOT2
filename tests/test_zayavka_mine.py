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

# 16.12: заявка с вчерашней датой, но присланная/принятая сегодня — актуальна (АртДекор №3: PDF 15.12, рейс 16.12)
now2 = datetime.datetime(2026, 12, 16, 12, 45)
Fy = {'date': '15.12.2026', 'time': '13:00', 'load': 'Юнтолово, Автобусная, 5Б', 'unload': 'Металлострой, 5к48'}
fresh = {'rider_id': 7, 'fields': Fy, 'sent': True, 'sent_at': '2026-12-16 12:30'}
assert zq.is_open(fresh, now2), 'прислана сегодня — открыта'
accepted = {'rider_id': 7, 'fields': Fy, 'sent': True, 'sent_at': '2026-12-14 10:00', 'accepted_at': '2026-12-16 12:38'}
assert zq.is_open(accepted, now2), 'принята сегодня (заказ не начат) — открыта'
old_unaccepted = {'rider_id': 7, 'fields': Fy, 'sent': True, 'sent_at': '2026-12-13 10:00'}
assert not zq.is_open(old_unaccepted, now2), 'старая, не принята — закрыта'
started = {'rider_id': 7, 'fields': Fy, 'sent': True, 'sent_at': '2026-12-14 10:00', 'accepted_at': '2026-12-16 12:38', 'track_id': 27}
assert not zq.is_open(started, now2), 'заказ уже начат (есть track) — закрыта'
print('OK')
