"""Кнопки карточки заявки помнят СВОЮ заявку (Евгений 1.12: «нажал, но пришлось заново файл отправлять»).
Раньше кнопки брали «последнюю заявку» из памяти разговора (zv), а она стиралась после ЕТО/смены или новой заявки →
«Заявка устарела». Теперь к данным кнопки дописано «~<номер заявки>»: перед обработкой номер снимается и кладётся в zv."""
from aiogram.dispatcher.middlewares import BaseMiddleware
from aiogram.types import CallbackQuery, InlineKeyboardMarkup

SEP = '~'
PREFIXES = ('zv_', 'zvsg_', 'bk_z')


def tag(markup: InlineKeyboardMarkup, zid):
    """Дописать номер заявки ко всем кнопкам заявки (влезает в 64 байта Telegram — иначе как было)."""
    if not zid:
        return markup
    for row in markup.inline_keyboard:
        for b in row:
            d = b.callback_data or ''
            if d.startswith(PREFIXES) and SEP not in d and len((d + SEP + zid).encode()) <= 64:
                b.callback_data = d + SEP + zid
    return markup


class ZvTagMiddleware(BaseMiddleware):
    async def on_pre_process_callback_query(self, query: CallbackQuery, data: dict):
        d = query.data or ''
        if SEP not in d or not d.startswith(PREFIXES):
            return
        base, zid = d.split(SEP, 1)
        query.data = base
        from aiogram import Dispatcher
        state = Dispatcher.get_current().current_state(chat=query.message.chat.id, user=query.from_user.id)
        await state.update_data(zv=zid)
