"""1.12: админ на шаге, который ждёт текст («Укажите заказчика»), прислал фото карточки — бот не молчит, разбирает
фото как новый документ. Запуск: python tests/test_file_fallback.py"""
import asyncio
import contextvars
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
import gspread  # noqa: E402
gspread.service_account = lambda **kw: types.SimpleNamespace(open_by_url=lambda u: None)
from utils import zayavka_store as store, bank_store, bot_settings  # noqa: E402
store.BASE = tempfile.mkdtemp(); bank_store.BASE = tempfile.mkdtemp()
bot_settings.PATH = os.path.join(tempfile.mkdtemp(), 's.json')
import bot as app  # noqa: E402
from aiogram import Bot, Dispatcher, types as t  # noqa: E402
from aiogram.contrib.fsm_storage.memory import MemoryStorage  # noqa: E402
from handlers.admin import zayavka  # noqa: E402

CALLS = []


async def fake_got(message, state, db):
    CALLS.append(await state.get_state())


zayavka.got = fake_got


SENT = []


async def fake_request(method, data=None, files=None, **kw):
    SENT.append((method, (data or {}).get('text')))
    if method == 'getMe':
        return {'id': 99, 'is_bot': True, 'first_name': 'bot', 'username': 'armada_bot'}
    return {'message_id': 1, 'date': 0, 'chat': {'id': 1, 'type': 'private'}, 'text': 'x'} if method.startswith('send') else True


async def main():
    b = Bot(token=cfg.bot_api); b.request = fake_request
    dp = Dispatcher(b, storage=MemoryStorage()); Bot.set_current(b); Dispatcher.set_current(dp)

    class SF:
        async def __aenter__(self): return None
        async def __aexit__(self, *a): return False
        async def close(self): pass
    b['session_factory'] = lambda: SF()
    app.register_all_handlers(dp); app.register_all_middlewares(dp)
    await dp.current_state(chat=1, user=1).set_state('wait_customer')  # шаг «Укажите заказчика» ждёт текст
    frm = {'id': 1, 'is_bot': False, 'first_name': 'Е'}
    photo = [{'file_id': 'f', 'file_unique_id': 'u', 'width': 10, 'height': 10}]
    u = t.Update(**{'update_id': 1, 'message': {'message_id': 5, 'date': 0, 'chat': {'id': 1, 'type': 'private'},
                                                 'from': frm, 'photo': photo}})

    async def run():
        Bot.set_current(b); Dispatcher.set_current(dp)
        await dp.process_update(u)
    await asyncio.get_running_loop().create_task(run(), context=contextvars.Context())
    assert CALLS == ['wait_customer'], CALLS
    # 1.12: токен без /pochta_token — бот удаляет сообщение и отвечает, а не молчит
    from utils import pochta_token as pt
    pt.PATH = os.path.join(tempfile.mkdtemp(), 't.json'); pt.probe = lambda tok: 'GET barcodeList (ApiKey)'
    await dp.current_state(chat=1, user=1).reset_state()
    SENT.clear()
    for n, txt in ((2, 'eyJhbGciOiJSUzUxMiJ9.eyJpc3MiOiJodHRwczovL3Bhc3M.abcDEF123_-xyz456'),
                   (3, 'c8D2dQelDF33_BQB7DztydfKc6jP7pM2'), (4, 'просто текст')):
        u2 = t.Update(**{'update_id': n, 'message': {'message_id': 6, 'date': 0, 'chat': {'id': 1, 'type': 'private'},
                                                      'from': frm, 'text': txt}})

        async def run2():
            Bot.set_current(b); Dispatcher.set_current(dp)
            await dp.process_update(u2)
        await asyncio.get_running_loop().create_task(run2(), context=contextvars.Context())
    methods = [m for m, _ in SENT]
    texts = [x for _, x in SENT if x]
    assert methods.count('deleteMessage') == 2 and pt.load()['token'].startswith('eyJ'), SENT
    assert any('токен трекинга' in x for x in texts) and any('/pochta_otpravka' in x for x in texts), texts
    assert len([x for x in texts if 'токен' in x]) == 2  # на «просто текст» не отвечаем про токен
    print('OK')


asyncio.run(main())
