"""7.12: «почему Ракете и АТП ещё нужен счёт?» — заказ, оплаченный без счёта (карта, зачёт, наличные), не «нужен счёт».
Без сети. Запуск: python tests/test_orders_paid.py"""
import os
import sys
import types
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
cfg = types.ModuleType('config')
cfg.__dict__.update(admin=[1], token='', GS_table='', GS_macros='')
sys.modules['config'] = cfg
import gspread  # noqa: E402
gspread.service_account = lambda **kw: types.SimpleNamespace(open_by_url=lambda u: None)
import gs.pay_calendar as pc  # noqa: E402
import gs.sheets as sheets  # noqa: E402
import gs.gs as gsmod  # noqa: E402
from utils import orders_paid  # noqa: E402

pc.FIRST = 8
ROWS = [[]] * 7 + [
    ['', '24.11.2026', 'ООО «АТП-15»', '6 000 ₽', 'По оригиналам', '', '', '', '02.12.2026', 'Оплачено', '', '803'],        # №10, без счёта
    ['', '01.12.2026', 'ООО «Ракета»', '7 500 ₽', 'Оплата на карту в счёт аренды', '', '', '', '02.12.2026', 'Оплачено', '', '816'],  # №17
    ['', '04.12.2026', 'ИП Мирончук', '12 000 ₽', 'Счёт №84', '', '', '', '', 'Ожидает документы', '', '819']]              # №20 — не оплачен
Z = [''] * 820
for main, tid in ((803, '10'), (816, '17'), (819, '20')):
    Z[main - 1] = tid
pc._ws = lambda: types.SimpleNamespace(get_all_values=lambda: ROWS)
sheets.main = lambda book: types.SimpleNamespace(col_values=lambda n: Z)
gsmod._book = lambda: None
assert orders_paid.paid_ids() == {'10', '17'}, orders_paid.paid_ids()

# значок: без счёта и оплачен → ✅, без счёта и не оплачен → 🧾
src = open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'handlers/admin/orders_list.py'), encoding='utf-8').read()
import ast  # noqa: E402
fn = next(n for n in ast.parse(src).body if isinstance(n, ast.FunctionDef) and n.name == 'icon')
sys.modules['utils.bank_docs'] = types.SimpleNamespace(key_for=lambda zid, tid: f't{tid}')
ns = {}
exec(compile(ast.Module([fn], []), 'ol', 'exec'), ns)
T = lambda i: types.SimpleNamespace(id=i, status='closed')  # noqa: E731
icon = ns['icon']
assert icon(T(10), {}, {'10'}) == '✅' and icon(T(20), {}, {'10'}) == '🧾'
assert icon(T(21), {'t21': {'bill': 'b'}}, set()) == '💳' and icon(T(21), {'t21': {'bill': 'b', 'status': 'paid'}}, set()) == '✅'
assert orders_paid.is_test(types.SimpleNamespace(customer='Тестовый заказ', track='')) and orders_paid.is_test(types.SimpleNamespace(customer='', track='тестовый рейс'))
assert not orders_paid.is_test(types.SimpleNamespace(customer='ИП Мирончук', track='СПб → Москва'))
print('OK')
