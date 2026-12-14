"""📄 Отправить договор заказчику на согласование (Евгений 14.12: «из бота отправить АртДекору договор на согласование»).

Договор собран по шаблону АРМАДА (фирменный стиль) и лежит в files/contracts/<ИНН>.pdf + <ИНН>.json
(номер, дата, срок, оплата, тема). Письмо — в фирменном стиле (utils/mail_html) с PDF во вложении;
отправка — только по кнопке «📄 Отправить договор» или команде /dogovor (админ).
Полуавтомат: после согласования заказчик отвечает на письмо («Согласовано» / замечания), договор
отправляется на подпись УКЭП в ЭДО вручную; АРМАДА/статусы — следующий этап."""
import json
import logging
import os
from datetime import date

from aiogram import Dispatcher
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

import config
from utils import bank_store, company, mail_sign, mailer
from utils.busy import run

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DIR = os.path.join(ROOT, 'files', 'contracts')


def _path(inn):
    return os.path.join(DIR, str(inn) + '.json')


def meta(inn):
    """Данные договора заказчика (файл рядом с PDF). Нет файла — договора нет."""
    try:
        with open(_path(inn), encoding='utf-8') as f:
            d = json.load(f)
    except (OSError, ValueError):
        return None
    return d if isinstance(d, dict) and d.get('pdf') else None


def pdf_path(inn):
    m = meta(inn) or {}
    p = os.path.join(DIR, str(m.get('pdf') or ''))
    return p if m.get('pdf') and os.path.exists(p) else ''


def all_contracts():
    """[(inn, meta)] — все заказчики, для которых договор подготовлен."""
    out = []
    if not os.path.isdir(DIR):
        return out
    for name in sorted(os.listdir(DIR)):
        if not name.endswith('.json'):
            continue
        inn = name[:-5]
        m = meta(inn)
        if m:
            out.append((inn, m))
    return out


def ru(iso):
    """2026-12-14 → 14.12.2026."""
    s = str(iso or '').strip()
    return f'{s[8:10]}.{s[5:7]}.{s[:4]}' if len(s) >= 10 and s[4] == '-' else s


def num_text(m):
    n = str(m.get('number') or '').strip()
    return f'№ {n}' if n and n.lower() not in ('б/н', 'б/н.', 'b/n') else '№ б/н'


def subject(m):
    return (f'{m.get("subject") or "Договор перевозки грузов"} {num_text(m)} от {ru(m.get("date"))} '
            f'— на согласование')


def add(markup, inn):
    """Кнопка в карточке заявки/заказчика: отправить договор на согласование (если договор есть и есть почта)."""
    if inn and meta(inn) and bank_store.client(inn).get('email'):
        markup.add(InlineKeyboardButton(text='📄 Отправить договор', callback_data=f'cs_{inn}'))
    return markup


def build(inn, m):
    """→ (to, тема, текст, вступление, [строки], окончание)."""
    c = bank_store.client(inn)
    to = str(c.get('email') or '').strip()
    name = c.get('name') or m.get('customer') or 'заказчик'
    who = f'{company.get("name")} — Перевозчик, {name} — Заказчик'
    about = []
    if m.get('valid_until'):
        about.append(f'Срок действия: с {ru(m.get("date"))} по {ru(m.get("valid_until"))}'
                     + (' (автопродление на следующий год)' if m.get('autorenew', True) else ''))
    if m.get('payment'):
        about.append(f'Оплата: {m.get("payment")}')
    about.append('Подписание: УКЭП в системе ЭДО (без бумаги)' if m.get('edo', True) else 'Подписание: по договорённости')
    subj = str(m.get('subject') or 'Договор перевозки грузов')
    subj_low = subj[:1].lower() + subj[1:]
    intro = (f'Добрый день!\n\nНаправляем на согласование {subj_low} {num_text(m)} '
             f'от {ru(m.get("date"))} ({who}). Просим рассмотреть и ответить на это письмо: '
             '«Согласовано» — или прислать замечания и правки.')
    items = [f'{m.get("subject") or "Договор перевозки грузов"} {num_text(m)} от {ru(m.get("date"))} — PDF во вложении'] + about
    outro = 'После согласования направим договор на подпись УКЭП в системе ЭДО. Спасибо!'
    text = intro + '\n' + ''.join(f'\n  📎 {x}' for x in items) + '\n\n' + outro
    return to, subject(m), text, intro, items, outro


def send(inn):
    """Отправить договор на согласование. → (to, тема, message-id). Бросает исключение, если не ушло."""
    m = meta(inn)
    if not m:
        raise RuntimeError('договор не подготовлен (нет files/contracts/%s.json)' % inn)
    p = pdf_path(inn)
    if not p:
        raise RuntimeError('нет файла договора %s' % (m.get('pdf') or ''))
    to, subj, text, intro, items, outro = build(inn, m)
    if not to:
        raise RuntimeError('у заказчика не указана почта')
    with open(p, 'rb') as f:
        data = f.read()
    fname = m.get('file') or os.path.basename(p)
    mid = mailer.send(to, subj, text + '\n\n--\n' + mail_sign.info_text(), [(fname, data)], '',
                      (intro, items, outro), mail_sign.info_text(), 'info')
    sent = bank_store.load('contracts_sent')
    sent[str(inn)] = {'to': to, 'subject': subj, 'message_id': mid, 'at': date.today().isoformat()}
    bank_store.save('contracts_sent', sent)
    return to, subj, mid


async def cmd(message: Message):
    """/dogovor [ИНН] — выбрать заказчика и отправить договор на согласование."""
    if message.from_user.id not in config.admin:
        return
    arg = (message.get_args() or '').strip()
    rows = all_contracts()
    if arg:
        rows = [(i, m) for i, m in rows if arg in i or arg.lower() in str(bank_store.client(i).get('name') or '').lower()]
    if not rows:
        await message.answer('Договоры не найдены. Подготовьте договор в карточке заказчика (/dogovor <ИНН>).')
        return
    sent = bank_store.load('contracts_sent')
    m = InlineKeyboardMarkup(row_width=1)
    for inn, meta_ in rows[:10]:
        name = bank_store.client(inn).get('name') or meta_.get('customer') or inn
        email = bank_store.client(inn).get('email') or ''
        mark = '✅ ' if sent.get(str(inn)) else ''
        m.add(InlineKeyboardButton(
            text=f'{mark}📄 {name} · {num_text(meta_)} от {ru(meta_.get("date"))}'[:64],
            callback_data=f'cs_{inn}'))
    await message.answer('Кому отправить договор на согласование?', reply_markup=m)


async def open_cb(query: CallbackQuery, state=None):
    """Нажали «📄 Отправить договор» — отправляем (только админ)."""
    if query.from_user.id not in config.admin:
        return
    inn = (query.data or '')[3:]
    m = meta(inn)
    if not m:
        await query.message.answer('Договор для этого заказчика не подготовлен.')
        return
    to = str(bank_store.client(inn).get('email') or '').strip()
    if not to:
        await query.message.answer('У заказчика не указана почта — сначала «➕ Почта заказчика».')
        return
    try:
        await query.message.edit_reply_markup(reply_markup=None)
    except Exception:
        pass
    await query.message.answer(f'📄 Отправляю договор {num_text(m)} от {ru(m.get("date"))} на согласование: {to}…')
    try:
        to, subj, _mid = await run(send, inn)
    except Exception as e:
        logging.exception('Договор: не отправился')
        await query.message.answer(f'❌ Договор не отправился: {str(e)[:200]}')
        return
    name = bank_store.client(inn).get('name') or inn
    await query.message.answer(
        f'📄 Договор отправлен на согласование.\nКому: {name} <{to}>\nТема: {subj}\n'
        'Копия письма — в info@armada.sx. Ответ заказчика придёт на почту: «Согласовано» или замечания.')


def register_contract_send(dp: Dispatcher):
    dp.register_callback_query_handler(open_cb, lambda c: (c.data or '').startswith('cs_'), state='*')
    dp.register_message_handler(cmd, lambda m: m.from_user.id in config.admin, commands=['dogovor'], state='*')
