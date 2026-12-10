"""1.12: «Загрузился» — водителю адрес выгрузки и контакт; нет заявки — маршрут заказа и подсказка."""
import os
import sys
import importlib.util
import types
sys.modules.setdefault('config', types.SimpleNamespace(admin=[]))

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
try:
    spec = importlib.util.spec_from_file_location('loaded', os.path.join(ROOT, 'handlers', 'user', 'loaded.py'))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
except ImportError:
    print('OK (нет aiogram/sqlalchemy — пропуск)')
    raise SystemExit(0)
t = m.unload_text({'unload': 'Ольгинская дорога д.2', 'unload_contact': 'Инна, 79883239035'})
assert '🏁 Выгрузка: Ольгинская дорога д.2' in t and '📞 Контакт на выгрузке: Инна, 79883239035' in t
t = m.unload_text({}, 'Головнина 11 — Ольгинская 2')
assert 'Маршрут заказа: Головнина 11 — Ольгинская 2' in t and 'диспетчера' in t
print('OK')

# 1.12: заказ без связи — берём сегодняшнюю заявку водителя (в т.ч. уже «отправленную» и без заказа)
import datetime  # noqa: E402
from utils import zayavka_queue as zq  # noqa: E402
today = datetime.date.today().strftime('%d.%m.%Y')
F = {'date': today, 'load': 'Головнина 11', 'unload': 'Ольгинская дорога д.2', 'unload_contact': 'Инна, 79883239035'}
zq._all = lambda: [('a', {'rider_id': 7, 'fields': F, 'cancelled': True}), ('b', {'rider_id': 7, 'fields': F, 'track_id': 3}),
                   ('c', {'rider_id': 7, 'fields': F}), ('d', {'rider_id': 8, 'fields': F})]
zid, meta = m.today_zayavka(7)
assert zid == 'c' and meta['fields']['unload'] == 'Ольгинская дорога д.2', zid
assert m.today_zayavka(9) == (None, None)
print('OK заявка дня')

# 1.12: водитель у заявки не выбран — ищем по совпадению маршрута заказа с адресами заявки
zq._all = lambda: [('x', {'fields': {**F, 'load': 'Санкт-Петербург, СОШ ВО Бульвар Головнина 11'}}),
                   ('y', {'fields': {**F, 'load': 'Парнас', 'unload': 'Шушары'}})]
zid, meta = m.today_zayavka(7, 'Головнина 11 - Ольгинская дорога 2')
assert zid == 'x', zid
assert m.today_zayavka(7, 'Кудрово - Мурино') == (None, None)
print('OK по маршруту')

y = (datetime.date.today() - datetime.timedelta(days=1)).strftime('%d.%m.%Y')
zq._all = lambda: [('old', {'fields': {**F, 'date': y, 'load': 'СОШ ВО Бульвар Головнина 11'}})]
assert m.today_zayavka(7, 'Головнина 11 - Ольгинская дорога 2')[0] == 'old'
print('OK вчерашняя')
