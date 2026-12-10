"""📤 Чек Почты заказчику (Евгений 1.12: «у „Ракеты“ — по фото ТТН и корешку с почты, 1–2 банковских дня: фото ТТН
уже отправили, осталось отправить документы почтой, я сфоткаю чек с трек-номером — тогда и начнётся отсчёт»).
После «✅ записал чек в календарь»: если условие рейса «по фото/сканам/корешку» — кнопка; письмо с фото чека и треком
в переписку с заказчиком (адрес — как у «📤 Документы заказчику»), и в календаре «Получение» = сегодня → срок пошёл."""
import datetime
import logging
import os
import re

from aiogram import Dispatcher
from aiogram.dispatcher import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton

import config
from utils import company
from utils.busy import run
from utils import back_btn

BY_PHOTO = r'(?i)фото|скан|корешк|квит|чек'


def _row_info(row):
    """(условие E, номер заказа из осн. таблицы) по строке календаря."""
    from gs import pay_calendar
    from gs.gs import _book
    from gs.sheets import main as sheet_main
    r = pay_calendar._ws().row_values(row) + [''] * 14
    tid = ''
    if str(r[11]).strip().isdigit():
        tid = (sheet_main(_book()).row_values(int(r[11])) + [''] * 26)[25]
    return r[4], str(tid).strip()


async def offer(row, r):
    """→ (текст, кнопки) или None — если условие оплаты не «по фото/корешку» или нет фото чека."""
    if not r.get('img') or not os.path.exists(r['img']):
        return None
    try:
        cond, tid = await run(_row_info, row)
    except Exception:
        logging.exception('Чек заказчику: строка %s', row)
        return None
    if not re.search(BY_PHOTO, cond or '') or not tid:
        return None
    m = InlineKeyboardMarkup().add(InlineKeyboardButton(text='📤 Отправить чек заказчику', callback_data=f'rcs_{row}_{tid}'))
    return f'Оплата у заказчика «{cond[:80]}» — отправить ему фото чека с треком? С этого момента пойдёт срок оплаты.', m


async def ask(query: CallbackQuery, state: FSMContext):
    from handlers.admin.order_docs import options, btn_text
    _, row, tid = query.data.split('_', 2)
    r = (await state.get_data()).get('rcpt') or {}
    opts = await run(options, tid)
    await state.update_data(rcs={'row': int(row), 'tid': tid, 'img': r.get('img'), 'track': r.get('track'), 'opts': opts})
    m = InlineKeyboardMarkup(row_width=1)
    for i, o in enumerate(opts):
        m.add(InlineKeyboardButton(text=btn_text(o), callback_data=f'rcst_{i}'))
    await query.message.answer('Кому отправить чек?' if opts else 'Не знаю почту заказчика — отправьте чек сами.',
                               reply_markup=back_btn.add(m) if opts else None)


def send(d, o):
    from utils import mailer, mail_sign
    from gs import pay_calendar
    box = 'buh' if str(o.get('box', '')).startswith('buh') else 'info'
    subject = o.get('subject') or ''
    subject = (subject if subject.lower().startswith('re:') else f'Re: {subject}') if subject else \
        f'Отправка оригиналов документов — {company.get("name")}'
    track = d.get('track') or ''
    intro = 'Добрый день!\n\nОригиналы документов отправлены Почтой России. Фото кассового чека — во вложении.'
    items = [f'Трек-номер: {track}' if track else 'Трек-номер — на фото чека']
    outro = (f'Отследить: pochta.ru/tracking#{track}\n' if track else '') + 'Если нужно что-то ещё — ответьте на это письмо.'
    sign = mail_sign.info_text() if box == 'info' else mail_sign.text()
    body = intro + '\n\n  📎 ' + items[0] + '\n\n' + outro + '\n\n--\n' + sign
    att = [(f'Chek_Pochta_{track or "otpravka"}{os.path.splitext(d["img"])[1]}', open(d['img'], 'rb').read())]
    mailer.send(o['to'], subject, body, att, o.get('message_id', ''), (intro, items, outro), sign, box)
    today = datetime.date.today()
    pay_calendar.put(d['row'], 'got', today)  # заказчик получил фото чека — срок оплаты пошёл
    return today


async def pick(query: CallbackQuery, state: FSMContext):
    d = (await state.get_data()).get('rcs') or {}
    i = int(query.data[len('rcst_'):])
    if not d.get('img') or i >= len(d.get('opts') or []):
        await query.message.answer('Устарело — пришлите чек ещё раз.')
        return
    o = d['opts'][i]
    await query.message.edit_reply_markup(reply_markup=None)
    try:
        day = await run(send, d, o)
    except Exception as e:
        logging.exception('Чек заказчику')
        await query.message.answer(f'❌ Не отправилось: {str(e)[:200]}')
        return
    await query.message.answer(f'📤 Чек с треком {d.get("track") or ""} ушёл на {o["to"]}. В календаре «Получение» '
                               f'{day:%d.%m.%Y} — срок оплаты пошёл (строка {d["row"]}).')


def register_receipt_send(dp: Dispatcher):
    admin = lambda c: c.from_user.id in config.admin  # noqa: E731
    dp.register_callback_query_handler(ask, lambda c: admin(c) and c.data.startswith('rcs_'), state='*')
    dp.register_callback_query_handler(pick, lambda c: admin(c) and c.data.startswith('rcst_'), state='*')
