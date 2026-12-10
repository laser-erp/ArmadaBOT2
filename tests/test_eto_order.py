"""2.12: после ЕТО при заказе — одно сообщение: заказ и под ним «Выехал» (без «Следующий заказ»). Без сети.
Запуск: python tests/test_eto_order.py"""
import asyncio
import os
import sys
import types
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
cfg = types.ModuleType('config')
cfg.__dict__.update(admin=[1], token='', GS_table='', GS_macros='')
sys.modules['config'] = cfg
import gspread  # noqa: E402
gspread.service_account = lambda **kw: types.SimpleNamespace(open_by_url=lambda u: None)
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton  # noqa: E402
from handlers.user import eto  # noqa: E402
from utils import zayavka_queue as zq  # noqa: E402
import utils.zayavka_driver as zd  # noqa: E402
OUT = []


class Msg:
    async def answer(self, text, reply_markup=None):
        OUT.append((text, reply_markup))


def menu():
    m = InlineKeyboardMarkup()
    m.add(InlineKeyboardButton('🚛 Выехал', callback_data='departed'))
    m.add(InlineKeyboardButton('📋 Следующий заказ 02.12 11:00', callback_data='zv_next'))
    return m


zq.mine = lambda uid, now: ('z1', {'fields': {'load': 'Ольгинская 2'}})
zd.message = lambda f, extra: '📋 Заказ\nЗагрузка: Ольгинская 2'
assert asyncio.run(eto._where_to(Msg(), 5, menu())) is True
text, m = OUT[-1]
data = [b.callback_data for row in m.inline_keyboard for b in row]
assert 'Ольгинская' in text and 'Выехал' in text and data == ['departed'], (text, data)
zq.mine = lambda uid, now: (None, None)
assert asyncio.run(eto._where_to(Msg(), 5, menu())) is False and len(OUT) == 1
print('OK')
