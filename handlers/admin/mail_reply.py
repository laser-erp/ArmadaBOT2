"""Ответ заказчика на счёт/акт (Евгений 25.11: «а если в ответ на счёт и акт напишут вопрос? как его увидим?»).
Письмо без вложений, которое отвечает на наше (по In-Reply-To/References или «Re: Счёт №…»), — админу в бот с текстом
и «✍️ Ответить»: ответ уходит письмом от buh@armada.sx в ту же переписку."""
import io
import re

from aiogram import Dispatcher
from aiogram.dispatcher import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton, Message

import config
from utils import bank_store
from utils.busy import run
from utils import company  # 1.12: данные своей компании (utils/company.py)


def is_reply(letter):
    sent = bank_store.load('mail_sent')
    if any(mid and mid in (letter.get('in_reply_to') or '') for mid in sent):
        return True
    return bool(re.match(r'(?i)\s*(re|ответ|отв)\s*:.*(сч[её]т|акт)\s*№', letter.get('subject') or ''))


async def notify(bot, letter, box):
    replies = bank_store.load('mail_replies')
    rid = str(len(replies) + 1)
    # 1.12 (Евгений: ответ «Ракеты» на «Данные перевозчика — водитель …» с адресом и контактом — сразу водителю)
    drv = re.search(r'водител\w*\s+([А-ЯЁ][а-яё]+\s+[А-ЯЁ]\.\s?[А-ЯЁ]\.?)', letter.get('subject') or '')
    replies[rid] = {'to': letter.get('reply_to') or letter['from'], 'subject': letter['subject'],
                    'message_id': letter.get('message_id', ''), 'box': box, 'from': letter['from'],
                    'body': letter.get('body') or '', 'driver': drv.group(1) if drv else ''}
    bank_store.save('mail_replies', replies)
    m = InlineKeyboardMarkup(row_width=1)
    from handlers.admin.post_addr import asked  # 1.12: ответ на наш запрос почтового адреса — не для водителя
    from handlers.admin.pay_ask_reply import _rec as pay_asked  # 2.12: и на вопрос о дате оплаты
    from handlers.admin.req_ask import asked as req_asked  # 9.12: и на запрос реквизитов
    if asked(letter) or pay_asked(letter) or req_asked(letter):
        drv = None
    from utils.llm_driver import decide  # 1.12: нейросеть (или правила) — есть ли в письме данные для водителя
    what, for_drv = await run(decide, letter.get('body') or '') if drv else ([], '')
    replies[rid]['driver_text'] = for_drv
    bank_store.save('mail_replies', replies)
    if drv and what:
        m.add(InlineKeyboardButton(text=f'🚛 Отправить водителю {drv.group(1)}', callback_data=f'mdr_{rid}'))
    m.add(InlineKeyboardButton(text='✍️ Ответить', callback_data=f'mre_{rid}'))
    topic = re.sub(r'(?i)^(re|ответ|отв)\s*:\s*', '', letter['subject'])
    text = f'✉️ Ответ на «{topic}»\nОт: {letter["from"]}\n\n«{letter.get("body") or "(без текста)"}»'
    try:  # 1.12: ответ на «✉️ Запросить почтовый адрес» — адрес в карточку заказчика
        from handlers.admin.post_addr import on_reply
        text += await run(on_reply, letter)
    except Exception:
        pass
    try:  # 9.12: ответ на «✉️ Запросить реквизиты» — реквизиты из текста в карточку заказчика
        from handlers.admin.req_ask import on_reply as req_reply
        text += await run(req_reply, letter)
    except Exception:
        pass
    try:  # 2.12: ответ на «на какую дату запланирована оплата?» — дата в календарь
        from handlers.admin.pay_ask_reply import on_reply as pay_reply
        extra, btns = await run(pay_reply, letter)
        text += extra
        for b in btns:
            m.add(b)
    except Exception:
        pass
    if drv and what:
        text += '\n\n🚛 Для водителя: ' + ', '.join(what)
        if for_drv and for_drv != (letter.get('body') or ''):  # нейросеть сократила — показать, что уйдёт водителю
            text += '\nВодителю уйдёт:\n' + for_drv
    for a in config.admin:
        await bot.send_message(a, text[:4000], reply_markup=m)


async def ask(query: CallbackQuery, state: FSMContext):
    rid = query.data[len('mre_'):]
    r = bank_store.load('mail_replies').get(rid)
    if not r:
        await query.message.answer('Письмо не найдено.')
        return
    await state.update_data(mre=rid)
    await state.set_state('mail_reply')
    box = 'info' if str(r.get('box', '')).startswith('info') else 'buh'
    await query.message.answer(f'Напишите ответ для {r["to"]} или пришлите файл/фото — уйдёт письмом от {box}@{company.get("domain")}. Файл можно с подписью.')


async def send(message: Message, state: FSMContext):
    from utils import mail_sign
    from utils import mailer
    rid = (await state.get_data()).get('mre')
    r = bank_store.load('mail_replies').get(rid)
    if not r or not mailer.enabled():
        await message.answer('Не получилось: нет письма или не настроена почта buh@.')
        return
    text = (message.text or message.caption or '').strip()
    files = []
    if message.document:
        buf = io.BytesIO()
        await message.document.download(destination_file=buf)
        files = [(message.document.file_name or 'document.pdf', buf.getvalue())]
    elif message.photo:
        pic = message.photo[-1]
        buf = io.BytesIO()
        await pic.download(destination_file=buf)
        files = [(f'photo-{pic.file_unique_id}.jpg', buf.getvalue())]
    if not text and not files:
        await message.answer('Напишите текст ответа или пришлите файл/фото.')
        return
    if files and not text:
        text = 'Документы во вложении.'
    subject = r['subject'] if re.match(r'(?i)\s*re\s*:', r['subject']) else 'Re: ' + r['subject']
    try:
        box = 'info' if str(r.get('box', '')).startswith('info') else 'buh'  # 1.12: отвечаем с того ящика, куда писали
        sign = mail_sign.info_text() if box == 'info' else None
        await run(mailer.send, r['to'], subject, mail_sign.add(text) if box == 'buh' else text + '\n\n--\n' + sign,
                  files, r['message_id'], None, sign, box)
    except Exception as e:
        await message.answer(f'❌ Не отправилось: {str(e)[:200]}')
        return
    await state.reset_state(with_data=False)
    await message.answer(f'📧 Ответ{" с вложением" if files else ""} отправлен: {r["to"]}')


def _surname(name):
    return (name or '').split()[0].lower().replace('ё', 'е') if name else ''


async def to_driver(query: CallbackQuery, db):
    """«🚛 Отправить водителю»: текст заказчика — водителю из темы письма («водитель Наволоцкий Е.Н.»)."""
    from utils.db_query import get_users
    r = bank_store.load('mail_replies').get(query.data[len('mdr_'):])
    if not r or not r.get('body'):
        await query.message.answer('Письмо не найдено.')
        return
    rider = next((u for u in await get_users(db) if _surname(u.username) == _surname(r.get('driver'))), None)
    if not rider:
        await query.message.answer(f'Не нашёл водителя «{r.get("driver")}» в списке водителей бота.')
        return
    sender = re.sub(r'\s*<[^>]+>', '', r.get('from') or '').strip() or 'заказчика'
    await query.bot.send_message(rider.user_id, f'🚛 От заказчика ({sender}):\n\n{r.get("driver_text") or r["body"]}'[:4000])
    await query.message.edit_reply_markup(reply_markup=None)
    await query.message.answer(f'✅ Отправлено водителю {rider.username}.')


def register_mail_reply(dp: Dispatcher):
    dp.register_callback_query_handler(ask, lambda c: c.data.startswith('mre_'), state='*')
    dp.register_callback_query_handler(to_driver, lambda c: c.data.startswith('mdr_'), state='*')
    dp.register_message_handler(send, state='mail_reply', content_types=['text', 'document', 'photo'])
