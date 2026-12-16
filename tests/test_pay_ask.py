"""2.12: уведомление о сроке после вручения → мягкое напоминание после срока → через 5 раб. дней — кнопка админу;
ответ заказчика — даты по рейсам в P. Без сети. Запуск: python tests/test_pay_ask.py"""
import datetime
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
from utils import bank_store, pay_ask, pay_remind, pay_view  # noqa: E402
bank_store.BASE = tempfile.mkdtemp()
bank_store._to_sheet = lambda *a: None
D = datetime.date
ROWS = [[''] * 16 for _ in range(7)] + [
    ['1', '24.11.2026', 'ООО «АТП-15 Логистика»', '7 000 ₽', 'Счёт №78; 1–2 б.д.', '25.11.2026', '30.11.2026', '03.12.2026', '', '', '2', '807'],
    ['2', '24.11.2026', 'ООО АТП-15 ЛОГИСТИКА', '6 000 ₽', 'по оригиналам', '25.11.2026', '30.11.2026', '03.12.2026', '', '', '2', '803'],
    ['1', '17.11.2026', 'Мидиал', '20 000 ₽', 'Наличные', '', '16.11.2026', '20.11.2026', '', '', '', '791'],
    ['1', '01.12.2026', 'Геотех', '8 400 ₽', '5 б/д', '', '', '', '', '', '5', '815']]
ROWS = [r + [''] * (16 - len(r)) for r in ROWS]
W = []
from gs import pay_calendar as pc  # noqa: E402
pc._ws = lambda: types.SimpleNamespace(get_all_values=lambda: ROWS, acell=lambda a: types.SimpleNamespace(value='x'),
                                       update=lambda a1, v, **k: W.append((a1, v[0][0])))
pc.row_of_trip = lambda rows, mr: {'807': 8, '803': 9}.get(str(mr))
pay_ask.track_ids = pay_remind.track_ids = lambda keys: '13'
SENT = []


def fake_send(keys, rows, tid, body, kind):
    SENT.append((kind, ','.join(keys), body))
    return 'atp@ya.ru'
pay_ask.send = fake_send
pay_remind.send = fake_send
ROWS[7][7] = ROWS[8][7] = '09.12.2026'  # срок по заявке подальше — чтобы дошло до уведомления
out = pay_ask.run(D(2026, 12, 1))
assert [(k, x) for k, x, _ in SENT] == [('ask', '807,803')] and 'на какую дату запланирована' in SENT[0][2], SENT
assert '1) счёт №78 (перевозка 24.11) — 7 000 ₽\n2) перевозка' in SENT[0][2] and '«1 — 10.12, 2 — 15.12»' in SENT[0][2], SENT[0][2]
assert pay_ask.run(D(2026, 12, 2)) == [] and len(SENT) == 1  # ждём 2 раб. дня
pay_ask.run(D(2026, 12, 3))
assert SENT[-1][0] == 'notice' and '— до 09.12' in SENT[-1][2] and '«1 — 12.12, 2 — 17.12»' in SENT[-1][2], SENT[-1]
assert pay_ask.run(D(2026, 12, 4)) == [] and len(SENT) == 2  # уведомляем один раз
ROWS[7][7] = ROWS[8][7] = '03.12.2026'
assert pay_remind.run(D(2026, 12, 3)) == []  # срок сегодня — не напоминаем
out = pay_remind.run(D(2026, 12, 4))
assert SENT[-1][0] == 'remind' and 'Оплата ожидалась' in SENT[-1][2] and 'ст. 395' not in SENT[-1][2], SENT[-1]
assert out[0][1] is None
assert pay_remind.run(D(2026, 12, 9)) == []  # 5 раб. дней ещё не прошло (03.12 → 10.12)
out = pay_remind.run(D(2026, 12, 10))
assert out[0][1] == ['807', '803'] and 'больше 5 рабочих дней' in out[0][0], out
rs, body = pay_remind.hard_text(['807', '803'], D(2026, 12, 10))
assert 'ст. 395 ГК РФ' in body and 'до 17.12.2026' in body, body
# ответ заказчика: по рейсам
bank_store.save('mail_sent', {'<m1>': {'pay_ask_row': '807,803', 'pay_items': [
    {'key': '807', 'n': 1, 'bill': '78', 'amount': '7000'}, {'key': '803', 'n': 2, 'bill': '', 'amount': '6000'}]}})
from handlers.admin import pay_ask_reply as pr  # noqa: E402
import utils.pay_date as pd  # noqa: E402
_pm = pd.parse_many
pd.parse_many = lambda t, items, today=None: _pm(t, items, D(2026, 12, 2))
text, btns = pr.on_reply({'in_reply_to': '<m1>', 'body': '1 - 05.12 2 - 10.12'})
assert W[-2:] == [('P8', '05.12.2026'), ('P9', '10.12.2026')] and '№78 — 05.12.2026' in text and not btns, (W, text)
assert bank_store.load('pay_ask')['807'] == {'ask': '2026-12-01', 'notice': '2026-12-03'}  # новая дата — напоминания заново
text, btns = pr.on_reply({'in_reply_to': '<m1>', 'body': 'Передали в бухгалтерию'})
assert 'не нашёл' in text and [b.callback_data for b in btns] == ['pdd_807', 'pdd_803'], btns
ROWS[7][15] = '05.12.2026'
assert 'до 05.12 (обещали)' in pay_view.text(ROWS, D(2026, 12, 2))
# 16.12 (аудит): дата вручения в письме — максимум по дате, а не строкой
rows_l = [list(ROWS[7]) + [''] * 16, list(ROWS[8]) + [''] * 16]
rows_l[0][6], rows_l[1][6] = '28.11.2026', '03.12.2026'
assert '03.12.2026' in pay_ask.letter(rows_l, 'ask'), pay_ask.letter(rows_l, 'ask')
assert '28.11.2026' not in pay_ask.letter(rows_l, 'ask')
print('OK')

# срок уже прошёл, ещё не спрашивали — только напоминание, без вопроса
bank_store.save('pay_ask', {})
SENT.clear()
ROWS[7][15] = ''
assert pay_ask.run(D(2026, 12, 4)) == [] and SENT == []
pay_remind.run(D(2026, 12, 4))
assert [k for k, _, _ in SENT] == ['remind'], SENT
print('OK overdue')
