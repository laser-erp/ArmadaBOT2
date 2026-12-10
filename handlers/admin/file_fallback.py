"""Файл/фото от админа, которое никто не поймал (Евгений 1.12: переслал карточку «Ратибора» — бот ничего не ответил).
Бот помнит шаг между перезапусками (utils/fsm_store); если админ стоит на шаге, который ждёт текст (например, «Укажите
заказчика»), фото раньше молча терялось. Теперь — как фото вне шага: бот сам понимает, что прислали (заявка, карточка…).
Регистрируется ПОСЛЕДНИМ: шаги, которые сами ждут файл (документы заказа, сканы, чек…), срабатывают раньше."""
import logging

from aiogram import Dispatcher
from aiogram.dispatcher import FSMContext
from aiogram.types import Message

import config


async def got_any(message: Message, state: FSMContext, db):
    step = await state.get_state()
    logging.info('Файл от админа на шаге %s — разбираю как новый документ', step)
    from handlers.admin.zayavka import got
    await got(message, state, db)


async def token_any(message: Message, state: FSMContext):
    """1.12 (Евгений: «отправил токен, а он молчит»): токен прислан без /pochta_token — не молчим и не оставляем его в
    чате. Токен трекинга (eyJ…) — сохраняем и проверяем; токен «Почта Бизнес» — удаляем и ведём на /pochta_otpravka."""
    import re
    from utils import pochta_token as pt
    text = (message.text or '').strip()
    jwt = pt.find(text)
    biz = not jwt and re.fullmatch(r'[A-Za-z0-9_-]{25,40}', text)
    if not (jwt or biz):
        return
    try:
        await message.delete()
    except Exception:
        pass
    if biz:
        await message.answer('🔐 Похоже на токен «Почта Бизнес» — сообщение удалил. Чтобы подключить оформление писем, '
                             'отправьте /pochta_otpravka и пришлите токен, логин и пароль по очереди.')
        return
    from utils.busy import run
    good = await run(pt.probe, jwt)
    pt.save(token=jwt, mode=good)
    await message.answer('🔐 Это токен трекинга Почты — сообщение удалил, токен сохранил на сервере.\n'
                         + ('✅ Почта отвечает — трижды в день проверяю треки из календаря.' if good else
                            '⚠️ Почта пока не приняла запрос (возможно, лимит «0 из 0» в кабинете). Ответ передал Claude.'))


def register_file_fallback(dp: Dispatcher):
    dp.register_message_handler(token_any, lambda m: m.from_user.id in config.admin, state=None, content_types=['text'])
    dp.register_message_handler(got_any, lambda m: m.from_user.id in config.admin, state='*',
                                content_types=['document', 'photo'])
