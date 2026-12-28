"""📁 Загрузка пакета «Данные перевозчика» по шагам (Евгений 26.11: «пускай спрашивает стороны по очереди»).
«📋 Загрузить всё по шагам»: договор → СТС лицевая → СТС оборот → ВУ лицевая → ВУ оборот → карточка (каждый шаг
можно пропустить). «➕ СТС» / «➕ ВУ» — две стороны по очереди (старые файлы этого вида заменяются)."""
import os

from aiogram import Dispatcher
from aiogram.dispatcher import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton, Message

import config
from utils import pack_armada, pack_store
from utils.busy import run

STS, VU = 'СТС', 'Водительское удостоверение'
ALL = [('Договор аренды ТС', 'договор аренды ТС (PDF, Word или фото)'), (STS, 'СТС — лицевую сторону'),
       (STS, 'СТС — оборотную сторону'), (VU, 'водительское удостоверение — лицевую сторону'),
       (VU, 'водительское удостоверение — оборотную сторону'), ('Карточка организации', 'карточку организации (Word)')]


def _btn(text, data):
    return InlineKeyboardButton(text=text, callback_data=data)


REQUIRED = [('Договор аренды ТС', 1), (STS, 2), (VU, 2), ('Карточка организации', 1)]


def missing(skip=()):
    """Шаги недостающего (Евгений 26.11: «не проверяет, что ещё не заполнено из пакета»)."""
    have = pack_armada.counts()
    out = []
    for label, need in REQUIRED:
        if label not in skip and have.get(label, 0) < need:
            out += steps_for(label)[have.get(label, 0):]
    return out


def status():
    have = pack_armada.counts()
    rows = []
    for label, need in REQUIRED:
        n = have.get(label, 0)
        rows.append(f'✅ {label}' if n >= need else
                    f'⬜ {label} — нет оборотной стороны' if n and need == 2 else f'⬜ {label} — нет')
    if have.get('Другое'):
        rows.append(f'✅ Другое — {have["Другое"]} файл(а)')
    return '\n'.join(rows)


def steps_for(label):
    return [s for s in ALL if s[0] == label] or [(label, f'«{label}» — фото или файл')]


async def menu(query: CallbackQuery):
    if query.from_user.id not in config.admin:
        return
    from handlers.admin.pack import _driver
    async with query.bot['session_factory']() as db:
        who = await _driver(db)
    have = pack_store.grouped()
    text = '📁 Пакет «Данные перевозчика»:\n' + status()
    m = InlineKeyboardMarkup(row_width=2)
    if missing():
        m.add(_btn('📋 Дозагрузить недостающее', 'pk_fill'))
    else:
        m.add(_btn('📤 Отправить пакет', 'pk_send'))
    m.add(*[_btn(f'➕ {x}', f'pk_add_{i}') for i, x in enumerate(pack_store.LABELS)])
    m.add(_btn(f'👤 Водитель в письме: {who or "не выбран"}', 'pk_drv'))
    if have:
        m.add(_btn('📋 Всё заново по шагам', 'pk_all'), _btn('🗑 Очистить всё', 'pk_clear'))
    await query.message.answer(text + '\n\nЧто загрузить?\nВУ и паспорт бот берёт из Армады (карточка водителя), если там загружены.', reply_markup=m)


async def pick_driver(query: CallbackQuery):
    """Чьё ВУ в пакете — фамилия пойдёт в письмо и в имя файла ВУ."""
    from utils.db_query import get_users
    async with query.bot['session_factory']() as db:
        riders = await get_users(db)
    m = InlineKeyboardMarkup(row_width=1)
    m.add(*[_btn(f'👤 {r.username}', f'pk_drv_{r.user_id}') for r in riders])
    await query.message.answer('Чьё водительское удостоверение в пакете?', reply_markup=m)


async def set_driver(query: CallbackQuery):
    from utils.db_query import get_users
    uid = int(query.data[len('pk_drv_'):])
    async with query.bot['session_factory']() as db:
        name = next((r.username for r in await get_users(db) if r.user_id == uid), '')
    pack_store.set_driver(name)
    await query.message.answer(f'✅ В письме водитель: {name}')


async def _ask(message, state):
    data = await state.get_data()
    steps, i = data.get('pk_steps', []), data.get('pk_i', 0)
    if i >= len(steps) and not data.get('pk_stop'):  # 26.11: сразу дальше — то, чего в пакете ещё нет
        rest = missing(data.get('pk_skip', []))
        if rest:
            await state.update_data(pk_steps=rest, pk_i=0)
            steps, i = rest, 0
    if i >= len(steps):
        await state.reset_state(with_data=False)
        await state.update_data(pk_stop=False, pk_skip=[])
        full = not missing()
        m = InlineKeyboardMarkup().add(_btn('📤 Отправить пакет', 'pk_send') if full else
                                       _btn('📋 Дозагрузить недостающее', 'pk_fill'))
        await message.answer(('✅ Пакет полный:\n' if full else '📁 Пакет:\n') + status(), reply_markup=m)
        return
    await state.set_state('pk_file')
    await message.answer(f'Пришлите {steps[i][1]}.',
                         reply_markup=InlineKeyboardMarkup().row(_btn('⏭ Пропустить', 'pk_skip'), _btn('✖️ Хватит', 'pk_stop')))


async def fill(query: CallbackQuery, state: FSMContext):
    await state.update_data(pk_steps=missing(), pk_i=0, pk_skip=[], pk_stop=False)
    await _ask(query.message, state)


async def all_steps(query: CallbackQuery, state: FSMContext):
    pack_store.clear()  # по шагам — пакет заново целиком
    await state.update_data(pk_steps=ALL, pk_i=0, pk_skip=[], pk_stop=False)
    await query.message.answer('Собираю пакет заново, по шагам.')
    await _ask(query.message, state)


async def add(query: CallbackQuery, state: FSMContext):
    label = pack_store.LABELS[int(query.data[len('pk_add_'):])]
    if label in (STS, VU):
        pack_store.drop(label)  # стороны — заново, по очереди
    await state.update_data(pk_steps=steps_for(label), pk_i=0, pk_skip=[], pk_stop=False)
    await _ask(query.message, state)


async def got_file(message: Message, state: FSMContext):
    data = await state.get_data()
    steps, i = data.get('pk_steps', []), data.get('pk_i', 0)
    if i >= len(steps):
        await state.reset_state(with_data=False)
        return
    if message.photo:
        item, ext = message.photo[-1], '.jpg'
    elif message.document:
        item, ext = message.document, os.path.splitext(message.document.file_name or '')[1].lower() or '.pdf'
    else:
        await message.answer('Пришлите фото или файл, или «⏭ Пропустить».')
        return
    path = pack_store.add(steps[i][0], ext)
    await item.download(destination_file=path)
    path = await run(pack_store.shrink, path)  # фото 5–6 МБ → ~0,5 МБ; HEIC (iPhone) → JPEG, если есть pillow-heif
    note = ''
    if steps[i][0] == VU:
        from utils import armada_driver_write as adw
        who = pack_armada.target()
        field = 'licensePhotoBack' if 'оборот' in steps[i][1] else 'licensePhotoFront'
        data = adw.file_data_url(path)
        if who and data:
            res = await run(adw.save, who, **{field: data})
            note = (' · В карточке водителя в Армаде обновлено.' if res.get('ok')
                    else ' · В Армаду не записал — файл остался в боте.')
        else:
            note = ' · В Армаду не записал: выберите водителя или загрузите фото в карточке.'
    await message.answer(f'📁 Принял: {steps[i][1]}.{note}')
    await state.update_data(pk_i=i + 1)
    await _ask(message, state)


async def skip(query: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    steps, i = data.get('pk_steps', []), data.get('pk_i', 0)
    label = steps[i][0] if i < len(steps) else ''
    await state.update_data(pk_i=i + 1, pk_skip=data.get('pk_skip', []) + [label])
    await _ask(query.message, state)


async def stop(query: CallbackQuery, state: FSMContext):
    await state.update_data(pk_i=99, pk_stop=True)
    await _ask(query.message, state)


async def clear(query: CallbackQuery):
    pack_store.clear()
    await query.message.answer('🗑 Пакет очищен.')


def register_pack_upload(dp: Dispatcher):
    dp.register_callback_query_handler(menu, lambda c: c.data == 'pk_menu', state='*')
    dp.register_callback_query_handler(all_steps, lambda c: c.data == 'pk_all', state='*')
    dp.register_callback_query_handler(fill, lambda c: c.data == 'pk_fill', state='*')
    dp.register_callback_query_handler(add, lambda c: c.data.startswith('pk_add_'), state='*')
    dp.register_message_handler(got_file, state='pk_file', content_types=['photo', 'document', 'text'])
    dp.register_callback_query_handler(skip, lambda c: c.data == 'pk_skip', state='*')
    dp.register_callback_query_handler(stop, lambda c: c.data == 'pk_stop', state='*')
    dp.register_callback_query_handler(clear, lambda c: c.data == 'pk_clear', state='*')
    dp.register_callback_query_handler(pick_driver, lambda c: c.data == 'pk_drv', state='*')
    dp.register_callback_query_handler(set_driver, lambda c: c.data.startswith('pk_drv_'), state='*')
