"""Кнопки банка в боте без сети: карточка заявки → «🧾 Счёт / акт» → «🧾 Счёт» → срок → PDF → почта.
Запуск: python tests/test_bank_bot.py"""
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
                    bot_api='123:ABC', employees=[], host='', name='', password='', port='', token='', user='',
                    TOCHKA_JWT='test.jwt')
sys.modules['config'] = cfg
import gspread
gspread.service_account = lambda **kw: types.SimpleNamespace(open_by_url=lambda u: None)
from utils import zayavka_store as store, bank_store, bot_settings, tochka
store.BASE = tempfile.mkdtemp(); bank_store.BASE = tempfile.mkdtemp()
bank_store._to_sheet = lambda *a: None  # без фоновой записи в таблицу (тест без сети)
from utils import pay_cal; pay_cal.push = lambda *a, **k: None  # 26.11: и без календаря
bank_store.refresh_client = lambda inn, name='': bank_store.client(inn)
bot_settings.PATH = os.path.join(tempfile.mkdtemp(), 's.json')
MAILS = []
tochka.account = lambda: ('A', 'C1')
tochka.create_bill = lambda *a: 'B-1'
tochka.create_act = lambda *a, **k: 'A-1'
tochka.pdf = lambda *a: b'%PDF test'
tochka.email = lambda kind, code, doc, address: MAILS.append((kind, doc, address))

import bot as app
from aiogram import Bot, Dispatcher, types as t
from aiogram.contrib.fsm_storage.memory import MemoryStorage

SENT = []


async def fake_request(method, data=None, files=None, **kw):
    SENT.append((method, (data or {}).get('text') or (data or {}).get('caption'), files))
    msg = {'message_id': 1, 'date': 0, 'chat': {'id': 1, 'type': 'private'}, 'text': 'x'}
    if method == 'getMe':  # 1.12: фильтр команд (/pin) спрашивает имя бота, если в тексте есть «@»
        return {'id': 99, 'is_bot': True, 'first_name': 'bot', 'username': 'armada_bot'}
    return msg if method.startswith('send') else True


def upd(uid, cb=None, text=None):
    frm = {'id': 1, 'is_bot': False, 'first_name': 'Е'}
    msg = {'message_id': 5, 'date': 0, 'chat': {'id': 1, 'type': 'private'}, 'from': frm, 'text': text or 'x'}
    if cb:
        return t.Update(**{'update_id': uid, 'callback_query': {'id': str(uid), 'from': frm, 'chat_instance': '1',
                                                                 'data': cb, 'message': msg}})
    return t.Update(**{'update_id': uid, 'message': msg})


async def main():
    b = Bot(token=cfg.bot_api); b.request = fake_request
    dp = Dispatcher(b, storage=MemoryStorage()); Bot.set_current(b); Dispatcher.set_current(dp)

    class SF:
        async def __aenter__(self): return None
        async def __aexit__(self, *a): return False
        async def close(self): pass
    b['session_factory'] = lambda: SF()
    app.register_all_handlers(dp); app.register_all_middlewares(dp)
    n = iter(range(1, 99))

    async def step(u):
        async def run():
            Bot.set_current(b); Dispatcher.set_current(dp)
            await dp.process_update(u)
        await asyncio.get_running_loop().create_task(run(), context=contextvars.Context())

    def texts(m): return [x[1] for x in SENT[m:] if x[0] == 'sendMessage']
    zid = store.new()
    store.save(zid, text='ДОГОВОР-ЗАЯВКА №7 от 24.11.2026', rider_name='Иванов',
               fields={'date': '25.11.2026', 'load': 'A', 'unload': 'B', 'customer': 'ООО Ромашка', 'inn': '',
                       'price': 12000, 'car': 'М1'})
    st = dp.current_state(chat=1, user=1)
    await st.update_data(zv=zid)
    m = len(SENT)
    await step(upd(next(n), 'bk_z'))
    assert texts(m)[-1].startswith('🧾 Документы: ООО Ромашка, 12 000 ₽ без НДС'), texts(m)
    await step(upd(next(n), f'bk_b_{zid}'))
    assert 'ИНН заказчика «ООО Ромашка»' in texts(m)[-1], texts(m)
    await step(upd(next(n), text='123'))
    assert 'ИНН — 10 цифр' in texts(m)[-1]
    await step(upd(next(n), text='7801234567'))
    # 25.11: реквизитов в заявке нет — бот просит вставить карточку предприятия
    assert 'не хватает — р/с и БИК, юр. адрес, КПП' in texts(m)[-1], texts(m)
    await step(upd(next(n), 'bkr_paste'))
    await step(upd(next(n), text='ООО Ромашка ИНН/КПП 7801234567/780101001\nЮридический адрес: 190000, СПб, Невский пр., д. 1\n'
                                 'р/с 40702810900000001234 в ПАО Сбербанк, БИК 044030653, к/с 30101810500000000653'))
    # 1.12: срок оплаты при счёте больше не спрашиваем (считается от получения документов, условие — из заявки)
    assert texts(m)[-2].startswith('Записал:') and texts(m)[-1] == 'Номер документа: 77', texts(m)
    await step(upd(next(n), 'bkn_77'))
    assert 'sendDocument' in [x[0] for x in SENT[m:]], SENT[m:]
    assert bank_store.doc(zid)['bill_no'] == '77'
    assert texts(m)[-1] == 'Ещё будете выставлять счета?', texts(m)  # 25.11: да — список, нет — админ-панель
    m2 = len(SENT)
    await step(upd(next(n), 'bk_home'))
    assert texts(m2)[-1] == 'Админ-панель', texts(m2)
    assert any('✅ Готово: счёт' in x and 'оплатить до' not in x for x in texts(m)), texts(m)  # 1.12: без срока
    assert bank_store.doc(zid)['bill'] == 'B-1' and bank_store.load('names')['ооо ромашка'] == '7801234567'
    req = bank_store.client('7801234567')['req']
    assert req['accountId'] == '40702810900000001234/044030653' and req['kpp'] == '780101001' and 'Невский' in req['legalAddress'], req
    # карточка предприятия файлом/текстом вне шага — реквизиты записываются, заявка не создаётся
    from handlers.admin.bank_card import try_card
    got = []
    class M:
        async def answer(self, t, **kw): got.append(t)
    card = ('КАРТОЧКА ПРЕДПРИЯТИЯ ООО «Вектор» ИНН 7814000000 КПП 781401001 Юридический адрес: 197000, СПб, ул. Савушкина, 1 '
            'Р/с 40702810000000000777 АО «Альфа-Банк» БИК 044030786 К/с 30101810600000000786')
    assert await try_card(M(), card, {}) and 'Карточка: ООО «Вектор» (ИНН 7814000000)' in got[-1], got
    assert bank_store.client('7814000000')['req']['accountId'] == '40702810000000000777/044030786'
    assert not await try_card(M(), card, {'load': 'Салова 27'})  # с адресами — это заявка
    m = len(SENT)
    await step(upd(next(n), f'bkm_{zid}'))
    assert texts(m)[-1].startswith('Что отправить'), texts(m)  # 9.12: сначала — что (Счёт / Акт / Документы водителя / Всё сразу)
    await step(upd(next(n), f'bkq_x_{zid}'))  # «Всё сразу»
    assert texts(m)[-1].startswith('Выбрано: Счёт'), texts(m)
    await step(upd(next(n), f'bkmto_o_{zid}'))
    assert 'Напишите почту ООО Ромашка' in texts(m)[-1]
    await step(upd(next(n), text='buh@romashka.ru'))
    assert MAILS == [('bill', 'B-1', 'buh@romashka.ru')] and '📧 Отправлено на buh@romashka.ru' in texts(m)[-1]
    # во второй раз срок предлагается «как в прошлый раз», почта не спрашивается
    m = len(SENT)
    await step(upd(next(n), f'bk_a_{zid}'))
    assert any('✅ Готово: акт' in x for x in texts(m)), texts(m)  # акт к счёту — тот же номер 77, без вопроса
    from utils import bank_docs
    assert bank_docs.suggest_number() == '78'
    await step(upd(next(n), f'bkm_{zid}'))
    await step(upd(next(n), f'bkq_x_{zid}'))  # 9.12: «Всё сразу», затем «✅ Отправить на …»
    await step(upd(next(n), f'bkmto_c_{zid}'))  # почта уже известна — «✅ Отправить на …»
    assert MAILS[-1] == ('act', 'A-1', 'buh@romashka.ru'), MAILS
    # 25.11: «➕ Выставить» — без повторов, без отменённых и нераспознанных; связанная с заказом — с номером
    def mk(**kw):
        z = store.new(); store.save(z, **kw); return z
    f = {'date': '25.11.2026', 'load': 'Волго-Донской 1', 'customer': 'ИП Лунев Алексей Владимирович'}
    linked = mk(fields=f, sent=True, track_id=12); mk(fields=f, sent=True); mk(fields=f)  # дубль и неотправленная
    mk(fields={'date': '25.11.2026', 'load': '', 'customer': 'ООО АТП-15'}, sent=True)  # не распознана
    from handlers.admin import bank_pick
    shown = []
    class Q:
        from_user = types.SimpleNamespace(id=1)
        class message:
            @staticmethod
            async def answer(text, reply_markup=None): shown.append(reply_markup)
    await bank_pick.pick(Q())
    rows = [r[0] for r in shown[-1].inline_keyboard]
    luneva = [r for r in rows if 'Лунев' in r.text]
    assert len(luneva) == 1 and '№12' in luneva[0].text and luneva[0].callback_data == f'bkz_{linked}', [r.text for r in rows]
    assert not any('АТП-15' in r.text for r in rows), [r.text for r in rows]
    m = len(SENT)
    await step(upd(next(n), 'bank_list'))
    assert 'ООО Ромашка: 12 000 ₽' in texts(m)[-1], texts(m)
    print('OK')


asyncio.run(main())
