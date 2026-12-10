"""7.12: «Назад» под экранами выбора. Запуск: python tests/test_back_btn.py"""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton  # noqa: E402
from utils import back_btn  # noqa: E402

m = InlineKeyboardMarkup().add(InlineKeyboardButton(text='№84', callback_data='bkp_k_x'))
back_btn.add(m)
assert [b.callback_data for r in m.inline_keyboard for b in r] == ['bkp_k_x', 'menu_close']
back_btn.add(m)  # второй раз — не добавляем
assert len(m.inline_keyboard) == 2
own = InlineKeyboardMarkup().add(InlineKeyboardButton(text='🔙 Назад', callback_data='orders_back'))
assert len(back_btn.add(own).inline_keyboard) == 1  # своя «Назад» уже есть
assert not 'bkp_k_x'.startswith('bkpu_') and 'bkpu_k'.startswith('bkpu_') and not 'bkpu_k'.startswith('bkp_')  # префиксы не пересекаются
import asyncio  # noqa: E402
import types  # noqa: E402
LOG = []


async def _del():
    LOG.append('delete')


async def _bad():
    raise RuntimeError('нельзя')


async def _edit(reply_markup=None):
    LOG.append('buttons')
asyncio.run(back_btn.remove(types.SimpleNamespace(message=types.SimpleNamespace(delete=_del, edit_reply_markup=_edit))))
asyncio.run(back_btn.remove(types.SimpleNamespace(message=types.SimpleNamespace(delete=_bad, edit_reply_markup=_edit))))
assert LOG == ['delete', 'buttons'], LOG  # удалить; не вышло — хотя бы убрать кнопки
print('OK')
