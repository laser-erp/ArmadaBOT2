"""📷 Паспорт и прописка водителя для пакета «Данные перевозчика».

Админ выбирает существующего водителя в «👥 Водители и машины» → «✏️ Изменить водителя» и присылает
фото/скан/PDF паспорта и прописки. Файлы лежат в files/drivers/<user_id>/; пути — в bank_store
'driver_docs' (там же ВУ/СНИЛС для путевого листа). pack_store автоматически добавляет эти файлы
в каждое письмо «Данные перевозчика» по выбранному водителю.
"""
import os

from aiogram import Dispatcher
from aiogram.dispatcher import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton, Message
from sqlalchemy.ext.asyncio import AsyncSession

import config
from utils import bank_store
from utils.db_query import get_users

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DIR = os.path.join(ROOT, 'files', 'drivers')
KINDS = {'passport': 'Паспорт', 'propiska': 'Прописка'}


def _btn(text, data):
    return InlineKeyboardButton(text=text, callback_data=data)


def _rec(name):
    return (bank_store.load('driver_docs') or {}).get(name) or {}


def _menu(name, uid):
    rec = _rec(name)
    m = InlineKeyboardMarkup(row_width=2)
    for key, label in KINDS.items():
        mark = '✅' if rec.get(key) and os.path.exists(rec[key]) else '—'
        m.add(_btn(f'📎 {label}: {mark}', f'drv_f_ask_{key}'))
    if any(rec.get(k) for k in KINDS):
        m.add(_btn('🗑 Убрать паспорт/прописку', 'drv_f_clear'))
    m.add(_btn('🔙 К списку водителей', 'drv_f_start'))
    return m, rec


async def _show(message, state, name, uid):
    m, rec = _menu(name, uid)
    lines = [f'✏️ Водитель: {name}', '', 'Документы для «Данных перевозчика»:']
    for key, label in KINDS.items():
        v = rec.get(key)
        lines.append(f'• {label}: {"загружен" if v and os.path.exists(v) else "не загружен"}')
    await message.answer('\n'.join(lines) + '\n\nВыберите, что загрузить:', reply_markup=m)


async def _riders(db):
    return await get_users(db)


async def start(query: CallbackQuery, state: FSMContext, db: AsyncSession):
    if query.from_user.id not in config.admin:
        return
    riders = await _riders(db)
    if not riders:
        await query.message.answer('Водителей в боте пока нет.')
        return
    m = InlineKeyboardMarkup(row_width=1)
    for r in riders:
        m.add(_btn(f'👤 {r.username}', f'drv_f_pick_{r.user_id}'))
    m.add(_btn('🔙 Назад', 'adm_people'))
    await state.finish()
    await query.message.answer('Выберите водителя, которому добавить паспорт и прописку:', reply_markup=m)


async def pick(query: CallbackQuery, state: FSMContext, db: AsyncSession):
    if query.from_user.id not in config.admin:
        return
    try:
        uid = int(query.data.rsplit('_', 1)[1])
    except ValueError:
        return
    rider = next((r for r in await _riders(db) if int(r.user_id) == uid), None)
    if not rider:
        await query.message.answer('Водитель не найден.')
        return
    await state.update_data(drv_uid=uid, drv_name=rider.username)
    await _show(query.message, state, rider.username, uid)


async def ask(query: CallbackQuery, state: FSMContext):
    if query.from_user.id not in config.admin:
        return
    key = query.data[len('drv_f_ask_'):]
    if key not in KINDS:
        return
    data = await state.get_data()
    if not data.get('drv_name') or not data.get('drv_uid'):
        await query.message.answer('Сначала выберите водителя: «Водители и машины» → «Изменить водителя».')
        return
    await state.set_state('drv_f_' + key)
    await query.message.answer(f'Пришлите {KINDS[key].lower()} водителя {data["drv_name"]} — фото, скан или PDF.')


async def got(message: Message, state: FSMContext):
    if message.from_user.id not in config.admin:
        return
    data = await state.get_data()
    kind = (await state.get_state() or '').replace('drv_f_', '')
    name, uid = data.get('drv_name'), data.get('drv_uid')
    if kind not in KINDS or not name or not uid:
        await message.answer('Сначала выберите водителя и документ: «Водители и машины» → «Изменить водителя».')
        return
    src = message.document or (message.photo[-1] if message.photo else None)
    if not src:
        await message.answer(f'Пришлите файл или фото — {KINDS[kind].lower()} водителя {name}.')
        return
    ext = '.jpg'
    if message.document:
        ext = os.path.splitext(os.path.basename((message.document.file_name or '').replace('\\', '/')))[1].lower()
        if not ext or len(ext) > 10 or not ext[1:].isalnum():
            ext = '.pdf'
    folder = os.path.join(DIR, str(uid))
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, kind + ext)
    try:
        await src.download(destination_file=path)
        if ext.lower() in ('.jpg', '.jpeg', '.png', '.webp', '.heic', '.heif'):
            from utils import pack_store
            path = pack_store.shrink(path)
        docs = bank_store.load('driver_docs') or {}
        rec = docs.get(name) or {}
        old = rec.get(kind)
        if old and os.path.exists(old) and os.path.abspath(old) != os.path.abspath(path):
            try:
                os.remove(old)
            except OSError:
                pass
        rec[kind] = path
        docs[name] = rec
        bank_store.save('driver_docs', docs)
    except Exception as e:
        import logging
        logging.exception('Документы водителя: не сохранили %s %s', name, kind)
        await message.answer(f'❌ Не сохранил: {str(e)[:200]}')
        return
    pushed = None
    try:
        from utils import armada_driver_write as adw
        from utils.busy import run
        field = {'passport': 'passportPhoto', 'propiska': 'passportRegPhoto'}.get(kind)
        data = adw.file_data_url(path) if field else ''
        if data:
            pushed = bool((await run(adw.save, name, **{field: data})).get('ok'))
    except Exception:
        import logging
        logging.exception('Документы водителя: не записали в Армаду %s %s', name, kind)
        pushed = False
    await state.set_state('drv_f_menu')
    note = '' if pushed is None else (' В карточке водителя в Армаде обновлено.' if pushed
                                     else ' В Армаду не записал — файл остался в боте.')
    await message.answer(f'✅ {KINDS[kind]} водителя {name} сохранён. Он автоматически уйдёт в «Данных перевозчика».{note}')
    await _show(message, state, name, uid)


async def clear(query: CallbackQuery, state: FSMContext):
    if query.from_user.id not in config.admin:
        return
    data = await state.get_data()
    name = data.get('drv_name')
    if not name:
        return
    docs = bank_store.load('driver_docs') or {}
    rec = docs.get(name) or {}
    for key in KINDS:
        p = rec.get(key)
        if p and os.path.exists(p):
            try:
                os.remove(p)
            except OSError:
                pass
        rec.pop(key, None)
    docs[name] = rec
    bank_store.save('driver_docs', docs)
    await query.message.answer('🗑 Паспорт и прописка убраны из бота. Фото в карточке водителя в Армаде не менял — правьте в /a или /v.')
    await _show(query.message, state, name, data.get('drv_uid'))


def register_driver_files(dp: Dispatcher):
    dp.register_callback_query_handler(start, lambda c: c.data == 'drv_f_start', state='*')
    dp.register_callback_query_handler(pick, lambda c: c.data.startswith('drv_f_pick_'), state='*')
    dp.register_callback_query_handler(ask, lambda c: c.data.startswith('drv_f_ask_'), state='*')
    dp.register_callback_query_handler(clear, lambda c: c.data == 'drv_f_clear', state='*')
    dp.register_message_handler(got, state=['drv_f_passport', 'drv_f_propiska'], content_types=['text', 'photo', 'document'])
