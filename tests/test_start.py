"""Запуск бота без Telegram, Google и базы: регистрация всех обработчиков и задач, нажатие «📅 Дни выплаты ЗП».
Нужен настоящий aiogram 2.25 (pip install aiogram==2.25.1 SQLAlchemy==1.4.53 APScheduler==3.10.4 gspread==5.7.2 PyDrive).
Запуск: python tests/test_start.py"""
import asyncio
import os
import sys
import tempfile
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT); os.chdir(ROOT)
cfg = types.ModuleType('config')
cfg.__dict__.update(DATABASE_URL='postgresql+asyncpg://u:p@localhost/x', GS_macros='', GS_table='', admin=[1],
                    bot_api='123:ABC', employees=[], host='', name='', password='', port='', token='', user='')
sys.modules['config'] = cfg
import gspread
gspread.service_account = lambda **kw: types.SimpleNamespace(open_by_url=lambda u: None)
from utils import bot_settings
bot_settings.PATH = os.path.join(tempfile.mkdtemp(), 'bot_settings.json')

import bot as app
from aiogram import Bot, Dispatcher, types as t
from aiogram.contrib.fsm_storage.memory import MemoryStorage

SENT = []


async def fake_request(method, data=None, files=None, **kw):
    SENT.append((method, (data or {}).get('text')))
    return {'message_id': 1, 'date': 0, 'chat': {'id': 1, 'type': 'private'}, 'text': 'x'} if method == 'sendMessage' else True


def upd(uid, cb=None, text=None):
    frm = {'id': 1, 'is_bot': False, 'first_name': 'Евгений'}
    msg = {'message_id': 5, 'date': 0, 'chat': {'id': 1, 'type': 'private'}, 'from': frm, 'text': text or 'x'}
    if cb:
        return t.Update(**{'update_id': uid, 'callback_query': {'id': str(uid), 'from': frm, 'chat_instance': '1',
                                                                 'data': cb, 'message': msg}})
    return t.Update(**{'update_id': uid, 'message': msg})


async def main():
    b = Bot(token=cfg.bot_api)
    b.request = fake_request
    dp = Dispatcher(b, storage=MemoryStorage())
    Bot.set_current(b); Dispatcher.set_current(dp)

    class SF:
        async def __aenter__(self): return None
        async def __aexit__(self, *a): return False
        async def close(self): pass
    b['session_factory'] = lambda: SF()
    app.register_all_handlers(dp)
    app.register_all_middlewares(dp)
    jobs = app.add_jobs(b, b['session_factory'])
    assert any(j.name == 'salary_reminder_job' for j in jobs.get_jobs())
    for i, (cb, text) in enumerate([('pset_menu', None), ('pset_before_2', None), ('pset_days', None),
                                    (None, '7 и 22'), ('adm_more', None)]):
        await dp.process_update(upd(i + 1, cb, text))
    texts = [x for m, x in SENT if m == 'sendMessage']
    for x in texts:
        print('—', x)
    assert texts[0].startswith('📅 Дни выплаты ЗП: 10 и 25')
    assert 'за 2 дня' in texts[1] and 'Введите два дня' in texts[2] and '7 и 22 числа' in texts[3]
    assert bot_settings.load() == {'pay_days': [7, 22], 'remind_before': 2}
    # 24.11: ЕТО — вопрос про масло на доливку, у каждой кнопки свой ответ, 3,5 л пишется как 3.5
    from keyboard.key_user import oil_menu
    datas = [b.callback_data for row in oil_menu().inline_keyboard for b in row]
    assert len(datas) == len(set(datas)) == 9, datas
    st = dp.current_state(chat=1, user=1)
    await dp.process_update(upd(20, 'oil_3.5'))
    assert (await st.get_data())['oil'] == '3.5'
    await dp.process_update(upd(21, 'oil_no'))
    assert (await st.get_data())['oil'] == 'Масла на доливку нет'
    # 24.11: закрытие смены с заправкой — сначала цена литра, потом литры
    mark = len(SENT)
    import contextvars

    async def step(u):  # как в боте: каждое обновление — своя задача (aiogram кэширует состояние в contextvar)
        async def run():
            Bot.set_current(b); Dispatcher.set_current(dp)
            await dp.process_update(u)
        await asyncio.get_running_loop().create_task(run(), context=contextvars.Context())
    await step(upd(30, 'sfuel_yes'))
    await step(upd(31, text='дорого'))
    await step(upd(32, text='62,5'))
    asked = [x for m, x in SENT[mark:] if m == 'sendMessage']
    assert asked[-3:] == ['Напишите стоимость литра топлива', 'Напишите цену за литр числом, например 62,5',
                          'Сколько литров заправили?'], asked
    assert (await st.get_data())['fuel_price'] == '62,5' and await st.get_state() == 'wait_shift_liters'
    # 25.11: закрытие заказа, «Заправляли? — Нет»: ответ на кнопке, «⏳ …», и одометр — даже если таблица не ответила
    import handlers.user.close_order as co
    def boom(*a): raise RuntimeError('таблица не ответила')
    co.write_old_price_oil = boom
    mark = len(SENT)
    await step(upd(40, 'no_12'))
    got = [(m, x) for m, x in SENT[mark:] if m not in ('answerCallbackQuery', 'sendChatAction')]  # 7.12: «часики» — фоном
    assert ('editMessageText', 'Заправляли машину? — Нет') in got, got
    assert any(x and x.startswith('⏳ Без заправки') for m, x in got), got
    assert got[-1] == ('sendMessage', 'Введите показания одометра на выгрузке'), got
    assert await st.get_state() == 'wait_odometr'
    # 24.11: «Админ-панель» и «Режим водителя» — в меню Telegram у админов, кнопки «Режим водителя» в панели нет
    from handlers.user.menu_commands import setup_commands
    from keyboard.key_admin import admin_menu
    mark = len(SENT)
    await setup_commands(b, [1])
    assert [m for m, x in SENT[mark:]] == ['setMyCommands', 'setMyCommands'], SENT[mark:]
    assert 'driver_mode' not in [x.callback_data for row in admin_menu().inline_keyboard for x in row]
    assert any('cmd_driver' in h.handler.__name__ for h in dp.message_handlers.handlers)
    print('OK')


asyncio.run(main())
