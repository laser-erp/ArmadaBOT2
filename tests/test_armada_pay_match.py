"""24.12: поступления выписки → оплаты и вопросы по календарю АРМАДЫ (без сети). Запуск: test_armada_pay_match.py"""
import os
import sys
import tempfile
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
cfg = types.ModuleType('config')
cfg.__dict__.update(admin=[1], token='', GS_table='', GS_macros='')
sys.modules['config'] = cfg
import gspread  # noqa: E402
gspread.service_account = lambda **kw: types.SimpleNamespace(open_by_url=lambda u: None)
from utils import bank_store  # noqa: E402
bank_store.BASE = tempfile.mkdtemp()
from utils import armada_pay_rows as APR, armada_pay_write as APW, armada_pay_match  # noqa: E402

ROWS = [[''] * 19 for _ in range(7)]
PAID = []


def _row(key, name, amount, cond, trip='24.11.2026', paid=''):
    r = [''] * 19
    r[1], r[2], r[3], r[4], r[8], r[11] = trip, name, amount, cond, paid, key
    return r


def fake_mark(key, amount_kop=None, paid_at=None, comment='', external_id=None, how=None):
    PAID.append((key, paid_at))
    return {'ok': True, 'idempotent': False, 'amountKop': amount_kop, 'paidAt': paid_at}


APR.rows = lambda: ROWS
APW.mark_paid = fake_mark
APR.key_of = lambda r: str((r or {}).get('externalKey') or '')
APR.find = lambda rows_, keys: []

T = lambda i, amt, name, purpose='': {'id': i, 'amount': amt, 'date': '2026-12-03T10:00', 'name': name, 'inn': '', 'purpose': purpose}  # noqa: E731

# 1) одно поступление = один счёт: «Пришло … — счёт оплачен»
ROWS[:] = [[''] * 19 for _ in range(7)] + [
    _row('k77', 'ИП Лунев Алексей Владимирович', '8 000 ₽', 'Счёт №77; 5 б.д.', '25.11.2026'),
    _row('k78', 'ИП Лунев Алексей Владимирович', '9 000 ₽', 'Счёт №78; 5 б.д.', '25.11.2026')]
PAID.clear()
out = armada_pay_match.run([T('a', '8000.00', 'ИП Лунев Алексей Владимирович', 'Оплата по счёту №77')], set())
assert PAID == [('k77', '2026-12-03')] and out and 'Пришло 8 000 ₽' in out[0] and 'счёт №77 оплачен' in out[0], (PAID, out)

# 2) один платёж за два рейса по сумме (однозначный набор) → оба оплачены
ROWS[:] = [[''] * 19 for _ in range(7)] + [
    _row('k1', 'ООО «АТП-15 Логистика»', '6 000 ₽', '1–2 б.д.', '24.11.2026'),
    _row('k2', 'ООО «АТП-15 Логистика»', '7 000 ₽', 'Счёт №78; 2 б.д.', '25.11.2026')]
PAID.clear()
out = armada_pay_match.run([T('b', '13000.00', 'ООО АТП-15 ЛОГИСТИКА')], set())
assert sorted(PAID) == [('k1', '2026-12-03'), ('k2', '2026-12-03')] and 'одним платежом' in out[0], (PAID, out)

# 3) неоднозначно — вопрос админу (pay_pick, источник armada), оплат нет
bank_store.save('pay_pick', {})
ROWS[:] = [[''] * 19 for _ in range(7)] + [
    _row('k3', 'ИП Мирончук', '9 000 ₽', 'Счёт №79', '30.11.2026'),
    _row('k4', 'ИП Мирончук', '10 000 ₽', 'Счёт №80', '01.12.2026'),
    _row('k5', 'ИП Мирончук', '10 000 ₽', 'Счёт №81', '02.12.2026')]
PAID.clear()
out = armada_pay_match.run([T('c', '19000.00', 'ИП Мирончук', 'Оплата за перевозки')], set())
p = bank_store.load('pay_pick')['c']
assert PAID == [] and out == [] and p['sent'] is False and p.get('src') == 'armada' and len(p['rows']) == 3, p
print('test_armada_pay_match OK')
