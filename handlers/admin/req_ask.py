"""✉️ Запросить реквизиты (Евгений 9.12: «научи запрашивать карточку или реквизиты организации»). Письмо заказчику в ту же
переписку (откуда пришла заявка): чего не хватает для счёта и актов + просьба прислать карточку организации. Ответ —
карточкой (вложение читает mail_watch) или текстом (on_reply: р/с, БИК, адреса, КПП, e-mail → карточка заказчика)."""
import logging

from aiogram import Dispatcher
from aiogram.dispatcher import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton

from utils import bank_store, company
from utils.busy import run

ASK = {'р/с и БИК': 'расчётный счёт и БИК банка', 'юр. адрес': 'юридический адрес', 'КПП': 'КПП',
       'почтовый адрес для оригиналов': 'почтовый адрес и получатель для отправки оригиналов документов',
       'почта для документов': 'адрес электронной почты для документов'}


def body(lack):
    intro = ('Добрый день!\n\nДля оформления счёта и закрывающих документов по перевозке просим прислать карточку '
             'организации (реквизиты). Если карточки нет — достаточно ответить на это письмо текстом.')
    items = [ASK.get(x, x) for x in lack] or ['карточка организации (ИНН, КПП, ОГРН, расчётный счёт, БИК, адреса)']
    outro = 'Спасибо!'
    return intro, items, outro, intro + '\n\nНужно:\n' + '\n'.join('— ' + i for i in items) + '\n\n' + outro


def add(markup, meta_zid, inn, customer=''):
    """Кнопка — когда не хватает реквизитов и известна почта, откуда пришла заявка."""
    from utils.zayavka_req import lack_list
    if inn and lack_list(inn, customer):
        markup.add(InlineKeyboardButton(text='✉️ Запросить реквизиты', callback_data=f'rq_{meta_zid or ""}'))
    return markup


def _opts(zid):
    from utils import zayavka_store as store
    meta = store.load(zid) if zid else {}
    to = meta.get('mail_reply_to') or ''
    opts = [{'to': to, 'why': 'откуда пришла заявка', 'subject': meta.get('mail_subject') or '',
             'message_id': meta.get('mail_message_id') or '', 'box': meta.get('mail_box') or ''}] if to else []
    email = bank_store.client((meta.get('fields') or {}).get('inn')).get('email') if meta else ''
    if email and email not in [o['to'] for o in opts]:
        opts.insert(0, {'to': email, 'why': 'карточка заказчика'})
    return meta, opts


def _opts_inn(inn):
    """9.12: из экрана «Счёт / акт» — заявки заказчика нет под рукой: ищем последнюю из почты по ИНН. → (zid, meta, opts)."""
    from utils import zayavka_queue as zq
    for zid, meta in reversed(zq._all()):
        if (meta.get('fields') or {}).get('inn') == inn and meta.get('mail_reply_to'):
            return (zid, *_opts(zid))
    email = bank_store.client(inn).get('email')
    return '', {}, ([{'to': email, 'why': 'карточка заказчика'}] if email else [])


async def ask(query: CallbackQuery, state: FSMContext):
    if query.data.startswith('rqi_'):
        inn = query.data[len('rqi_'):]
        zid, meta, opts = await run(_opts_inn, inn)
    else:
        zid = query.data[len('rq_'):]
        meta, opts = await run(_opts, zid)
        inn = (meta.get('fields') or {}).get('inn')
    await state.update_data(rq={'zid': zid, 'inn': inn, 'opts': opts})
    m = InlineKeyboardMarkup(row_width=1)
    for i, o in enumerate(opts[:5]):
        m.add(InlineKeyboardButton(text=f'{o["to"]} — {o["why"]}'[:60], callback_data=f'rqto_{i}'))
    # 14.12 (Евгений): почту заказчика можно указать прямо здесь — и сразу уйдёт запрос реквизитов
    m.add(InlineKeyboardButton(text=('➕ Другая почта заказчика' if opts else '➕ Указать почту заказчика'),
                               callback_data='ma_rq'))
    await query.message.answer('Куда написать — запросить реквизиты?' if opts else
                               'Не знаю почту заказчика. Укажите её — отправлю запрос реквизитов.', reply_markup=m)


def send(inn, customer, o):
    from utils import mail_sign, mailer
    from utils.zayavka_req import lack_list
    box = 'buh' if str(o.get('box', '')).startswith('buh') else 'info'
    subject = o.get('subject') or ''
    subject = (subject if subject.lower().startswith('re:') else f'Re: {subject}') if subject else \
        f'Реквизиты для счёта — {company.get("name")}'
    intro, items, outro, text = body(lack_list(inn, customer))
    sign = mail_sign.info_text() if box == 'info' else mail_sign.text()
    mid = mailer.send(o['to'], subject, text + '\n\n--\n' + sign, [], o.get('message_id', ''), (intro, items, outro), sign, box)
    sent = bank_store.load('mail_sent')
    sent[mid] = {'key': '', 'subject': subject, 'to': o['to'], 'req_inn': inn}
    bank_store.save('mail_sent', sent)


async def pick(query: CallbackQuery, state: FSMContext):
    d = (await state.get_data()).get('rq') or {}
    i = int(query.data[len('rqto_'):])
    if i >= len(d.get('opts') or []):
        await query.message.answer('Устарело — нажмите «✉️ Запросить реквизиты» ещё раз.')
        return
    from utils import zayavka_store as store
    f = (store.load(d['zid']) or {}).get('fields') or {} if d.get('zid') else {}
    inn = d.get('inn') or f.get('inn')
    name = f.get('customer') or bank_store.client(inn).get('name') or ''
    await query.message.edit_reply_markup(reply_markup=None)
    try:
        await run(send, inn, name, d['opts'][i])
    except Exception as e:
        logging.exception('Запрос реквизитов')
        await query.message.answer(f'❌ Не отправилось: {str(e)[:200]}')
        return
    await query.message.answer(f'✉️ Запросил реквизиты у {d["opts"][i]["to"]}. Ответят карточкой или текстом — запишу в карточку заказчика.')


def asked(letter):
    return any(mid and mid in (letter.get('in_reply_to') or '') and r.get('req_inn') for mid, r in bank_store.load('mail_sent').items())


def on_reply(letter):
    """Ответ на наш запрос реквизитов текстом: р/с, БИК, адреса, КПП, e-mail → карточка. → строка для админа или ''."""
    rec = next((r for mid, r in bank_store.load('mail_sent').items()
                if mid and mid in (letter.get('in_reply_to') or '') and r.get('req_inn')), None)
    if not rec:
        return ''
    inn = rec['req_inn']
    from utils import requisites
    text = letter.get('body') or ''
    req, extra, old = requisites.parse(text, inn), requisites.contacts(text), bank_store.client(inn)
    merged = {**req, **{k: v for k, v in old.get('req', {}).items() if v}}
    changes = {'req': merged} if merged != old.get('req', {}) else {}
    changes.update({k: extra[k] for k in ('post_address', 'email') if extra.get(k) and not old.get(k)})
    if changes:
        bank_store.save_client(inn, **changes)
    from utils.zayavka_req import lack_list
    left = lack_list(inn)
    return ('\n\n🏦 Это ответ на запрос реквизитов. ' + ('Записал в карточку заказчика. ' if changes else 'В тексте реквизитов не нашёл. ')
            + ('Ещё не хватает: ' + ', '.join(left) + '.' if left else 'Теперь всё есть.'))


def register_req_ask(dp: Dispatcher):
    dp.register_callback_query_handler(ask, lambda c: c.data.startswith(('rq_', 'rqi_')), state='*')
    dp.register_callback_query_handler(pick, lambda c: c.data.startswith('rqto_'), state='*')
