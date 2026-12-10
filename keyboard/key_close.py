"""Кнопки закрытия заказа: продолжить рейс или закончить заказ (Евгений 18.11)."""
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton


def continue_or_close(track_id):
    markup = InlineKeyboardMarkup(resize_keyboard=True, row_width=1)
    markup.add(InlineKeyboardButton(text='✏️ Продолжаю рейс — дописать маршрут', callback_data=f"yes_track_{track_id}"))
    markup.add(InlineKeyboardButton(text='✅ Заканчиваю заказ', callback_data=f"no_track_{track_id}"))
    return markup
