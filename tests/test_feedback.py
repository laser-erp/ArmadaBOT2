"""7.12: повторное нажатие той же кнопки, пока первое выполняется, — не выполняем; дольше 2 с — «⏳ Думаю…».
Запуск: python tests/test_feedback.py"""
import asyncio
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from aiogram import Bot, Dispatcher, types  # noqa: E402
from aiogram.contrib.fsm_storage.memory import MemoryStorage  # noqa: E402
from middlewares import feedback  # noqa: E402

SENT, RUNS = [], []
feedback.THINK_AFTER = 0.05


async def main():
    bot = Bot('1:x', validate_token=False)

    async def req(method, data=None, files=None, **kw):
        SENT.append((method, (data or {}).get('text', '')))
        return {'message_id': 9, 'date': 0, 'chat': {'id': 5, 'type': 'private'}} if method == 'sendMessage' else True
    bot.request = req
    dp = Dispatcher(bot, storage=MemoryStorage())
    Bot.set_current(bot)
    Dispatcher.set_current(dp)
    dp.setup_middleware(feedback.FeedbackMiddleware())

    async def slow(q):
        RUNS.append(q.data)
        await asyncio.sleep(0.2)
    dp.register_callback_query_handler(slow, lambda c: True)

    def cb(n):
        return types.Update(**{'update_id': n, 'callback_query': {
            'id': str(n), 'chat_instance': '1', 'data': 'money_cash', 'from': {'id': 5, 'is_bot': False, 'first_name': 'Е'},
            'message': {'message_id': 1, 'date': 0, 'chat': {'id': 5, 'type': 'private'}, 'text': 'x'}}})
    await asyncio.gather(dp.process_update(cb(1)), dp.process_update(cb(2)), dp.process_update(cb(3)))
    await asyncio.sleep(0.05)
    assert RUNS == ['money_cash'], RUNS
    assert ('sendMessage', '⏳ Думаю…') in SENT and any(m == 'deleteMessage' for m, _ in SENT), SENT
    await dp.process_update(cb(4))  # первое выполнено — снова можно
    assert RUNS == ['money_cash', 'money_cash']
    await (await bot.get_session()).close()
asyncio.run(main())
print('OK')
