"""/voditel — ВУ и СНИЛС водителя для путевого листа (приказ Минтранса № 390, п. 6).

28.12.2026 (правило 35): источник — карточка водителя в Армаде. Если данные там есть, бот показывает их и не
просит вводить заново; если пусто — админ присылает строку как раньше, бот пишет в карточку (PATCH), а старый
файл `bank_store 'driver_docs'` остаётся запасным вариантом. Фото ВУ/паспорта бот берёт из Армады в «Пакете».
"""
from aiogram import Dispatcher
from aiogram.dispatcher import FSMContext
from aiogram.types import Message

import config
from utils import bank_store, pack_store

ASK = ('🪪 Для путевого листа пришлите одной строкой через «;»:\nФИО как в боте; ВУ серия номер от дата; СНИЛС\n'
       'Например: Наволоцкий Е.Н.; 78 12 345678 от 01.02.2020; 123-456-789 00\n'
       'Если данные уже есть в Армаде (Сотрудники → карточка водителя) — бот покажет их и не попросит заново.\n'
       'Сообщение я удалю из чата.')


def parse(text):
    parts = [p.strip() for p in (text or '').split(';')]
    if len(parts) != 3 or not all(parts):
        return None
    return parts[0], {'vu': parts[1], 'snils': parts[2]}


async def _riders(message):
    try:
        from utils.db_query import get_users
        async with message.bot['session_factory']() as db:
            return [r.username for r in await get_users(db)]
    except Exception:
        return []


async def _target(message):
    """Водитель, для которого показываем/сохраняем: выбранный в пакете, иначе единственный в боте."""
    try:
        if pack_store.driver():
            return pack_store.driver()
    except Exception:
        pass
    names = await _riders(message)
    return names[0] if len(names) == 1 else ''


def _armada_list():
    try:
        from utils import armada_driver_pull as adp
        return adp.all_drivers()
    except Exception:
        return []


async def start(message: Message, state: FSMContext):
    from utils import armada_driver_pull as adp
    name = await _target(message)
    if name:
        docs = adp.driver_docs(name=name)
        from_ = docs.get('from') or {}
        need_vu, need_sn = from_.get('vu') != 'armada', from_.get('snils') != 'armada'
        lines = [f'🪪 Водитель: {name}']
        if not need_vu:
            lines.append(f'ВУ (Армада): {docs.get("vu")}')
        if not need_sn:
            lines.append(f'СНИЛС (Армада): {docs.get("snils")}')
        if not need_vu and not need_sn:
            lines.append('\nВсё уже есть в Армаде — вводить заново не нужно. '
                         'Изменить: Армада → Сотрудники → карточка водителя.')
            await state.finish()
            await message.answer('\n'.join(lines))
            return
        if need_vu and need_sn:
            ask = ASK
        elif need_vu:
            ask = 'Пришлите одной строкой ВУ: серия номер от дата. Например: 78 12 345678 от 01.02.2020'
        else:
            ask = 'Пришлите СНИЛС. Например: 123-456-789 00'
        await state.set_data({'drv_name': name, 'drv_need_vu': need_vu, 'drv_need_snils': need_sn})
        await state.set_state('drv_docs')
        await message.answer('\n'.join(lines) + '\n' + ask)
        return
    ds = _armada_list()
    if ds:
        lines = ['🪪 В Армаде (карточка водителя):']
        for d in ds:
            lines.append(f'• {d.get("name") or "—"}: ВУ {"есть" if d.get("vu") else "нет"}, '
                         f'СНИЛС {"есть" if d.get("snils") else "нет"}')
        await message.answer('\n'.join(lines))
    await state.set_data({'drv_name': '', 'drv_need_vu': True, 'drv_need_snils': True})
    await state.set_state('drv_docs')
    await message.answer(ASK)


async def got(message: Message, state: FSMContext):
    data = await state.get_data()
    name = str(data.get('drv_name') or '').strip()
    need_vu, need_sn = bool(data.get('drv_need_vu', True)), bool(data.get('drv_need_snils', True))
    text = (message.text or '').strip()
    try:
        await message.delete()
    except Exception:
        pass
    fields, parsed = {}, parse(text)
    if parsed and (not name or ';' in text):
        if not name:
            name = parsed[0]
        if need_vu:
            fields['vu'] = parsed[1]['vu']
        if need_sn:
            fields['snils'] = parsed[1]['snils']
    elif name and need_vu and not need_sn:
        fields['vu'] = text
    elif name and need_sn and not need_vu:
        fields['snils'] = text
    if not fields:
        await message.answer('Не разобрал — нужна строка «ФИО; ВУ серия номер от дата; СНИЛС», например: '
                             'Наволоцкий Е.Н.; 78 12 345678 от 01.02.2020; 123-456-789 00')
        return
    await state.finish()
    from utils import armada_driver_pull as adp, armada_driver_write as adw
    patch = {}
    if fields.get('snils'):
        patch['snils'] = fields['snils']
    if fields.get('vu'):
        no, at = adp.split_vu(fields['vu'])
        if no:
            patch['licenseNo'] = no
        if at:
            patch['licenseIssuedAt'] = at
    res = adw.save(name=name, **patch)
    docs = bank_store.load('driver_docs') or {}
    rec = docs.get(name) or {}
    if fields.get('vu'):
        rec['vu'] = fields['vu']
    if fields.get('snils'):
        rec['snils'] = fields['snils']
    docs[name] = rec
    bank_store.save('driver_docs', docs)
    saved = ', '.join(x for x in (('ВУ' if fields.get('vu') else ''), ('СНИЛС' if fields.get('snils') else '')) if x)
    if res.get('ok'):
        await message.answer(f'🪪 Сохранил в Армаду (карточка водителя {name}): {saved}.')
    else:
        await message.answer(f'🪪 В Армаду не записал ({name}) — сохранил в боте как запасной вариант: {saved}. '
                             'Поправьте в Армаде → Сотрудники → карточка водителя.')


def register_driver_docs(dp: Dispatcher):
    admin = lambda m: m.from_user.id in config.admin  # noqa: E731
    dp.register_message_handler(start, admin, commands=['voditel'], state='*')
    dp.register_message_handler(got, admin, state='drv_docs')
