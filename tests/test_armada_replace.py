"""Новая версия заявки находит прежний заказ и заменяет его, а не создаёт дубль."""
import json
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from utils import armada_sync_replace, zayavka_store

NEW = {'fields': {'date': '21.12.2026', 'load': '78, Автобусная, д 5, литера Б',
                  'unload': '78, посёлок Металлострой, д 5, к 48', 'inn': '7814717600',
                  'price': 15000}, 'src_hash': 'newhash'}
OLD = {'fields': {'date': '21.12.2026', 'load': '78, Автобусная, д 5, литера Б',
                  'unload': '78, посёлок Металлострой, д 5, к 48', 'inn': '7814717600',
                  'price': 10000}, 'src_hash': 'oldhash'}
old_base = zayavka_store.BASE
with tempfile.TemporaryDirectory() as td:
    zayavka_store.BASE = td
    os.makedirs(os.path.join(td, '20261218-005853-841'))
    json.dump(OLD, open(os.path.join(td, '20261218-005853-841', 'meta.json'), 'w', encoding='utf-8'))
    items = armada_sync_replace.candidates('20261221-003615-710', NEW)
    assert items and items[0][1] == '20261218-005853-841', items
    assert items[0][2] == 'bot-z-20261218-005853-841', items
    existing = {'id': 'bot-z-20261218-005853-841', 'sequentialNumber': 30, 'createdAt': 'old',
                'priceForClient': 10000, 'routePoints': [{'kind': 'loading', 'address': 'old'}]}
    merged = armada_sync_replace.merge(existing, {'id': 'new', 'priceForClient': 15000,
                                                  'routePoints': [{'kind': 'loading', 'address': 'new'}]}, existing['id'])
    assert merged['sequentialNumber'] == 30 and merged['createdAt'] == 'old', merged
    assert merged['priceForClient'] == 15000 and merged['routePoints'][0]['address'] == 'new', merged
    assert armada_sync_replace.replaceable(existing)
    assert not armada_sync_replace.replaceable({**existing, 'driverName': 'Иван'})
zayavka_store.BASE = old_base
print('OK: замена находит прежний заказ и сохраняет номер')
