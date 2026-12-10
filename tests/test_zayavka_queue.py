"""Очередь заявок: второй заказ ждёт закрытия первого; похожая заявка — «заменить / второй заказ»;
маршрут, заказчик и ставка из заявки (Евгений 24.11). Запуск: python tests/test_zayavka_queue.py"""
import asyncio
import contextvars
import datetime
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
from utils import zayavka_store as store
store.BASE = tempfile.mkdtemp()

import bot as app
from aiogram import Bot, Dispatcher, types as t
from aiogram.contrib.fsm_storage.memory import MemoryStorage
import handlers.admin.zayavka as zv
from utils import zayavka_queue as zq

SENT, MID = [], [100]
D = (datetime.date.today() + datetime.timedelta(days=1)).strftime('%d.%m.%Y')
D2 = (datetime.date.today() + datetime.timedelta(days=2)).strftime('%d.%m.%Y')


def zayavka(n, date, load, at='10:00'):
    return '\n'.join([f'ДОГОВОР-ЗАЯВКА №{n}', 'Заказчик: ООО Ромашка ИНН 7801234567',
                      f'Дата и время подачи под погрузку: {date} к {at}', f'Адрес места погрузки: {load}',
                      'Адрес места выгрузки: г.СПб, Московский пр., д.65', 'Ставка за перевозку: 12 000 руб. без НДС'])


async def fake_request(method, data=None, files=None, **kw):
    data = data or {}
    SENT.append((method, data.get('chat_id'), data.get('text'), data.get('message_id')))
    MID[0] += 1
    msg = {'message_id': MID[0], 'date': 0, 'chat': {'id': 1, 'type': 'private'}, 'text': 'x'}
    return msg if method.startswith('send') else True


def upd(uid, cb=None, text=None):
    frm = {'id': 1, 'is_bot': False, 'first_name': 'Евгений'}
    msg = {'message_id': 5, 'date': 0, 'chat': {'id': 1, 'type': 'private'}, 'from': frm, 'text': text or 'x'}
    if cb:
        return t.Update(**{'update_id': uid, 'callback_query': {'id': str(uid), 'from': frm, 'chat_instance': '1',
                                                                 'data': cb, 'message': msg}})
    return t.Update(**{'update_id': uid, 'message': msg})


def texts(since, chat=None):
    return [x[2] for x in SENT[since:] if x[0] == 'sendMessage' and (chat is None or x[1] == chat)]


async def main():
    b = Bot(token=cfg.bot_api); b.request = fake_request
    dp = Dispatcher(b, storage=MemoryStorage()); Bot.set_current(b); Dispatcher.set_current(dp)

    class SF:
        async def __aenter__(self): return None
        async def __aexit__(self, *a): return False
        async def close(self): pass
    b['session_factory'] = lambda: SF()

    async def get_users(db): return [types.SimpleNamespace(user_id=555, username='Наволоцкий Е.Н.')]
    zv.get_users = get_users
    app.register_all_handlers(dp); app.register_all_middlewares(dp)
    n = iter(range(1, 999))

    async def step(u):
        async def run():
            Bot.set_current(b); Dispatcher.set_current(dp)
            await dp.process_update(u)
        await asyncio.get_running_loop().create_task(run(), context=contextvars.Context())

    async def send(text, *buttons):
        await step(upd(next(n), 'zv_new')); await step(upd(next(n), text=text)); await step(upd(next(n), 'zv_r_555'))
        mark = len(SENT)
        for cb in buttons:
            await step(upd(next(n), cb))
        return mark

    # 1. первая заявка — полностью
    mark = await send(zayavka(1, D, 'г.СПб, ул. Салова, д.27'), 'zv_send')
    assert any('Салова' in x for x in texts(mark, 555)) and 'Отправлено' in texts(mark, 1)[-1], SENT[mark:]
    a = sorted(os.listdir(store.BASE))[-1]
    # 2. вторая (другая) — в очередь, водителю короткая строка
    mark = await send(zayavka(2, D2, 'г.СПб, Парголово, ул. Ломоносова 1'), 'zv_send')
    assert [x for x in texts(mark, 555)] and texts(mark, 555)[0].startswith('📥 Следующий заказ'), SENT[mark:]
    assert 'в очереди' in texts(mark, 1)[-1], texts(mark, 1)
    b2 = sorted(os.listdir(store.BASE))[-1]
    # 3. похожая на первую (та же дата и загрузка, другой файл) — вопрос; «второй заказ» — тоже в очередь
    mark = await send(zayavka(3, D, 'г.СПб, ул. Салова, д.27'), 'zv_send')
    assert 'Похоже, эту заявку уже отправляли' in texts(mark, 1)[-1], texts(mark, 1)
    await step(upd(next(n), 'zv_send_two'))
    assert 'в очереди' in texts(mark, 1)[-1] and store.load(a).get('sent') and not store.load(a).get('replaced_by')
    c = sorted(os.listdir(store.BASE))[-1]
    # 3б. «🚛 Выехал»: водителю — заказ, на который едет (заявка A), админу — куда
    mark = len(SENT)
    st = dp.current_state(chat=555, user=555)
    from handlers.user.zayavka_link import departed_info
    order, tail = departed_info(555)
    assert order.startswith('🚛 Едем на загрузку') and 'Салова' in order and 'Московский' not in order, order  # 1.12: выгрузка — при «Загрузился»
    assert 'Салова' in tail and store.load(a).get('accepted_at'), tail
    assert departed_info(999) == ('', '')
    # 4. «На загрузке»: маршрут из заявки A; заказ 10 связан, заказчик и ставка в таблицу
    from handlers.user import zayavka_link
    zid, route = zayavka_link.current_for(555)
    assert zid == a and route == 'г.СПб, ул. Салова, д.27 → г.СПб, Московский пр., д.65', (zid, route)
    wrote = []
    import gs.order_write as ow
    ow.write_from_zayavka = lambda *x: wrote.append(x)
    await zayavka_link.link_order(a, 10)
    assert wrote == [(10, 'ООО Ромашка', 12000, 'без НДС')], wrote
    from handlers.admin.order_zayavka import hint_customer, hint_price
    assert 'Ромашка' in hint_customer(10).inline_keyboard[0][0].text and '12 000 без НДС' in hint_price(10).inline_keyboard[0][0].text
    assert hint_customer(11) is None
    # 25.11: после заказчика — «Ставка из заявки: 12 000 ₽ без НДС [✅ Верно] [✏️ Изменить]»
    from handlers.admin.order_zayavka import pay_prompt
    got = []
    class M:
        async def answer(self, text, reply_markup=None): got.append((text, reply_markup))
    st = dp.current_state(chat=1, user=1)
    await st.update_data(id='10')
    await pay_prompt(M(), st, 'Заказчик: ООО Ромашка\n')
    assert 'Ставим сумму из заявки (12 000 ₽ без НДС) или другую?' in got[-1][0], got
    rows = got[-1][1].inline_keyboard
    assert [r[0].callback_data for r in rows] == ['zvp_ok_10', 'zvp_edit_10'] and 'Из заявки' in rows[0][0].text, rows
    await st.update_data(id='11')
    await pay_prompt(M(), st)
    assert got[-1][0] == 'Выберите вариант оплаты', got[-1]
    # 5. заказ 10 закрыт → A выполнена → водителю следующая (B, по очереди), строка «📥» удалена
    from handlers.user.zayavka_next import order_closed
    mark = len(SENT)
    await order_closed(b, 555, 10)
    # 25.11: следующей идёт заявка с более ранней загрузкой (C на завтра), а не первая по отправке (B на послезавтра)
    assert store.load(a).get('done') and store.load(c).get('sent') and not store.load(b2).get('sent'), store.load(c)
    to_driver = [t for t in texts(mark, 555) if not t.startswith('🏁 Окончание работы')]  # 7.12: время окончания
    assert to_driver[0].startswith('📋 Следующий заказ') and 'Салова' in to_driver[0], to_driver
    assert ('deleteMessage', 555) in [(x[0], x[1]) for x in SENT[mark:]], SENT[mark:]
    assert 'отправлена следующая' in texts(mark, 1)[-1]
    # 5б. 25.11: «📋 Следующий заказ» — после закрытия, если следующая уже у водителя; кнопка в меню показывает заявку
    from handlers.user.zayavka_next import next_line
    assert next_line(store.load(c)).startswith('📋 Следующий заказ') and 'Салова' in next_line(store.load(c))
    store.save(c, track_id=20)
    mark = len(SENT)
    await order_closed(b, 555, 20)  # C выполнена; дальше B в очереди — уходит целиком
    assert store.load(b2).get('sent'), store.load(b2)
    store.save(b2, sent_at=datetime.datetime.now().strftime('%Y-%m-%d %H:%M'))
    os.makedirs(store.path('20000101-000000-009'), exist_ok=True)
    store.save('20000101-000000-009', sent=True, rider_id=555, message_id=1, chat_id=555, track_id=21,
               sent_at=datetime.datetime.now().strftime('%Y-%m-%d %H:%M'), fields={'date': D, 'load': 'Z', 'unload': 'W'})
    mark = len(SENT)
    await order_closed(b, 555, 21)  # 009 выполнена, B уже у водителя — короткое напоминание
    assert any(x.startswith('📋 Следующий заказ') and 'Парголово' in x for x in texts(mark, 555)), texts(mark, 555)
    # 6. «заменить прежнюю»: похожая на B заменяет B, у водителя B удаляется
    mark = await send(zayavka(4, D2, 'г.СПб, Парголово, ул. Ломоносова 1'), 'zv_send', 'zv_send_rep')
    assert store.load(b2).get('replaced_by') and 'прежняя удалена' in texts(mark, 1)[-1], texts(mark, 1)
    # 6б. 25.11: заявка на 09:15 пришла после заявки на 14:00 (тот же день) — 09:15 первой, 14:00 — в очередь
    async def get_users2(db): return [types.SimpleNamespace(user_id=556, username='Второй')]
    zv.get_users = get_users2
    async def send2(text):
        await step(upd(next(n), 'zv_new')); await step(upd(next(n), text=text)); await step(upd(next(n), 'zv_r_556'))
        mark = len(SENT); await step(upd(next(n), 'zv_send')); return mark
    await send2(zayavka(5, D, 'Парголово, Подгорная 61', '14:00'))
    late = sorted(os.listdir(store.BASE))[-1]
    mark = await send2(zayavka(6, D, 'Волго-Донской пр., д.1', '09:15'))
    early = sorted(os.listdir(store.BASE))[-1]
    assert store.load(early).get('sent') and store.load(late).get('queued') and not store.load(late).get('sent')
    d556 = [x for x in SENT[mark:] if x[1] == 556]
    assert [x[0] for x in d556] == ['sendMessage', 'deleteMessage', 'sendMessage'], d556
    assert 'Волго-Донской' in d556[0][2] and d556[2][2].startswith('📥 Следующий заказ'), d556
    assert 'отодвинута в очередь' in texts(mark, 1)[-1], texts(mark, 1)
    assert zq.current(556, datetime.datetime.now())[0] == early
    # 25.11: «✏️ Дописать водителю» — сообщение у водителя правится на месте + короткое уведомление
    sent_z = next(z for z in sorted(os.listdir(store.BASE)) if store.load(z).get('sent') and not store.load(z).get('replaced_by')
                  and not store.load(z).get('done') and store.load(z).get('rider_id') == 555)
    mark = len(SENT)
    await step(upd(next(n), 'zv_open'))
    assert texts(mark, 1)[-1] == 'В какую заявку дописать?', texts(mark, 1)
    await step(upd(next(n), f'zvm_{sent_z}'))
    await step(upd(next(n), text='Получение по номеру счёта ВАТВ-38072'))
    got = [(x[0], x[1]) for x in SENT[mark:]]
    assert ('editMessageText', 555) in got, got
    assert any(x.startswith('📝 В заявку') and 'ВАТВ-38072' in x for x in texts(mark, 555)), texts(mark, 555)
    assert 'Получение по номеру счёта ВАТВ-38072' in store.load(sent_z)['extra'] and 'Дописано' in texts(mark, 1)[-1]
    # 7. заказ без связи с заявкой (начат до обновления): выполнена сегодняшняя открытая, завтрашняя — нет
    today = datetime.date.today().strftime('%d.%m.%Y')
    for z in ('20990101-000000-001', '20990101-000000-002'):
        os.makedirs(store.path(z), exist_ok=True)
    store.save('20990101-000000-001', sent=True, sent_at=datetime.datetime.now().strftime('%Y-%m-%d %H:%M'),
               rider_id=777, fields={'date': today, 'load': 'X', 'unload': 'Y'}, message_id=1, chat_id=777)
    store.save('20990101-000000-002', sent=True, sent_at=datetime.datetime.now().strftime('%Y-%m-%d %H:%M'),
               rider_id=888, fields={'date': D, 'load': 'X', 'unload': 'Y'}, message_id=1, chat_id=888)
    await order_closed(b, 777, 99); await order_closed(b, 888, 98)
    assert store.load('20990101-000000-001').get('done') and not store.load('20990101-000000-002').get('done')
    print('OK')


asyncio.run(main())
