"""Команды для MAX:
/max_token — (админ) положить токен бота MAX: сообщение с токеном бот сразу удаляет, токен — только на сервере.
/max — (любой, в Telegram) код из 6 цифр: прислать его боту в MAX, чтобы там работать под своей учётной записью."""
from aiogram import Bot, Dispatcher
from aiogram.dispatcher import FSMContext
from aiogram.dispatcher.middlewares import BaseMiddleware
from aiogram.types import Message

import config
from maxbot import api, store
from maxbot.incoming import UPD


async def ask_token(message: Message, state: FSMContext):
    await state.set_state('max_token')
    await message.answer('Пришлите токен бота MAX (business.max.ru → ваш бот → «Интеграция»). '
                         'Сообщение с токеном я сразу удалю.')


async def got_token(message: Message, state: FSMContext):
    tok = (message.text or '').strip()
    try:
        await message.delete()
    except Exception:
        pass
    await state.finish()
    try:
        me = await api.me(tok)
    except Exception as e:
        await message.answer(f'MAX не принял токен: {type(e).__name__} {str(e)[:200]}\nПроверьте и пришлите снова: /max_token')
        return
    api.save(token=tok)
    await message.answer(f'✅ Токен MAX принят: бот «{me.get("first_name") or me.get("name") or ""}» '
                         f'@{me.get("username") or ""}. Бот начнёт отвечать в MAX в течение минуты.')


async def code(message: Message):
    if message.from_user.id >= store.OFFSET:
        await message.answer('Код нужно получить в Telegram: наберите там /max.')
        return
    c = store.new_code(message.from_user.id)
    await message.answer(f'Код для MAX: <b>{c}</b> (действует час).\n'
                         'Откройте нашего бота в MAX и пришлите ему эти 6 цифр — '
                         'там будут ваши смены, заказы и кнопки, как здесь.', parse_mode='HTML')


class SeenTg(BaseMiddleware):
    """Человек написал в Telegram → ответы ему снова идут в Telegram."""

    async def on_pre_process_update(self, update, data):
        if update.update_id >= UPD:
            return
        u = (update.message or update.callback_query or update.edited_message)
        if u and getattr(u, 'from_user', None):
            store.seen_tg(u.from_user.id)
            from maxbot import backlog  # 7.12: зашёл в Telegram — досылаем то, что пришло, пока его здесь не было
            if backlog.pending(u.from_user.id, 'tg'):
                import asyncio
                asyncio.get_event_loop().create_task(backlog.flush(Bot.get_current(), u.from_user.id, 'tg'))


def register_max(dp: Dispatcher):
    dp.register_message_handler(ask_token, lambda m: m.from_user.id in config.admin, commands=['max_token'], state='*')
    dp.register_message_handler(got_token, state='max_token')
    dp.register_message_handler(code, commands=['max'], state='*')
    dp.setup_middleware(SeenTg())
