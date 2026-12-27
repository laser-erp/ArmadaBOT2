"""Что делать с письмом по ответу Армады: заявка → карточка как раньше, чек/счёт/прочее → уведомления.

Классификация и поля — из Армады (POST /doc-intake/email). Здесь только показ и прежние действия бота.
"""
import logging
import os
from datetime import datetime
from email.utils import parseaddr

from utils.busy import run
from handlers.admin.mail_armada_notify import _full_text, _info, _send_files

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _local_file(letter, res):
    files = letter.get('files') or []
    want = str(res.get('fileName') or '')
    for name, path in files:
        if name == want:
            return name, path
    if files:
        return files[0]
    d = os.path.join(ROOT, 'files', 'mail')
    os.makedirs(d, exist_ok=True)
    path = os.path.join(d, f"armada-mail-{letter.get('uid') or 'x'}.txt")
    with open(path, 'w', encoding='utf-8') as f:
        f.write(res.get('text') or letter.get('body') or letter.get('subject') or '')
    return 'письмо.txt', path


async def _enrich(letter, fields):
    """Переписка и контакты — как раньше (поля/вид уже из Армады)."""
    from utils import bank_store, mailbox, mail_body_fields
    try:
        thread = await run(mailbox.thread_bodies, letter)
    except Exception:
        thread = [letter.get('body') or '']
    thread_text = '\n\n'.join(x for x in thread if x)
    letter['thread_body'] = thread_text
    client_name = (bank_store.client(fields['inn']) or {}).get('name') or '' if fields.get('inn') else ''
    fields = mail_body_fields.enrich(fields, thread_text, client_name)
    who = parseaddr(letter.get('from') or '')[0].strip()
    if who and not fields.get('contact_name'):
        fields['contact_name'] = who
    date = fields.get('date')
    if isinstance(date, str) and date:
        for fmt in ('%Y-%m-%d', '%d.%m.%Y'):
            try:
                fields['date'] = datetime.strptime(date[:10], fmt).date()
                break
            except ValueError:
                continue
    return fields


async def _zayavka(admins, letter, res):
    from handlers.admin import mail_process
    fields = await _enrich(letter, dict(res.get('fields') or {}))
    name, path = _local_file(letter, res)
    await mail_process._zayavka(
        getattr(admins, 'bot', None), letter, name, path, res.get('text') or '',
        'armada:' + str(res.get('method') or 'mail'), fields)


async def _manual(admins, letter, res):
    """Армада: «похоже на заявку, но полей не хватает» — не создаём заявку сами, зовём разобрать в Армаде."""
    from utils.mail_sigimg import with_body
    fields = res.get('fields') or {}
    lines = []
    for key, label in (('customer', 'Заказчик'), ('load', 'Погрузка'), ('unload', 'Выгрузка'),
                       ('date', 'Дата'), ('cargo', 'Груз'), ('price', 'Ставка')):
        if fields.get(key):
            lines.append(f'{label}: {fields[key]}')
    text = ('📄 Похоже на заявку, но не хватает полей — разберите вручную в Армаде '
            '(Документы → Приём документов).\n'
            f"От: {letter.get('from')} «{letter.get('subject')}»")
    if lines:
        text += '\n' + '\n'.join(lines)
    text += '\n' + '\n'.join(_file_lines(letter, res))
    await admins.answer(with_body(letter, text))


def _file_lines(letter, res):
    mf = (res.get('item') or {}).get('mailFiles') or []
    out = []
    for i, (name, _path) in enumerate(letter.get('files') or []):
        label = ''
        if i < len(mf):
            label = mf[i].get('kindLabel') or mf[i].get('kind') or ''
        out.append(f'📎 {name} — {label or res.get("kindLabel") or "документ"}')
    return out or [f'📎 {res.get("fileName") or "файл"} — {res.get("kindLabel") or "документ"}']


async def _docs(admins, letter, res, who):
    from utils import mail_kind
    info = _info('docs', letter, res, who)
    await admins.answer(mail_kind.text_for(letter, info))
    await _send_files(admins, letter, 'docs', info)


async def _bill(admins, letter, res):
    from utils import mail_kind, supplier_bills
    info = _info('bill', letter, res)
    text = _full_text(letter, res)
    markup, extra, bid = None, '', None
    try:
        bid = await run(supplier_bills.new, letter, info, text)
    except Exception:
        logging.exception('Почта: счёт поставщика из Армады')
    if bid:
        rec = supplier_bills.get(bid)
        if rec.get('name'):
            info['who'] = rec['name']
        from handlers.admin.supplier_bill import markup as bill_markup
        markup = bill_markup(bid)
        extra = supplier_bills.lines(rec)
    else:
        extra = '\nПохоже на уведомление, а не счёт — в оплату не поставил.'
    await admins.answer(mail_kind.text_for(letter, info) + extra, **({'reply_markup': markup} if markup else {}))
    await _send_files(admins, letter, 'bill', info)


async def _receipt(admins, letter, res):
    from utils import mail_kind
    from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
    info = _info('receipt', letter, res)
    markup = InlineKeyboardMarkup().add(InlineKeyboardButton(text='💸 Внести в расходы', callback_data='expense_start'))
    await admins.answer(mail_kind.text_for(letter, info), reply_markup=markup)
    await _send_files(admins, letter, 'receipt', info)


async def _card(admins, letter, res):
    from handlers.admin import mail_process
    from handlers.admin.bank_card import try_card
    text = res.get('text') or ''
    handled = False
    if text:
        try:
            handled = await try_card(admins, text, dict(res.get('fields') or {}), mail_process._sender(letter))
        except Exception:
            logging.exception('Почта: карточка заказчика из Армады')
    if not handled:
        await _docs(admins, letter, res, res.get('kindLabel') or 'документ')


async def _other(admins, letter, res):
    files = letter.get('files') or []
    if not files:
        import utils.mail_spam as spam
        if not await run(spam.quiet, letter):
            from handlers.admin.mail_reply import notify
            await notify(getattr(admins, 'bot', None), letter, letter.get('box') or '')
        return
    kind = str(res.get('kind') or 'unknown')
    if kind == 'unknown':
        from handlers.admin import mail_process
        from handlers.admin.bank_card import try_card
        text = res.get('text') or ''
        if text:
            try:
                if await try_card(admins, text, dict(res.get('fields') or {}), mail_process._sender(letter)):
                    return
            except Exception:
                logging.exception('Почта: карточка из неизвестного письма')
        import utils.mail_spam as spam
        if await run(spam.quiet, letter):
            return
        try:
            from utils import learn_log
            learn_log.note('Документ из почты: ' + str(res.get('kindLabel') or kind),
                           f"{res.get('fileName')} от {letter.get('from')}: {(text or '')[:1200]}",
                           [p for _, p in files])
        except Exception:
            pass
    from utils.mail_sigimg import with_body
    text = f"📧 {letter.get('box') or ''}: письмо от {letter.get('from')} «{letter.get('subject')}»:\n" \
           + '\n'.join(_file_lines(letter, res))
    await admins.answer(with_body(letter, text))


async def apply_result(admins, letter, res):
    kind = str(res.get('kind') or 'unknown')
    if kind == 'zayavka':
        await _zayavka(admins, letter, res)
    elif kind == 'manual':
        await _manual(admins, letter, res)
    elif kind == 'data_carrier':
        await _docs(admins, letter, res, 'Данные перевозчика')
    elif kind == 'bill':
        await _bill(admins, letter, res)
    elif kind in ('receipt_shop', 'receipt_post'):
        await _receipt(admins, letter, res)
    elif kind in ('card', 'contract'):
        await _card(admins, letter, res)
    elif kind == 'own_card':
        await _docs(admins, letter, res, res.get('kindLabel') or 'карточка нашей организации')
    else:
        await _other(admins, letter, res)
