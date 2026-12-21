"""21.12: трек бота → заказ Армады через привязанную заявку. Без сети. Запуск: python tests/test_armada_track_map.py"""
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from utils import bank_store, zayavka_store, armada_sync as A, armada_track_map as M  # noqa: E402

bank_store.BASE = tempfile.mkdtemp()
zayavka_store.BASE = tempfile.mkdtemp()
OLD = 'bot-z-20261218-005853-841'
NEWZ = '20261221-003615-710'


def zay(zid, **ch):
    os.makedirs(zayavka_store.path(zid), exist_ok=True)
    return zayavka_store.save(zid, **ch)


# 1) карта уже ведёт на заявку, а заявка привязана к старому заказу → берём старый заказ и чиним карту
bank_store.save('armada_sync', {'enabled': True, 'orders': {'30': 'bot-z-' + NEWZ}})
zay(NEWZ, track_id=30, armada_order_id=OLD)
assert A.mapped(30) == OLD
assert (bank_store.load('armada_sync')['orders']['30']) == OLD

# 2) карты нет — скан находит заявку и её привязанный заказ
bank_store.save('armada_sync', {'enabled': True, 'orders': {}})
assert A.mapped(30) == OLD
assert (bank_store.load('armada_sync')['orders']['30']) == OLD

# 3) правильная карта остаётся правильной
bank_store.save('armada_sync', {'enabled': True, 'orders': {'30': OLD}})
assert A.mapped(30) == OLD

# 4) заявка без привязки — как раньше bot-z-<zid>
bank_store.save('armada_sync', {'enabled': True, 'orders': {'31': 'bot-z-20261221-003615-711'}})
zay('20261221-003615-711', track_id=31)
assert A.mapped(31) == 'bot-z-20261221-003615-711'

# 5) несколько заявок на трек — выбираем привязанную, а не пустую, даже если она старее
bank_store.save('armada_sync', {'enabled': True, 'orders': {}})
zay('20261221-003615-712', track_id=32)
zay('20261221-003615-713', track_id=32, armada_order_id='old-order-32')
assert A.mapped(32) == 'old-order-32'

print('test_armada_track_map OK')
