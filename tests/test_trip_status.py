"""1.12: шаг заказа сохраняется в файл (перезапуск бота не сбрасывает); «Закрыть заказ» — только после «Загрузился»."""
import importlib
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from utils import trip_status as ts  # noqa: E402

ts.FILE = os.path.join(tempfile.mkdtemp(), 'ts.json')
ts._status = {}
ts.set_loaded(7)
assert ts._load() == {7: 'loaded'}
ts.reset(7)
assert ts._load() == {}
try:
    from keyboard.key_user import main_menu_close_order
except Exception:
    print('OK (без aiogram — клавиатуру не проверяем)')
    raise SystemExit(0)
data = lambda m: [b.callback_data for r in m.inline_keyboard for b in r]  # noqa: E731
assert data(main_menu_close_order(loaded=False)) == ['loaded', 'order_info']
assert data(main_menu_close_order(loaded=True)) == ['cancel_order', 'order_info']
print('OK')
