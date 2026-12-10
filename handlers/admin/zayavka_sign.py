"""✍️ Подписать заявку заказчика подписью и печатью «Армады» и отправить обратно (Евгений 30.11).
Кнопка в карточке заявки → бот ставит подпись и печать (utils/pdf_sign) → присылает файл: «Так подписал».
Заявка пришла на почту — «📧 Отправить ответом на письмо» (в ту же переписку, с того же ящика, фирменное письмо);
иначе — файл переслать самому (WhatsApp/Telegram). Подписанная копия — files/zayavki/<id>/signed.*"""
import io
import logging
import re

from aiogram import Dispatcher
from aiogram.dispatcher import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton, InputFile

from utils import company, zayavka_store as store
from utils.busy import busy, run


def mail_of(meta):
    """30.11 (Евгений: «как мне отправить на тот же адрес?» — заявку переслали боту сами, письма нет):
    почта заказчика — из карточки «Заказчики» по ИНН, иначе первый чужой адрес в тексте заявки (обычно менеджер)."""
    import re
    inn = meta.get('fields', {}).get('inn')
    if inn:
        try:
            from gs.customers import get_client
            email = (get_client(inn) or {}).get('email', '')
            if email:
                return email.split(',')[0].strip()
        except Exception:
            logging.exception('Подписанная заявка: почта заказчика из таблицы')
    for e in re.findall(r'[\w.+-]+@[\w-]+(?:\.[\w-]+)+', meta.get('text') or ''):
        if not re.search(r'armada\.sx$|example\.', e, re.I):
            return e.lower()
    return ''


def _tag(m, zid):
    from middlewares.zv_tag import tag  # 1.12: кнопки помнят свою заявку
    return tag(m, zid)


def _btn(text, data):
    return InlineKeyboardButton(text=text, callback_data=data)


async def sign(query: CallbackQuery, state: FSMContext):
    zid = (await state.get_data()).get('zv')
    meta = store.load(zid) if zid else {}
    if not meta.get('src'):
        await query.message.answer('Заявка устарела — пришлите её ещё раз.')
        return
    from utils.pdf_sign import sign_file
    async with busy(query.message, 'Ставлю подпись и печать…'):
        data, ext, why = await run(sign_file, meta['src'])
    if not data:
        await query.message.answer(f'❌ Не подписал: {why}')
        return
    path = store.path(zid, 'signed' + ext)
    open(path, 'wb').write(data)
    to = '' if meta.get('mail_reply_to') else await run(mail_of, meta)
    store.save(zid, signed=path, mail_to=to)
    m = InlineKeyboardMarkup(row_width=1)
    if meta.get('mail_reply_to'):
        m.add(_btn(f'📧 Отправить ответом на письмо ({meta["mail_reply_to"]})', 'zvsg_mail'))
    elif to:
        m.add(_btn(f'📧 Отправить на почту заказчику ({to})', 'zvsg_mail'))
    m.add(_btn('📧 На другой адрес', 'zvsg_other'))  # 1.12: заявку прислали не на нашу почту — ответить сюда
    from handlers.admin.doc_share import buttons as share  # 7.12: заказчику в Telegram/MAX
    m.add(share('zv', zid)[1])
    m.row(_btn('🔄 Подписать заново', 'zv_sign'), _btn('✅ Готово (перешлю сам)', 'zvsg_ok'))
    name = f'Заявка {meta.get("fields", {}).get("date", "")} подписана {company.get("file_name")}{ext}'.replace('  ', ' ')
    await query.message.answer_document(InputFile(io.BytesIO(data), filename=name),
                                        caption='✍️ Так подписал. Проверьте место подписи и печати.', reply_markup=_tag(m, zid))


async def send_back(query: CallbackQuery, state: FSMContext):
    zid = (await state.get_data()).get('zv')
    meta = store.load(zid) if zid else {}
    to = meta.get('mail_reply_to') or meta.get('mail_to')
    if not meta.get('signed') or not to:
        await query.message.answer('Не нашёл подписанную заявку или адрес — пришлите заявку ещё раз.')
        return
    from utils import mailer, mail_sign
    box = 'info' if meta.get('mail_box', '').startswith('info@') or not meta.get('mail_reply_to') else 'buh'
    if meta.get('mail_reply_to'):
        subject = meta.get('mail_subject') or 'Заявка'
        subject = subject if subject.lower().startswith('re:') else f'Re: {subject}'
    else:  # письма не было — новое письмо с info@
        num = re.search(r'№\s*([\w/-]+)', meta.get('text') or '')
        subject = 'Договор-заявка' + (f' № {num.group(1)}' if num else '') + ' — подписана ' + company.get('name')
    from utils.sign_terms import LAW, TERM
    intro = ('Добрый день!\n\nНаправляем подписанную договор-заявку. Подписана с условием: ' + TERM + '\n\n' + LAW)
    f = meta.get('fields', {})
    items = [f'Договор-заявка от {f.get("date") or "—"} — подписана {company.get("name")}']
    outro = ('Оригинал договора-заявки с подписью и печатью направим почтой вместе с закрывающими документами '
             '(счёт, акт, транспортная накладная). Если нужно что-то ещё — ответьте на это письмо.')
    sign = mail_sign.info_text() if box == 'info' else mail_sign.text()
    body = intro + '\n\n  📎 ' + items[0] + '\n\n' + outro + '\n\n--\n' + sign
    ext = '.pdf' if meta['signed'].endswith('.pdf') else '.jpg'
    try:
        await run(mailer.send, to, subject, body,
                  [(f'Договор-заявка подписана {company.get("file_name")}{ext}', open(meta['signed'], 'rb').read())],
                  meta.get('mail_message_id', ''), (intro, items, outro), sign, box)
    except Exception as e:
        logging.exception('Подписанная заявка: не отправили')
        await query.message.answer(f'❌ Не отправилось: {str(e)[:200]}')
        return
    try:
        await query.message.edit_reply_markup(reply_markup=None)
    except Exception:
        pass  # адрес вписали сообщением — убирать нечего
    how = 'в ту же переписку' if meta.get('mail_reply_to') or meta.get('mail_message_id') else 'новым письмом'
    await query.message.answer(f'📧 Подписанная заявка ушла на {to} (с {box}@{company.get("domain")}, {how}).')


async def other(query: CallbackQuery, state: FSMContext):
    """«📧 На другой адрес»: адреса, с которых нам недавно писали (ответ уйдёт в ту же переписку), или вписать свой."""
    from utils import bank_store
    seen, rows = set(), []
    for rid, r in reversed(list(bank_store.load('mail_replies').items())):
        addr = re.sub(r'.*<([^>]+)>.*', r'\1', r.get('to') or '').strip()
        if addr and addr not in seen and not company.is_ours(addr):
            seen.add(addr)
            rows.append((rid, addr))
        if len(rows) == 5:
            break
    m = InlineKeyboardMarkup(row_width=1)
    for rid, addr in rows:
        m.add(_btn(f'📧 {addr}', f'zvsg_r_{rid}'))
    m.add(_btn('✏️ Вписать адрес', 'zvsg_w'))
    zid = (await state.get_data()).get('zv')
    await query.message.answer('Куда отправить подписанную заявку?', reply_markup=_tag(m, zid))


async def pick_addr(query: CallbackQuery, state: FSMContext):
    from utils import bank_store
    zid = (await state.get_data()).get('zv')
    r = bank_store.load('mail_replies').get(query.data[len('zvsg_r_'):]) or {}
    addr = re.sub(r'.*<([^>]+)>.*', r'\1', r.get('to') or '').strip()
    if not zid or not addr:
        await query.message.answer('Не нашёл адрес — впишите его.')
        return
    store.save(zid, mail_to=addr, mail_message_id=r.get('message_id', ''), mail_box=r.get('box', ''),
               mail_subject=r.get('subject', ''))  # ответом в ту же переписку
    await query.message.edit_reply_markup(reply_markup=None)
    await send_back(query, state)


async def ask_addr(query: CallbackQuery, state: FSMContext):
    await state.set_state('zvsg_addr')
    await query.message.answer('Напишите адрес почты заказчика.')


async def got_addr(message, state: FSMContext):
    addr = (message.text or '').strip()
    zid = (await state.get_data()).get('zv')
    await state.reset_state(with_data=False)
    if not re.fullmatch(r'[\w.+-]+@[\w-]+(\.[\w-]+)+', addr) or not zid:
        await message.answer('Это не похоже на адрес почты. Нажмите «📧 На другой адрес» ещё раз.')
        return
    store.save(zid, mail_to=addr)

    class _Q:  # send_back ждёт нажатие кнопки — отвечаем в тот же чат
        def __init__(self, msg):
            self.message = msg
    await send_back(_Q(message), state)


async def ok(query: CallbackQuery):
    await query.message.edit_reply_markup(reply_markup=None)


def register_zayavka_sign(dp: Dispatcher):
    dp.register_callback_query_handler(sign, lambda c: c.data == 'zv_sign', state='*')
    dp.register_callback_query_handler(send_back, lambda c: c.data == 'zvsg_mail', state='*')
    dp.register_callback_query_handler(ok, lambda c: c.data == 'zvsg_ok', state='*')
    dp.register_callback_query_handler(other, lambda c: c.data == 'zvsg_other', state='*')
    dp.register_callback_query_handler(pick_addr, lambda c: c.data.startswith('zvsg_r_'), state='*')
    dp.register_callback_query_handler(ask_addr, lambda c: c.data == 'zvsg_w', state='*')
    dp.register_message_handler(got_addr, state='zvsg_addr')
