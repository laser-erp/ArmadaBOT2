"""7.12: статус письма через API «Почта Бизнес» (shipment/search). Запуск: python tests/test_post_track_business.py"""
import os
import sys
import types
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from utils import pochta_otpravka as po, post_track  # noqa: E402

po.ready = lambda: True
RESP = [{'barcode': '8020', 'human-operation-name': 'Неудачная попытка вручения', 'arrival-date': '2026-12-06T14:31:18.000Z'}]
po._call = lambda m, path, **kw: types.SimpleNamespace(json=lambda: RESP)
ops = post_track._otpravka('8020')
assert ops == [(0, '2026-12-06', 'Неудачная попытка вручения')], ops  # 16.12: не «принято» — дата отправки не берётся из неудачи
assert post_track.dates(ops) == ('', '')
RESP[0]['human-operation-name'] = 'Вручение адресату'
assert post_track.dates(post_track._otpravka('8020'))[1] == '2026-12-06'
# 16.12: kind=1 — только «Принято/Приём»; прибытие/«Получено»/разрешено/«Покинуло место приема» — 0
for name, kind in (('Принято в отделении связи', 1), ('Приём', 1), ('Прием отправления', 1),
                   ('Получено', 0), ('Прибыло в место вручения', 0), ('Покинуло место приема', 0),
                   ('Вручение разрешено', 0), ('Ожидает адресата в месте вручения', 0)):
    RESP[0]['human-operation-name'] = name
    assert post_track._otpravka('8020')[0][0] == kind, (name, post_track._otpravka('8020'))
RESP[:] = []
assert post_track._otpravka('8020') == []  # не из «Почта Бизнес» → открытый трекинг
print('OK')
