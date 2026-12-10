"""«🔙 Назад» под экраном выбора (Евгений 7.12: «под заказами и документами нет кнопок назад»). Нажатие — menu_close:
сообщение исчезает, меню, из которого пришли, остаётся выше. Уже есть «Назад» — второй не добавляем."""
from aiogram.types import InlineKeyboardButton


def add(markup):
    for row in markup.inline_keyboard:
        for b in row:
            if b.callback_data == 'menu_close' or 'Назад' in (b.text or ''):
                return markup
    markup.add(InlineKeyboardButton(text='🔙 Назад', callback_data='menu_close'))
    return markup


async def remove(query):
    """«Отмена» убирает экран целиком (Евгений 8.12: «нажал отмену, а сообщение осталось»); не удалилось — хотя бы кнопки."""
    try:
        await query.message.delete()
    except Exception:
        try:
            await query.message.edit_reply_markup(reply_markup=None)
        except Exception:
            pass
