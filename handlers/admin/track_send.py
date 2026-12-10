"""📮 Трек заказчику (Евгений 7.12: «а как посмотреть, отправлял ли я трек Геотехнологии? — сделай кнопку»).
Кнопка в карточке заказа → кому (почты заказчика — как у «📤 Документы заказчику») → письмо от info@ с трек-номером и
ссылкой для отслеживания; в календаре, столбец O, — «дата трек … → адрес» (видно и в карточке заказа)."""
import datetime
import logging

from aiogram import Dispatcher
from aiogram.dispatcher import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton

import config
from utils import company
from utils.busy import run
from utils import back_btn


def _track(tid):
    from utils import pochta_otpravka as po, trip_state
    let = po.letter(f'armada-{tid}') if po.ready() else {}
    return str(let.get('track') or trip_state.state(int(tid)).get('track') or '').strip()


def _opts(tid):
    from handlers.admin.order_docs import options
    return options(tid)


async def offer(bot, admins, row, who, track, status):
    """Письмо в пути (первый статус на почте) → админам: отправить трек заказчику? (7.12, Евгений)"""
    from handlers.admin.receipt_send import _row_info
    try:
        _, tid = await run(_row_info, row)
    except Exception:
        logging.exception('Трек заказчику: строка %s', row)
        return
    if not tid:
        return
    m = InlineKeyboardMarkup(row_width=1)
    m.add(InlineKeyboardButton(text='📧 Отправить трек заказчику', callback_data=f'tkq_{tid}'),
          InlineKeyboardButton(text='Не нужно', callback_data=f'tkno_{track}'))
    for a in admins:
        await bot.send_message(a, f'📮 {who}: письмо в пути — «{status}» (трек {track}). Отправить трек заказчику?', reply_markup=m)


async def no(query: CallbackQuery):
    from utils import bank_store
    track = query.data[len('tkno_'):]
    offered = bank_store.load('track_offer')
    offered[track] = 'no'
    bank_store.save('track_offer', offered)
    await query.message.edit_reply_markup(reply_markup=None)
    await query.message.answer('Хорошо, трек заказчику не отправляю.')


async def ask(query: CallbackQuery, state: FSMContext):
    tid = query.data[len('tkq_'):]
    track = await run(_track, tid)
    if not track:
        await query.message.answer('Трека по этому заказу ещё нет — письмо с оригиналами не оформлено.')
        return
    opts = await run(_opts, tid)
    await state.update_data(tks={'tid': tid, 'track': track, 'opts': opts})
    m = InlineKeyboardMarkup(row_width=1)
    for i, o in enumerate(opts):
        from handlers.admin.order_docs import btn_text
        m.add(InlineKeyboardButton(text=btn_text(o), callback_data=f'tkst_{i}'))
    await query.message.answer(f'Кому отправить трек {track}?' if opts else 'Не знаю почту заказчика — отправьте трек сами.',
                               reply_markup=back_btn.add(m) if opts else None)


def send(d, o):
    from utils import mailer, mail_sign
    from gs import pay_calendar
    box = 'buh' if str(o.get('box', '')).startswith('buh') else 'info'
    subject = o.get('subject') or ''
    subject = (subject if subject.lower().startswith('re:') else f'Re: {subject}') if subject else \
        f'Отправка оригиналов документов — {company.get("name")}'
    track = d['track']
    intro = 'Добрый день!\n\nОригиналы документов отправлены Почтой России.'
    items = [f'Трек-номер: {track}']
    outro = f'Отследить: pochta.ru/tracking#{track}\nЕсли нужно что-то ещё — ответьте на это письмо.'
    sign = mail_sign.info_text() if box == 'info' else mail_sign.text()
    body = intro + '\n\n  📎 ' + items[0] + '\n\n' + outro + '\n\n--\n' + sign
    mailer.send(o['to'], subject, body, [], o.get('message_id', ''), (intro, items, outro), sign, box)
    today = datetime.date.today()
    from utils import bank_store
    offered = bank_store.load('track_offer')
    offered[track] = 'sent'
    bank_store.save('track_offer', offered)
    row = pay_calendar.mark_scans(int(d['tid']), f'{today:%d.%m.%Y} трек {track} → {o["to"]}')
    return today, row


async def pick(query: CallbackQuery, state: FSMContext):
    d = (await state.get_data()).get('tks') or {}
    i = int(query.data[len('tkst_'):])
    if not d.get('track') or i >= len(d.get('opts') or []):
        await query.message.answer('Устарело — откройте заказ и нажмите кнопку ещё раз.')
        return
    o = d['opts'][i]
    await query.message.edit_reply_markup(reply_markup=None)
    try:
        day, row = await run(send, d, o)
    except Exception as e:
        logging.exception('Трек заказчику')
        await query.message.answer(f'❌ Не отправилось: {str(e)[:200]}')
        return
    await query.message.answer(f'📮 Трек {d["track"]} ушёл на {o["to"]} ({day:%d.%m.%Y}).'
                               + (f' Записал в календарь (строка {row}).' if row else ' В календаре строку не нашёл — отметьте сами.'))


def register_track_send(dp: Dispatcher):
    admin = lambda c: c.from_user.id in config.admin  # noqa: E731
    dp.register_callback_query_handler(ask, lambda c: admin(c) and c.data.startswith('tkq_'), state='*')
    dp.register_callback_query_handler(no, lambda c: admin(c) and c.data.startswith('tkno_'), state='*')
    dp.register_callback_query_handler(pick, lambda c: admin(c) and c.data.startswith('tkst_'), state='*')
