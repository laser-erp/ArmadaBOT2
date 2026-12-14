"""✉️ Запросить почтовый адрес для оригиналов (Евгений 1.12: «у нас же ещё нет почтового адреса, куда „Ракете“
документы отправлять» → «да, делай»). Письмо заказчику в переписку; ответ приходит в бот (mail_reply.notify) —
адрес из ответа записывается в карточку заказчика (post_address → лист «Заказчики»).
Кнопка — в карточке заявки, после «📤 Документы заказчику» и по /adres (заказчики последних заявок без адреса)."""
import logging
import re

from aiogram import Dispatcher
from aiogram.dispatcher import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton, Message

import config
from utils import bank_store, company
from utils.busy import run


def need(inn):
    """Адреса нет ни в карточке, ни в одной сохранённой заявке этого заказчика — тогда (и только тогда) спрашивать."""
    from utils.zayavka_req import from_zayavki
    return bool(inn) and not from_zayavki(inn)


def add(markup, inn, tid=''):
    if need(inn):
        markup.add(button(inn, tid))
    return markup


def for_order(track_id):
    """Карточка заказа (Евгений 1.12: «в карточку нужного заказа»): ИНН заказчика из заявки заказа, если адреса нет."""
    try:
        from utils import zayavka_queue as zq
        inn = ((zq.for_track(track_id)[1] or {}).get('fields') or {}).get('inn')
        return inn if need(inn) else ''
    except Exception:
        return ''


def button(inn, tid=''):
    return InlineKeyboardButton(text='✉️ Запросить почтовый адрес', callback_data=f'pa_{inn}_{tid}')


def parse(text, inn=''):
    """Адрес из ответа заказчика: «123456, г. …» — до конца строки (и ещё одной); «да, на юридический» — юр. адрес."""
    t = text or ''
    m = re.search(r'(?<!\d)(\d{6})(?!\d)\s*,?\s*([^\n]{5,200})(\n[^\n]{3,120})?', t)
    if m:
        addr = (m.group(1) + ', ' + m.group(2) + (' ' + m.group(3).strip() if m.group(3) and not re.search(
            r'(?i)с уважением|тел|e-?mail|@', m.group(3)) else '')).strip(' ,.')
        return re.sub(r'\s+', ' ', addr)[:300]
    if re.search(r'(?i)юридическ', t) and not re.search(r'(?i)\bне\s+(на\s+)?юридическ', t):
        return bank_store.client(inn).get('req', {}).get('legalAddress', '') if inn else ''
    return ''


async def ask(query: CallbackQuery, state: FSMContext):
    from handlers.admin.order_docs import options, btn_text
    _, inn, tid = (query.data + '_').split('_')[:3]
    opts = await run(options, tid) if tid else []
    email = bank_store.client(inn).get('email')
    if email and email not in [o['to'] for o in opts]:
        opts.insert(0, {'to': email, 'why': 'карточка заказчика'})
    await state.update_data(pa={'inn': inn, 'opts': opts})
    m = InlineKeyboardMarkup(row_width=1)
    for i, o in enumerate(opts[:5]):
        m.add(InlineKeyboardButton(text=btn_text(o), callback_data=f'pato_{i}'))
    # 14.12 (Евгений): почту заказчика можно указать прямо здесь — и сразу уйдёт запрос почтового адреса
    m.add(InlineKeyboardButton(text=('➕ Другая почта заказчика' if opts else '➕ Указать почту заказчика'),
                               callback_data='ma_pa'))
    name = bank_store.client(inn).get('name') or 'заказчику'
    await query.message.answer(f'Кому написать — запросить почтовый адрес {name}?' if opts else
                               'Не знаю почту заказчика. Укажите её — отправлю запрос почтового адреса.', reply_markup=m)


def send(inn, o):
    from utils import mailer, mail_sign
    c = bank_store.client(inn)
    legal = c.get('req', {}).get('legalAddress', '')
    box = 'buh' if str(o.get('box', '')).startswith('buh') else 'info'
    subject = o.get('subject') or ''
    subject = (subject if subject.lower().startswith('re:') else f'Re: {subject}') if subject else \
        f'Почтовый адрес для оригиналов — {company.get("name")}'
    text = ('Добрый день!\n\nПодскажите, пожалуйста, почтовый адрес и получателя для отправки оригиналов документов '
            '(счёт, акт, ТТН, договор-заявка).' + (f'\nОтправлять на юридический адрес ({legal})?' if legal else ''))
    sign = mail_sign.info_text() if box == 'info' else mail_sign.text()
    mid = mailer.send(o['to'], subject, text + '\n\n--\n' + sign, [], o.get('message_id', ''), None, sign, box)
    sent = bank_store.load('mail_sent')  # ответ придёт в бот; адрес из него — в карточку этого заказчика
    sent[mid] = {'key': '', 'subject': subject, 'to': o['to'], 'post_addr_inn': inn}
    bank_store.save('mail_sent', sent)


async def pick(query: CallbackQuery, state: FSMContext):
    d = (await state.get_data()).get('pa') or {}
    i = int(query.data[len('pato_'):])
    if i >= len(d.get('opts') or []):
        await query.message.answer('Устарело — нажмите «✉️ Запросить почтовый адрес» ещё раз.')
        return
    o = d['opts'][i]
    await query.message.edit_reply_markup(reply_markup=None)
    try:
        await run(send, d['inn'], o)
    except Exception as e:
        logging.exception('Запрос почтового адреса')
        await query.message.answer(f'❌ Не отправилось: {str(e)[:200]}')
        return
    await query.message.answer(f'✉️ Запросил почтовый адрес у {o["to"]}. Ответят — запишу адрес в карточку заказчика.')


def asked(letter):
    """Письмо — ответ на наш «✉️ Запросить почтовый адрес» (а не на «Данные перевозчика» и т. п.)."""
    return any(mid and mid in (letter.get('in_reply_to') or '') and r.get('post_addr_inn')
               for mid, r in bank_store.load('mail_sent').items())


def on_reply(letter):
    """Из mail_reply.notify: ответ на наш запрос адреса → записать. → строка для админа или ''."""
    sent = bank_store.load('mail_sent')
    rec = next((r for mid, r in sent.items() if mid and mid in (letter.get('in_reply_to') or '') and r.get('post_addr_inn')),
               None)
    if not rec:
        return ''
    inn = rec['post_addr_inn']
    addr = parse(letter.get('body') or '', inn)
    if not addr:
        return '\n\n📮 Это ответ на запрос почтового адреса, но адрес из текста я не понял — впишите его в лист «Заказчики».'
    bank_store.save_client(inn, post_address=addr)
    return f'\n\n📮 Почтовый адрес для оригиналов записал в карточку заказчика: {addr}'


async def adres_cmd(message: Message):
    """/adres — заказчики последних заявок без почтового адреса."""
    from utils import zayavka_queue as zq
    m, seen = InlineKeyboardMarkup(row_width=1), set()
    for _, meta in reversed(zq._all()[-40:]):
        f = meta.get('fields', {})
        inn = f.get('inn')
        if inn and inn not in seen and need(inn):
            seen.add(inn)
            m.add(InlineKeyboardButton(text=f'✉️ {(f.get("customer") or inn)[:40]}',
                                       callback_data=f'pa_{inn}_{meta.get("track_id") or ""}'))
    await message.answer('У кого запросить почтовый адрес для оригиналов?' if seen else
                         'У заказчиков последних заявок почтовые адреса есть.', reply_markup=m if seen else None)


def register_post_addr(dp: Dispatcher):
    admin = lambda c: c.from_user.id in config.admin  # noqa: E731
    dp.register_callback_query_handler(ask, lambda c: admin(c) and c.data.startswith('pa_'), state='*')
    dp.register_callback_query_handler(pick, lambda c: admin(c) and c.data.startswith('pato_'), state='*')
    dp.register_message_handler(adres_cmd, lambda m: m.from_user.id in config.admin, commands=['adres'], state='*')
