"""Короткий маршрут для кнопок (utils/route_short.py). Запуск: python tests/test_route_short.py"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from utils.route_short import short

cases = {
    'г.Санкт-Петербург, Волго-Донской пр., д.1 (ТДК-Петербург) → г. Санкт-Петербург, Ольгинская дорога д.3/20с1':
        'Волго-Донской 1 → Ольгинская 3/20с1',
    'Парголово, балткерама, подгорная 61 лестница 7 → СПб, Московский пр. д. 65 Э': 'Парголово 61 → Московский 65',
    'Смолячкова 4 - Московский пр-т 65': 'Смолячкова 4 → Московский 65',
    'Сертолово': 'Сертолово',
    '': '—',
}
for route, want in cases.items():
    assert short(route) == want, (route, short(route))
assert len(short('А' * 200)) <= 36
print('OK')
