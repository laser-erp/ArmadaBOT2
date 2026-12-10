"""Документы в мессенджеры (Евгений 7.12, «а и б делай»): у всех документов — «📲 Файлы сюда» (переслать самому
в WhatsApp/Telegram/Viber) и «💬 Заказчику в Telegram/MAX» (если заказчик открыл ссылку-приглашение; иначе — ссылки).
Виды: pk — «Данные перевозчика», od — документы заказа №, zv — подписанная заявка, bk — счёт и акт."""
import io
import logging
import os

from aiogram import Dispatcher
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, InputFile, Message

import config
from utils import bank_store, company, customer_chat as cc
from utils.busy import run
from utils import back_btn


def _b(text, data):
    return InlineKeyboardButton(text=text, callback_data=data)


def buttons(kind, ref):
    """Две кнопки — добавить в любое меню документов."""
    return [_b('📲 Файлы сюда (переслать в мессенджер)', f'dsh_h_{kind}_{ref}'),
            _b('💬 Заказчику в Telegram/MAX', f'dsh_c_{kind}_{ref}')]


def _bank_files(key):
    from utils import pdf_brand, tochka
    doc, code = bank_store.load('docs').get(key, {}), bank_store.load('state').get('code')
    out = []
    for k, title in (('bill', 'Счёт'), ('act', 'Акт')):
        if doc.get(k):
            out.append((f'{title} №{doc.get("bill_no", "")} {company.get("file_name")}.pdf',
                        pdf_brand.apply(tochka.pdf(k, code, doc[k]), k)))
    return out


def files(kind, ref):
    """→ (название для заказчика, [(имя, байты)], ИНН заказчика или '')."""
    from utils import zayavka_store as zs, zayavka_queue as zq
    if kind == 'pk':
        from utils import pack_store
        return 'Данные перевозчика', [(n, open(p, 'rb').read()) for n, p in pack_store.letter()[4]], ''
    if kind == 'od':
        folder = os.path.join('files', str(ref))
        paths = [os.path.join(folder, f) for f in sorted(os.listdir(folder))] if os.path.isdir(folder) else []
        inn = ((zq.for_track(ref)[1] or {}).get('fields') or {}).get('inn', '')
        return f'Документы по перевозке (заказ №{ref})', [(f'Заказ {ref} — документ {i + 1}{os.path.splitext(p)[1]}',
                                                           open(p, 'rb').read()) for i, p in enumerate(paths)], inn
    if kind == 'zv':
        meta = zs.load(ref)
        p = meta.get('signed') or ''
        f = meta.get('fields') or {}
        name = f'Заявка {f.get("date", "")} подписана {company.get("file_name")}{os.path.splitext(p)[1]}'.replace('  ', ' ')
        return 'Подписанная договор-заявка', ([(name, open(p, 'rb').read())] if p and os.path.exists(p) else []), f.get('inn', '')
    if kind == 'bk':
        doc = bank_store.load('docs').get(ref, {})
        return f'Счёт и акт №{doc.get("bill_no", "")}', _bank_files(ref), doc.get('inn', '')
    return '', [], ''


async def here(query: CallbackQuery):
    _, _, kind, ref = query.data.split('_', 3)
    try:
        title, got, _ = await run(files, kind, ref)
    except Exception as e:
        await query.message.answer(f'❌ Не получилось: {str(e)[:200]}')
        return
    for name, data in got:
        await query.message.answer_document(InputFile(io.BytesIO(data), filename=name))
    await query.message.answer(f'📲 {len(got)} файл(а) выше. Нажмите на файл → «Переслать» (или «Поделиться») → '
                               'нужный мессенджер.' if got else 'Файлов нет.')


async def _invite(message, inn):
    me = await message.bot.get_me()
    max_user = ''
    try:
        from maxbot import api
        if api.token():
            max_user = ((await api.me()) or {}).get('username') or ''
    except Exception:
        logging.warning('MAX: имя бота для ссылки', exc_info=True)
    rows = cc.links(inn, me.username, max_user)
    name = bank_store.client(inn).get('name') or 'заказчик'
    text = (f'Добрый день! Документы по перевозкам от {company.get("name")} можем присылать вам в мессенджер. '
            'Откройте ссылку и нажмите «Начать»:\n' + '\n'.join(f'{m}: {u}' for m, u in rows))
    await message.answer(f'💬 {name} ещё не открыл чат с ботом. Перешлите ему это сообщение (почтой, WhatsApp, '
                         'Telegram) — когда откроет, документы можно будет отправлять ему кнопкой:')
    await message.answer(text, disable_web_page_preview=True)


async def to_customer(query: CallbackQuery):
    _, _, kind, ref = query.data.split('_', 3)
    title, got, inn = await run(files, kind, ref)
    if not inn:  # «Данные перевозчика» — выбрать заказчика из тех, кто в чате с ботом
        rows = cc.linked()
        m = InlineKeyboardMarkup(row_width=1).add(*[_b(f'💬 {n}', f'dsh_p_{kind}_{ref}_{i}') for i, n in rows])
        await query.message.answer('Кому отправить?' if rows else 'Пока ни один заказчик не открыл чат с ботом. '
                                   'Ссылку-приглашение даёт эта же кнопка у счёта, акта или заявки заказчика.',
                                   reply_markup=back_btn.add(m) if rows else None)
        return
    await _send(query, inn, title, got)


async def picked(query: CallbackQuery):
    _, _, kind, ref, inn = query.data.split('_', 4)
    title, got, _ = await run(files, kind, ref)
    await _send(query, inn, title, got)


async def _send(query, inn, title, got):
    vids = cc.chats(inn)
    if not vids:
        await _invite(query.message, inn)
        return
    if not got:
        await query.message.answer('Файлов нет.')
        return
    for vid in vids:
        await query.bot.send_message(vid, f'📄 {company.get("name")}: {title}')
        for name, data in got:
            await query.bot.send_document(vid, InputFile(io.BytesIO(data), filename=name))
    await query.message.answer(f'💬 Отправил заказчику в мессенджер: {title} ({len(got)} файл.).')


async def start_link(message: Message):
    """Заказчик открыл ссылку-приглашение (/start c_<ИНН>)."""
    inn = (message.get_args() or '')[len(cc.PREFIX):]
    if not inn.isdigit():
        return
    name = message.from_user.full_name
    cc.link(inn, message.from_user.id, name)
    await message.answer(f'Здравствуйте! Сюда {company.get("name")} будет присылать документы по перевозкам: заявки, '
                         'счета, акты. Можно писать и сюда — сообщение получит директор.')
    for a in config.admin:
        await message.bot.send_message(a, f'💬 {bank_store.client(inn).get("name") or inn}: {name} открыл чат с ботом — '
                                          'документы можно отправлять ему в мессенджер.')


async def from_customer(message: Message):
    """Заказчик написал боту — директору."""
    inn = cc.inn_of(message.from_user.id)
    for a in config.admin:
        await message.bot.send_message(a, f'💬 Заказчик {bank_store.client(inn).get("name") or inn} '
                                          f'({message.from_user.full_name}) пишет в мессенджер:\n{message.text or message.caption or "(файл)"}')
        if (message.document or message.photo) and message.from_user.id < 10 ** 15:  # Telegram — переслать файл
            await message.forward(a)
    await message.answer('Передал директору, спасибо!')


def register_doc_share(dp: Dispatcher):
    admin = lambda c: c.from_user.id in config.admin  # noqa: E731
    dp.register_callback_query_handler(here, lambda c: admin(c) and c.data.startswith('dsh_h_'), state='*')
    dp.register_callback_query_handler(to_customer, lambda c: admin(c) and c.data.startswith('dsh_c_'), state='*')
    dp.register_callback_query_handler(picked, lambda c: admin(c) and c.data.startswith('dsh_p_'), state='*')
    dp.register_message_handler(start_link, lambda m: (m.get_args() or '').startswith(cc.PREFIX), commands=['start'], state='*')
    dp.register_message_handler(from_customer, lambda m: m.from_user.id not in config.admin and bool(cc.inn_of(m.from_user.id)),
                                content_types=['text', 'document', 'photo'], state='*')
