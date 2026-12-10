"""1.12: кнопки карточки заявки несут номер заявки; перед обработкой он снимается и кладётся в память разговора."""
import asyncio
import os
import sys
import types

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
try:
    from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
except ImportError:
    print('OK (aiogram не установлен — пропуск)')
    raise SystemExit(0)
from middlewares import zv_tag  # noqa: E402

m = InlineKeyboardMarkup()
m.add(InlineKeyboardButton('👤 Водитель', callback_data='zv_r_12345'), InlineKeyboardButton('Меню', callback_data='menu'))
zv_tag.tag(m, '20261130-214810-123')
assert m.inline_keyboard[0][0].callback_data == 'zv_r_12345~20261130-214810-123'
assert m.inline_keyboard[0][1].callback_data == 'menu'

saved = {}


class St:
    async def update_data(self, **kw):
        saved.update(kw)


import aiogram  # noqa: E402
aiogram.Dispatcher.get_current = staticmethod(lambda: types.SimpleNamespace(current_state=lambda chat, user: St()))
q = types.SimpleNamespace(data='zv_r_12345~20261130-214810-123', message=types.SimpleNamespace(chat=types.SimpleNamespace(id=1)),
                          from_user=types.SimpleNamespace(id=1))
asyncio.run(zv_tag.ZvTagMiddleware().on_pre_process_callback_query(q, {}))
assert q.data == 'zv_r_12345' and saved == {'zv': '20261130-214810-123'}
print('OK')
