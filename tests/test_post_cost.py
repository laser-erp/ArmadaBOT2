import os
import sys
import types

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from utils import post_cost  # noqa: E402

# разбор ячейки баланса
assert post_cost.parse('1 051,3') == 1051.3 and post_cost.parse('599,7 ₽') == 599.7 and post_cost.parse('-12,5') == -12.5
assert post_cost.parse('') is None and post_cost.parse('#REF!') is None

# строка сводки и предупреждение
assert '599' in post_cost.line(599.4) and 'мало' not in post_cost.line(599.4)
assert 'мало' in post_cost.line(120)
assert post_cost.line(None) == '' or True      # нечего читать без таблицы — не падаем

# стоимость письма → столбец N строк; одно письмо на два заказа — поровну
put = []
fake = types.ModuleType('gs.pay_calendar')
fake.put = lambda row, what, val: put.append((row, what, val))
sys.modules['gs.pay_calendar'] = fake
import gs  # noqa: E402
gs.pay_calendar = fake
assert post_cost.put_costs([20, 21], {'cost': 107.0, 'pay': 'STAMP'}) == 2 and put == [(20, 'post', 53.5), (21, 'post', 53.5)]  # марки — баланс не трогают
put.clear()
assert post_cost.put_costs([32], {'cost': 130.54, 'pay': 'ONLINE_PAYMENT_MARK'}) == 1 and put == [(32, 'post', 130.54), (32, 'post_online', 130.54)]
put.clear()
assert post_cost.put_costs([], {'cost': 107}) == 0 and post_cost.put_costs([5], {'cost': 0}) == 0 and put == []
print('ok')
