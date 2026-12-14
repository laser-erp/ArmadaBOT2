"""📇 Запросить карточку предприятия (Евгений 2.12: «на листе Заказчики… не полностью заполнены данные у
альтернативных линий и у ракеты» → «да», запросить). /kartochka — заказчики без банковских реквизитов → кому
написать → письмо в ту же переписку, где была заявка. Ответ с карточкой разбирает почта бота (mail_watch → try_card)
и записывает реквизиты в «Заказчики»."""
import logging

from aiogram import Dispatcher
from aiogram.dispatcher import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

import config
from utils import bank_store, company
from utils.busy import run

TEXT = ('Добрый день!\n\nДля оформления документов по перевозке (счёт, акт) пришлите, пожалуйста, карточку предприятия '
        'с банковскими реквизитами (р/с, банк, БИК, к/с), КПП и юридическим адресом.\n\nСпасибо!')


def _btn(t, d):
    return InlineKeyboardButton(text=t, callback_data=d)


def lacking():
    """[(ИНН, название)] — в листе «Заказчики» нет р/с или БИК."""
    from gs.customers import _sheet
    rows = _sheet().get_all_values()[1:]
    return [(r[4].strip(), r[0].strip()) for r in (x + [''] * 14 for x in rows)
            if r[4].strip() and not (r[6].strip() and r[7].strip())]


def track_of(inn):
    """Последний заказ этого заказчика (по заявкам) — чтобы ответить в ту же переписку."""
    from utils import zayavka_queue as zq
    return next((m.get('track_id') for _, m in reversed(zq._all())
                 if (m.get('fields') or {}).get('inn') == inn and m.get('track_id')), '')


def options(inn):
    from handlers.admin.order_docs import options as by_order
    tid = track_of(inn)
    opts = by_order(tid) if tid else []
    email = bank_store.client(inn).get('email')
    if email and email not in [o['to'] for o in opts]:
        opts.insert(0, {'to': email, 'why': 'лист «Заказчики»'})
    return opts


def send(inn, o):
    from utils import mailer, mail_sign
    box = 'buh' if str(o.get('box', '')).startswith('buh') else 'info'
    subject = o.get('subject') or ''
    subject = (subject if subject.lower().startswith('re:') else f'Re: {subject}') if subject else \
        f'Карточка предприятия для документов — {company.get("name")}'
    sign = mail_sign.info_text() if box == 'info' else mail_sign.text()
    mailer.send(o['to'], subject, TEXT + '\n\n--\n' + sign, [], o.get('message_id', ''), None, sign, box)


async def start(message: Message, state: FSMContext):
    got = await run(lacking)
    if not got:
        await message.answer('У всех заказчиков в листе «Заказчики» есть банковские реквизиты.')
        return
    m = InlineKeyboardMarkup(row_width=1)
    for inn, name in got[:10]:
        m.add(_btn(f'📇 {name or inn}', f'kc_{inn}'))
    await message.answer('У кого запросить карточку предприятия (нет р/с или БИК)?', reply_markup=m)


async def who(query: CallbackQuery, state: FSMContext):
    inn = query.data[len('kc_'):]
    from handlers.admin.order_docs import btn_text
    opts = await run(options, inn)
    await state.update_data(kc={'inn': inn, 'opts': opts})
    m = InlineKeyboardMarkup(row_width=1)
    for i, o in enumerate(opts[:5]):
        m.add(_btn(btn_text(o), f'kcto_{i}'))
    # 14.12 (Евгений): почту можно указать прямо здесь — и сразу уйдёт запрос карточки предприятия
    m.add(_btn(('➕ Другая почта заказчика' if opts else '➕ Указать почту заказчика'), 'ma_kc'))
    await query.message.answer('Кому написать?' if opts else
                               'Не знаю почту этого заказчика. Укажите её — запрошу карточку предприятия.', reply_markup=m)


async def pick(query: CallbackQuery, state: FSMContext):
    d = (await state.get_data()).get('kc') or {}
    i = int(query.data[len('kcto_'):])
    if i >= len(d.get('opts') or []):
        await query.message.answer('Устарело — наберите /kartochka ещё раз.')
        return
    o = d['opts'][i]
    await query.message.edit_reply_markup(reply_markup=None)
    try:
        await run(send, d['inn'], o)
    except Exception as e:
        logging.exception('Запрос карточки предприятия')
        await query.message.answer(f'❌ Не отправилось: {str(e)[:200]}')
        return
    await query.message.answer(f'📇 Запросил карточку предприятия у {o["to"]}. Пришлют — запишу реквизиты в «Заказчики».')


def register_card_request(dp: Dispatcher):
    admin = lambda x: x.from_user.id in config.admin  # noqa: E731
    dp.register_message_handler(start, admin, commands=['kartochka'], state='*')
    dp.register_callback_query_handler(who, lambda c: admin(c) and c.data.startswith('kc_'), state='*')
    dp.register_callback_query_handler(pick, lambda c: admin(c) and c.data.startswith('kcto_'), state='*')
