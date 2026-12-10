"""«📄 Заявка» в боте без Telegram и сети: текст → водитель → дописать → отправить (только текст).
Нужен aiogram 2.25 (как tests/test_start.py). Запуск: python tests/test_zayavka_bot.py"""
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
from utils import zayavka_store as store
store.BASE = tempfile.mkdtemp()

import bot as app
from aiogram import Bot, Dispatcher, types as t
from aiogram.contrib.fsm_storage.memory import MemoryStorage
import handlers.admin.zayavka as zv

SENT = []
TEXT = ['ДОГОВОР-ЗАЯВКА №7 от 24.11.2026', 'Заказчик: ООО Ромашка ИНН 7801234567',
        'Дата и время подачи под погрузку: 26.11.2026 к 10:00', 'Адрес места погрузки: г.СПб, ул. Салова, д.27',
        'Контактное лицо на погрузке: Пётр +7 921 111-11-11', 'Адрес места выгрузки: г.СПб, Московский пр., д.65',
        'Контактное лицо: Иван +7 911 000-00-00, позвонить за час',
        'Ставка за перевозку: 12 000 руб. без НДС']


async def fake_request(method, data=None, files=None, **kw):
    SENT.append((method, (data or {}).get('chat_id'), (data or {}).get('text') or (data or {}).get('caption'), files))
    msg = {'message_id': 1, 'date': 0, 'chat': {'id': 1, 'type': 'private'}, 'text': 'x'}
    return [msg] if method == 'sendMediaGroup' else (msg if method.startswith('send') else True)


def upd(uid, cb=None, text=None, doc=False, who=1):
    frm = {'id': who, 'is_bot': False, 'first_name': 'Евгений'}
    msg = {'message_id': 5, 'date': 0, 'chat': {'id': 1, 'type': 'private'}, 'from': frm, 'text': text or 'x'}
    if doc:
        msg.pop('text'); msg['document'] = {'file_id': 'f', 'file_unique_id': 'f', 'file_name': 'z.txt'}
    if cb:
        return t.Update(**{'update_id': uid, 'callback_query': {'id': str(uid), 'from': frm, 'chat_instance': '1',
                                                                 'data': cb, 'message': msg}})
    return t.Update(**{'update_id': uid, 'message': msg})


def texts(since=0, chat=None):
    return [x[2] for x in SENT[since:] if x[0] == 'sendMessage' and x[2] and (chat is None or x[1] == chat)]


async def step(dp, update):
    """Как в боте: каждое обновление — своя задача (aiogram кэширует состояние в contextvar на время обновления)."""
    import contextvars
    async def run():
        Bot.set_current(dp.bot); Dispatcher.set_current(dp)
        await dp.process_update(update)
    await asyncio.get_running_loop().create_task(run(), context=contextvars.Context())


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
    n = iter(range(1, 100))
    await step(dp, upd(next(n), 'zv_new'))
    await step(dp, upd(next(n), text='\n'.join(TEXT)))
    card = texts()[-1]
    assert '12 000 без НДС' in card and 'ООО Ромашка' in card and 'Кому отправить' in card, card
    await step(dp, upd(next(n), 'zv_r_555'))
    drv = texts()[-1]
    assert 'Салова' in drv and '12 000' not in drv and 'Ставка' not in drv and 'Ромашка' not in drv, drv
    assert 'Контакт на загрузке: Пётр' in drv and 'Контакт на выгрузке: Иван' in drv, drv
    await step(dp, upd(next(n), 'zv_add'))
    await step(dp, upd(next(n), text='Взять перчатки'))
    assert 'Примечание:\n• Взять перчатки' in texts()[-1], texts()[-1]
    # ✏️ правка строк: контакт на выгрузке заменить, контакт на загрузке убрать
    await step(dp, upd(next(n), 'zv_e_unload_contact'))
    assert 'Сейчас: Иван' in texts()[-1], texts()[-1]
    mark = len(SENT)
    await step(dp, upd(next(n), text='Сергей +7 900 123-45-67'))
    # одна живая карточка: удалены ответ админа, вопрос «✏️ …» и старая карточка
    assert [x[0] for x in SENT[mark:]].count('deleteMessage') == 3, SENT[mark:]
    assert 'Контакт на выгрузке: Сергей +7 900 123-45-67' in texts()[-1], texts()[-1]
    await step(dp, upd(next(n), 'zv_e_load_contact'))
    await step(dp, upd(next(n), text='-'))
    assert 'Контакт на загрузке: — нет в заявке' in texts()[-1], texts()[-1]
    await step(dp, upd(next(n), 'zv_e_when'))
    await step(dp, upd(next(n), text='27.11 с 8 до 9'))
    assert 'Дата и время: 27.11 с 8 до 9' in texts()[-1], texts()[-1]
    await step(dp, upd(next(n), 'zv_add'))
    await step(dp, upd(next(n), text='лишнее'))
    await step(dp, upd(next(n), 'zv_e_notes'))
    await step(dp, upd(next(n), text='Взять перчатки'))
    assert texts()[-1].count('•') == 1, texts()[-1]
    # ↩️ выйти из правки без изменений: карточка снова, текст после — не правка
    await step(dp, upd(next(n), 'zv_e_load'))
    mark = len(SENT)
    await step(dp, upd(next(n), 'zv_back'))
    sent = [x[0] for x in SENT[mark:]]
    assert 'deleteMessage' in sent and 'sendMessage' not in sent, sent  # вопрос удалён, лишнего не шлём
    mark = len(SENT)
    await step(dp, upd(next(n), text='не должно попасть'))
    assert not any('не должно попасть' in x for x in texts(mark)), texts(mark)
    # 🚫 Отмена → ↩️ Вернуть заявку — без повторной загрузки, правки на месте
    mark = len(SENT)
    await step(dp, upd(next(n), 'zv_cancel'))
    assert 'отменена' in texts()[-1] and 'deleteMessage' in [x[0] for x in SENT[mark:]], SENT[mark:]
    zid = sorted(os.listdir(store.BASE))[-1]
    await step(dp, upd(next(n), f'zv_back_{zid}'))
    assert 'Сергей' in texts()[-1] and '27.11 с 8 до 9' in texts()[-1], texts()[-1]
    mark = len(SENT)
    await step(dp, upd(next(n), 'zv_send'))
    to_driver = [x for x in SENT[mark:] if x[1] == 555]
    assert [x[0] for x in to_driver] == ['sendMessage'], to_driver
    d = to_driver[0][2]
    assert 'Сергей' in d and 'Контакт на загрузке' not in d and '27.11 с 8 до 9' in d and 'Иван' not in d, d
    assert 'Отправлено водителю' in texts()[-1]
    print('Водителю:\n' + to_driver[0][2])

    # файл заявки без кнопки «📄 Заявка» (вне шага) — бот всё равно читает
    async def fake_download(self, destination_file=None, **kw):
        with open(destination_file, 'w', encoding='utf-8') as f:
            f.write('\n'.join(TEXT))
    t.Document.download = fake_download
    mark = len(SENT)
    await step(dp, upd(next(n), doc=True))
    assert any('Кому отправить' in x for x in texts(mark)), texts(mark)
    # 24.11: ту же заявку отправили ещё раз — у водителя прежняя удаляется, новая «🔄 Обновлённая»
    await step(dp, upd(next(n), 'zv_r_555'))
    mark = len(SENT)
    await step(dp, upd(next(n), 'zv_send'))
    new = [x for x in SENT[mark:] if x[1] == 555]
    assert [x[0] for x in new] == ['sendMessage', 'deleteMessage'], new
    assert new[0][2].startswith('🔄 Обновлённая заявка') and 'прежняя удалена' in texts()[-1], (new, texts()[-1])
    # третья отправка заменяет только вторую (первая уже заменена)
    await step(dp, upd(next(n), doc=True)); await step(dp, upd(next(n), 'zv_r_555'))
    mark = len(SENT)
    await step(dp, upd(next(n), 'zv_send'))
    assert [x[0] for x in SENT[mark:] if x[1] == 555] == ['sendMessage', 'deleteMessage'], SENT[mark:]
    # 24.11: «✅ Принял» — у заявки кнопка, админу «принял», кнопка убирается
    zid = sorted(os.listdir(store.BASE))[-1]
    assert store.load(zid).get('sent_at') and store.load(zid).get('message_id'), store.load(zid)
    mark = len(SENT)
    await step(dp, upd(next(n), f'zv_ok_{zid}', who=555))
    assert any('принял заявку' in x for x in texts(mark, chat=1)), SENT[mark:]
    assert 'editMessageReplyMarkup' in [x[0] for x in SENT[mark:]] and store.load(zid).get('accepted_at')
    mark = len(SENT)
    await step(dp, upd(next(n), f'zv_ok_{zid}', who=777))  # чужой водитель — ничего
    assert not texts(mark), SENT[mark:]
    # напоминание: не принял за 30 минут
    from handlers.user.zayavka_accept import remind_job
    old = sorted(os.listdir(store.BASE))[-2]
    store.save(old, replaced_by=None, sent_at='2026-01-01 10:00', fields={'date': '', 'time': ''})
    mark = len(SENT)
    await remind_job(b)
    got = [x for x in SENT[mark:] if x[0] == 'sendMessage']
    assert any(x[1] == 555 and 'Подтвердите заявку' in x[2] for x in got) and any('не подтвердил' in x[2] for x in got), got
    print('OK')


asyncio.run(main())
