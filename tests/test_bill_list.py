"""11.12: /scheta — неоплаченные счета поставщиков с кнопками (карточка из письма терялась в чате).
Запуск: python tests/test_bill_list.py"""
import asyncio
import json
import os
import sys
import tempfile
import types
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
cfg = types.ModuleType('config')
cfg.__dict__.update(admin=[1], token='', GS_table='', GS_macros='', TOCHKA_JWT='x')
sys.modules['config'] = cfg
import gspread  # noqa: E402
gspread.service_account = lambda **kw: types.SimpleNamespace(open_by_url=lambda u: None)
from utils import bank_store  # noqa: E402
bank_store.BASE = tempfile.mkdtemp()
BANK = {
    '1': {'who': 'Аренда офиса (ГСИ)', 'sum': '7 258,88', 'status': 'open', 'no': '4208', 'due': ''},
    '2': {'who': 'ЗСД', 'sum': '1 200', 'status': 'to_sign', 'no': '0836804', 'due': '15.12.2026'},
    '3': {'who': 'Билайн', 'sum': '900', 'status': 'paid', 'no': '7712-55'},
    '4': {'who': 'СЗУК', 'status': 'open', 'no': '', 'sum': ''},
}
json.dump(BANK, open(os.path.join(bank_store.BASE, 'supplier_bills.json'), 'w', encoding='utf-8'),
          ensure_ascii=False, indent=1)

from handlers.admin import bill_list as bl  # noqa: E402

rows = bl.open_bills()  # оплаченный №3 — не показываем; со сроком — первым
assert [bid for bid, _ in rows] == ['2', '1', '4'], rows
assert bl._line(BANK['1']).startswith('• № 4208 · Аренда офиса (ГСИ): 7 258,88 ₽'), bl._line(BANK['1'])
assert 'сумма не известна' in bl._line(BANK['4']) and 'без номера' in bl._line(BANK['4'])
kd = [[b.callback_data for b in row] for row in bl.keyboard(rows).inline_keyboard]
assert kd == [['sb_pp_2', 'sb_paid_2'], ['sb_pp_1', 'sb_paid_1'], ['sb_pp_4', 'sb_paid_4']], kd
assert 'sb_pp_3' not in str(kd)


class Msg:
    def __init__(self, uid):
        self.from_user = types.SimpleNamespace(id=uid)
        self.sent = []

    async def answer(self, text, **kw):
        self.sent.append((text, kw))


m = Msg(1)
asyncio.run(bl.scheta(m))
text, kw = m.sent[0]
assert 'Счета поставщиков к оплате' in text and '№ 4208' in text and '7 258,88' in text, text
assert kw.get('reply_markup') is not None

m2 = Msg(999)  # не админ — молчит
asyncio.run(bl.scheta(m2))
assert m2.sent == [], m2.sent

bank_store.save('supplier_bills', {})
m3 = Msg(1)
asyncio.run(bl.scheta(m3))
assert 'Неоплаченных счетов поставщиков нет' in m3.sent[0][0], m3.sent
print('ok: /scheta показывает неоплаченные счета с кнопками')
