"""Заявка 5 от 17.12.2026 (ЭЗЗ, АртДекор): две загрузки и две выгрузки."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from utils import armada_sync, armada_sync_points, zayavka_driver, zayavka_points

TEXT = '''Заказ-заявка на перевозку грузов
Погрузка
ООО «АртДекор», ИНН: 7814717600 | 78, муниципальный округ Юнтолово, Автобусная, д 5, литера Б
(название и ИНН владельца пункта погрузки, адрес)
ООО "ПАНОРАМА. Оконный завод", ИНН: 7806478885 | 78, поселок Металлострой, на Металлострой, д 5, к 48, литера К
(название и ИНН владельца пункта погрузки, адрес)
21.12.2026 13:00
(дата и время на погрузку)
Разгрузка
78, поселок Металлострой, на Металлострой, д 5, к 48, литера К
(адрес пункта выгрузки)
78, муниципальный округ Юнтолово, Автобусная, д 5, литера Б
(адрес пункта выгрузки)
Требования к авто
'''
f = zayavka_points.attach({}, TEXT)
assert len(f['loadPoints']) == 2, f
assert len(f['unloadPoints']) == 2, f
assert f['load'] == f['loadPoints'][0]['address']
assert f['unload'] == f['unloadPoints'][0]['address']
assert len(armada_sync_points.route_points(f)) == 4
assert 'Загрузка 2' in zayavka_driver.message(f)
assert 'Выгрузка 2' in zayavka_driver.message(f)
meta = {'fields': f, 'how': 'pdf'}
order = armada_sync._request_order_payload('test', meta, {'id': 'own', 'name': 'Армада'}, {'id': 'cust'}, 'Заказчик', 'space')
assert len(order['routePoints']) == 4, order
assert order['loadingAddress'] == f['load']
print('OK: 2 загрузки и 2 выгрузки')
