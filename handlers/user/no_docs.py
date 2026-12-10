"""🚫 На погрузке документы не дали (Евгений 2.12: «если ничего не дали, что тогда фотографировать?» → «делай»).
Под «📦 Загрузились» — кнопка. Водитель присылает 1–4 фото (груз в кузове, ворота/вывеска склада, госномер на фоне склада),
«✅ Готово» → админу письмо-черновик с фото → «📧 Отправить заказчику» — в ту же переписку, где была заявка.
Фото — files/nodocs/<заказ>/, время съёмки — в подписи. Так у перевозчика есть доказательство на штраф/спор об оплате."""
import datetime
import logging
import os

from aiogram import Dispatcher
from aiogram.dispatcher import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

import config
from utils.busy import run

BTN = InlineKeyboardButton(text='🚫 Документы на погрузке не дали', callback_data='nodocs')
ASK = ('Сфотографируйте (1–4 фото):\n• груз в кузове — чтобы было видно места/упаковку;\n'
       '• ворота, вывеску или табличку склада;\n• госномер машины на фоне склада.\nПотом нажмите «✅ Готово».')


def _kb(*rows):
    m = InlineKeyboardMarkup(row_width=1)
    for t, d in rows:
        m.add(InlineKeyboardButton(text=t, callback_data=d))
    return m


def letter(fields, when, n):
    """→ (тема, текст) письма заказчику."""
    route = ' → '.join(x for x in (fields.get('load'), fields.get('unload')) if x) or 'по заявке'
    date = fields.get('date') or when.strftime('%d.%m.%Y')
    text = (f'Добрый день!\n\nПо договору-заявке от {date} ({route}): на погрузке {when:%d.%m.%Y в %H:%M} '
            'грузоотправитель не выдал перевозочные документы (транспортную накладную). Груз принят к перевозке.\n\n'
            f'Фото погрузки ({n} шт.) — во вложении. Просим направить транспортную накладную или ЭТрН. '
            'Штрафы, наложенные на перевозчика или водителя из-за отсутствия документов, возмещает заказчик.')
    return f'Документы на погрузке не выданы — заявка от {date}', text


async def start(query: CallbackQuery, state: FSMContext):
    await state.update_data(nodocs=[])
    await state.set_state('nodocs_photo')
    await query.message.answer('🚫 ' + ASK, reply_markup=_kb(('✅ Готово', 'nodocs_done'), ('Отмена', 'nodocs_x')))


async def photo(message: Message, state: FSMContext):
    got = (await state.get_data()).get('nodocs', [])
    if len(got) >= 4:
        await message.answer('Хватит 4 фото — нажмите «✅ Готово».')
        return
    got.append(message.photo[-1].file_id)
    await state.update_data(nodocs=got)
    await message.answer(f'📷 Фото {len(got)} сохранил. Ещё или «✅ Готово».',
                         reply_markup=_kb(('✅ Готово', 'nodocs_done'), ('Отмена', 'nodocs_x')))


async def done(query: CallbackQuery, state: FSMContext):
    from handlers.user.loaded import _track, order_fields
    got = (await state.get_data()).get('nodocs', [])
    await state.finish()
    if not got:
        await query.message.answer('Фото нет — пришлите хотя бы одно и нажмите «✅ Готово».')
        return
    async with query.bot['session_factory']() as db:
        track = await _track(db, query.from_user.id)
        fields = await order_fields(query.from_user.id, track)
    when = datetime.datetime.now()
    folder = os.path.join('files', 'nodocs', str(track.id if track else when.strftime('%Y%m%d%H%M')))
    os.makedirs(folder, exist_ok=True)
    paths = []
    for i, fid in enumerate(got, 1):
        p = os.path.join(folder, f'{when:%Y%m%d_%H%M}_{i}.jpg')
        try:
            await query.bot.download_file_by_id(fid, destination=p)
            paths.append(p)
        except Exception:
            logging.exception('Документы не дали: фото не скачалось')
    subject, text = letter(fields, when, len(paths))
    from utils import bank_store
    bank_store.save('nodocs_last', {'track': track.id if track else None, 'paths': paths, 'subject': subject,
                                    'text': text, 'at': when.isoformat()})
    await query.message.answer(f'✅ Записал: {when:%d.%m %H:%M}, фото {len(paths)}. Админу ушло письмо для заказчика.')
    for admin in config.admin:
        try:
            await query.bot.send_message(admin, f'🚫 На погрузке документы не дали.\n\nПисьмо заказчику:\n\n{text}',
                                         reply_markup=_kb(('📧 Отправить заказчику', 'nodocs_send'), ('Не нужно', 'nodocs_x')))
        except Exception:
            logging.exception('Документы не дали: админу')


async def send(query: CallbackQuery):
    from utils import bank_store, mail_sign, mailer, zayavka_queue as zq
    d = bank_store.load('nodocs_last') or {}
    zid, meta = zq.for_track(d.get('track')) if d.get('track') else (None, {})
    to = (meta or {}).get('mail_reply_to') or (meta or {}).get('mail_to')
    if not to:
        await query.message.answer('Не знаю почту заказчика по этому заказу — перешлите текст выше заказчику сами.')
        return
    subject = (meta.get('mail_subject') and f'Re: {meta["mail_subject"]}') or d['subject']
    files = [(os.path.basename(p), open(p, 'rb').read()) for p in d.get('paths', []) if os.path.exists(p)]
    try:
        await run(mailer.send, to, subject, d['text'] + '\n\n--\n' + mail_sign.info_text(), files,
                  meta.get('mail_message_id', ''), None, mail_sign.info_text(), 'info')
    except Exception as e:
        logging.exception('Документы не дали: письмо')
        await query.message.answer(f'❌ Не отправилось: {str(e)[:200]}')
        return
    await query.message.edit_reply_markup(reply_markup=None)
    await query.message.answer(f'📧 Отправил заказчику на {to} (фото: {len(files)}).')


async def cancel(query: CallbackQuery, state: FSMContext):
    await state.finish()
    try:
        await query.message.delete()
    except Exception:
        pass


def register_no_docs(dp: Dispatcher):
    dp.register_callback_query_handler(start, lambda c: c.data == 'nodocs', state='*')
    dp.register_message_handler(photo, state='nodocs_photo', content_types=['photo'])
    dp.register_callback_query_handler(done, lambda c: c.data == 'nodocs_done', state='*')
    dp.register_callback_query_handler(send, lambda c: c.data == 'nodocs_send' and c.from_user.id in config.admin,
                                       state='*')
    dp.register_callback_query_handler(cancel, lambda c: c.data == 'nodocs_x', state='*')
