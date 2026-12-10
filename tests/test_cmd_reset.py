"""Команда сбрасывает шаг и проходит дальше к своему обработчику (handlers/cmd_reset). Запуск: python tests/test_cmd_reset.py"""
import asyncio
import contextvars
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from aiogram import Bot, Dispatcher, types  # noqa: E402
from aiogram.contrib.fsm_storage.memory import MemoryStorage  # noqa: E402
from handlers.cmd_reset import register_cmd_reset  # noqa: E402

GOT = []


async def main():
    bot = Bot('1:x', validate_token=False)
    dp = Dispatcher(bot, storage=MemoryStorage())
    bot._me = types.User(id=1, is_bot=True, first_name='b', username='armada_bot')
    Bot.set_current(bot)
    Dispatcher.set_current(dp)
    register_cmd_reset(dp)

    async def addr(m):
        GOT.append('addr')

    async def admin(m):
        GOT.append('admin')
    dp.register_message_handler(addr, state='pk_addr')
    dp.register_message_handler(admin, commands=['admin'], state='*')
    await dp.storage.set_state(chat=5, user=5, state='pk_addr')

    def msg(text, n):
        m = {'message_id': n, 'date': 0, 'text': text, 'chat': {'id': 5, 'type': 'private'},
             'from': {'id': 5, 'is_bot': False, 'first_name': 'x'}}
        if text.startswith('/'):
            m['entities'] = [{'type': 'bot_command', 'offset': 0, 'length': len(text)}]
        return types.Update(**{'update_id': n, 'message': m})
    # как на сервере: каждое сообщение — своя задача со своим контекстом (aiogram кэширует шаг в контексте)
    await asyncio.create_task(dp.process_update(msg('/admin', 1)), context=contextvars.Context())
    assert GOT == ['admin'], GOT
    assert await dp.storage.get_state(chat=5, user=5) is None
    await dp.storage.set_state(chat=5, user=5, state='pk_addr')
    await asyncio.create_task(dp.process_update(msg('mail@x.ru', 2)), context=contextvars.Context())
    assert GOT == ['admin', 'addr'], GOT
    await (await bot.get_session()).close()
asyncio.run(main())
print('OK')
