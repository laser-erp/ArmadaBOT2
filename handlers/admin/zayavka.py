"""📄 Заявка: админ присылает заявку (файл, фото, текст) → бот читает поля → водитель → текст водителю без цены.

Евгений 24.11: водителю только текст — дата и время, загрузка и контакт, выгрузка и контакт + «📝 Примечание».
Заявки лежат в files/zayavki/ (utils/zayavka_store.py).
"""
import datetime
import logging
import os

from aiogram import Dispatcher
from aiogram.dispatcher import FSMContext
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from sqlalchemy.ext.asyncio import AsyncSession

import config
from handlers.admin.zayavka_chat import drop, forget, remember
from utils import zayavka_store as store
from utils import zayavka_points
from utils.busy import busy, run
from utils.db_query import get_users

NO_LIBS = 'Не смог прочитать заявку — на сервере ещё не установлены программы распознавания. Сообщите Claude.'


def _btn(text, data):
    return InlineKeyboardButton(text=text, callback_data=data)


def _rub(x):
    return f'{int(x):,}'.replace(',', ' ') if x else ''


def summary(meta):
    """Что бот понял из заявки — для админа (с ценой)."""
    f = meta.get('fields', {})
    rows = [f'📄 Заявка прочитана ({meta.get("how", "")})',
            f'Дата: {f.get("date") or "—"} {f.get("time") or ""}',
            f'Заказчик: {f.get("customer") or "—"}' + (f' (ИНН {f["inn"]})' if f.get('inn') else ''),
            f'Ставка: {_rub(f.get("price")) or "—"} {f.get("nds") or ""}',
            f'Машина: {f.get("car") or "—"}',
            *zayavka_points.route_rows(f),
            f'Контакт на загрузке: {f.get("load_contact") or "—"}',
            f'Контакт на выгрузке: {f.get("unload_contact") or "—"}',
            f'Груз: {f.get("cargo") or "—"}']
    if f.get('requirements'):
        rows.append(f'Требования: {f.get("requirements")}')
    from utils.zayavka_req import lack_line  # 30.11: чего не хватает о заказчике — видно сразу
    line = lack_line(f.get('inn'), f.get('customer'))
    doubt = ['⚠️ Проверьте — ' + d for d in f.get('doubt') or []]  # 1.12: правила и нейросеть прочитали по-разному
    return '\n'.join(rows + (['', line] if line else []) + (([''] + doubt) if doubt else []))


def driver_text(meta, preview=False):
    from utils.zayavka_driver import message
    return message(meta.get('fields', {}), meta.get('extra', []), preview)


def _tag(markup, zid):
    from middlewares.zv_tag import tag
    return tag(markup, zid)


def send_menu():
    from handlers.admin.zayavka_edit import SHORT  # ✏️ каждая строка правится (Евгений 24.11)
    markup = InlineKeyboardMarkup(row_width=2)
    markup.add(*[_btn(f'✏️ {title}', f'zv_e_{key}') for key, title in SHORT.items()])
    markup.row(_btn('📝 Примечание', 'zv_add'), _btn('✅ Отправить', 'zv_send'))
    markup.row(_btn('🧾 Счёт / акт', 'bk_z'), _btn('🚫 Отмена', 'zv_cancel'))  # 25.11: можно до рейса (предоплата)
    return markup


async def show_driver(message: Message, meta, state: FSMContext):
    """Новая карточка, старая — удаляется (в чате одна живая карточка)."""
    card = await message.answer(f'Водителю {meta.get("rider_name", "")} уйдёт (цены нет):\n\n{driver_text(meta, True)}',
                                reply_markup=_tag(send_menu(), (await state.get_data()).get('zv')))
    await forget(state, 'zv_card', message.bot, message.chat.id)
    await remember(state, 'zv_card', card)


async def start(query: CallbackQuery, state: FSMContext):
    if query.from_user.id not in config.admin:
        return
    await state.set_state('zv_wait')
    old = InlineKeyboardMarkup().add(_btn('🗂 Последние заявки (подписать, водитель)', 'zvl_list'))  # 3.12: из MAX — сюда
    await query.message.answer('Пришлите заявку: файл (PDF, Word, Excel), фото или скриншот, или текст сообщением.\n'
                               'Уже присланную (в том числе в MAX) — откройте из списка:', reply_markup=old)


async def got(message: Message, state: FSMContext, db: AsyncSession):
    explicit = await state.get_state() == 'zv_wait'  # 1.12: нажали «📄 Заявка» — это заявка, даже если не понял
    zid = store.new()
    if message.document:
        ext = os.path.splitext(message.document.file_name or '')[1].lower() or '.bin'
        src = store.path(zid, 'src' + ext)
        await message.document.download(destination_file=src)
    elif message.photo:
        src = store.path(zid, 'src.jpg')
        await message.photo[-1].download(destination_file=src)
    else:
        src = store.path(zid, 'src.txt')
        with open(src, 'w', encoding='utf-8') as f:
            f.write(message.text or '')
    from utils.zayavka_text import NotSupported
    from utils.zayavka_read import read
    async with busy(message, 'Читаю заявку… (фото — 5–15 секунд)'):
        try:
            text, how, fields = await run(read, src)
        except NotSupported as e:
            await message.answer(f'Такой файл ({e}) не читаю. Пришлите PDF, фото или скриншот.')
            return
        except Exception:
            logging.exception('Заявка: не прочитали %s', src)
            await message.answer(NO_LIBS)
            return
    from handlers.admin.post_check import try_receipt  # 26.11: чек Почты России → «Платёжный календарь»
    if not (fields.get('load') or fields.get('unload')) and await try_receipt(message, state, text, src):
        import shutil
        shutil.rmtree(store.path(zid), ignore_errors=True)
        return
    from handlers.admin.doc_intake import route  # 30.11: бот сам понимает, что прислали (СТС, ВУ, акт, карточка…)
    if explicit:
        from utils.doc_kind import kind
        if kind(text, fields)[0] in ('unknown', 'zayavka'):  # 1.12: «он не понял, что это заявка» — сами сказали
            await finish(message, state, db, zid, src, text, how, fields)
            return
    if await route(message, state, zid, src, text, how, fields):
        return
    await finish(message, state, db, zid, src, text, how, fields)


from handlers.admin.zayavka_finish import finish  # noqa: E402  (1.12: вынесено без изменений — файл > 200 строк)


async def ask_rider(message: Message, meta, db, zid=None):
    riders = await get_users(db)
    markup = InlineKeyboardMarkup(row_width=2)
    markup.add(*[_btn(f'👤 {r.username}', f'zv_r_{r.user_id}') for r in riders])
    markup.row(_btn('✏️ Заказчик', 'zv_e_customer'))  # 9.12: заказчика/ИНН — вписать (в тексте карточки на это ссылка)
    markup.row(_btn('✍️ Подписать заявку', 'zv_sign'), _btn('🚫 Отмена', 'zv_cancel'))  # 30.11
    markup.row(_btn('📎 К заказу', 'zv_link'))  # 11.12: заявка на 10 000 вместо прежней
    __import__('handlers.admin.post_addr').admin.post_addr.add(markup, meta.get('fields', {}).get('inn'))  # 1.12: ✉️ адрес
    __import__('handlers.admin.req_ask').admin.req_ask.add(markup, zid, meta.get('fields', {}).get('inn'), meta.get('fields', {}).get('customer'))  # 9.12: ✉️ реквизиты
    from handlers.admin import mail_add as _mail_add  # 14.12: ➕ почта заказчика (чтобы «Запросить реквизиты» работал)
    _mail_add.add(markup, meta.get('fields', {}).get('inn'))
    from handlers.admin import contract_send as _contract_send  # 14.12: 📄 отправить договор на согласование
    _contract_send.add(markup, meta.get('fields', {}).get('inn'))
    from middlewares.zv_tag import tag  # 1.12: старая карточка работает и после ЕТО/новых заявок
    await message.answer(summary(meta) + '\n\nКому отправить?', reply_markup=tag(markup, zid))


async def _meta(state):
    zid = (await state.get_data()).get('zv')
    return zid, (store.load(zid) if zid else {})


async def pick_rider(query: CallbackQuery, state: FSMContext, db: AsyncSession):
    zid, meta = await _meta(state)
    if not meta:
        await query.message.answer('Заявка устарела — пришлите её ещё раз (📄 Заявка).')
        return
    uid = int(query.data.split('_')[2])
    name = next((r.username for r in await get_users(db) if r.user_id == uid), str(uid))
    meta = store.save(zid, rider_id=uid, rider_name=name)
    await show_driver(query.message, meta, state)


async def ask_add(query: CallbackQuery, state: FSMContext):
    await state.set_state('zv_add')
    await forget(state, 'zv_q', query.message.bot, query.message.chat.id)
    q = await query.message.answer('Напишите примечание для водителя (одним сообщением). Можно несколько раз.',
                                   reply_markup=InlineKeyboardMarkup().add(_btn('↩️ Назад, не менять', 'zv_back')))
    await remember(state, 'zv_q', q)


async def add_text(message: Message, state: FSMContext):
    zid, meta = await _meta(state)
    await state.reset_state(with_data=False)
    meta = store.save(zid, extra=meta.get('extra', []) + [message.text.strip()])
    await drop(message)
    await forget(state, 'zv_q', message.bot, message.chat.id)
    await show_driver(message, meta, state)


def register_admin_zayavka(dp: Dispatcher):
    from handlers.admin.zayavka_send import send, cancel
    dp.register_callback_query_handler(start, lambda c: c.data == 'zv_new', state='*')
    dp.register_message_handler(got, state='zv_wait', content_types=['document', 'photo', 'text'])
    # Евгений 24.11: прислал фото заявки без кнопки «📄 Заявка» — бот молчал. Файл/фото от админа вне шага = заявка.
    dp.register_message_handler(got, lambda m: m.from_user.id in config.admin, state=None,
                                content_types=['document', 'photo'])
    dp.register_callback_query_handler(pick_rider, lambda c: c.data.startswith('zv_r_'), state='*')
    dp.register_callback_query_handler(ask_add, lambda c: c.data == 'zv_add', state='*')
    dp.register_message_handler(add_text, state='zv_add')
    dp.register_callback_query_handler(send, lambda c: c.data in ('zv_send', 'zv_send_rep', 'zv_send_two'), state='*')
    dp.register_callback_query_handler(cancel, lambda c: c.data == 'zv_cancel', state='*')
