"""Разбор одного письма из ящика заявок (вынесено из mail_watch 27.12.2026):
new='_zayavka'/'_one' не влезали в лимит 200 строк файла). Вид/поля письма — из Армады (mail_armada), старый путь — фолбэк."""
import logging
import os
import shutil

from aiogram import Dispatcher

import config
from utils import bank_store, zayavka_store as store
from utils.busy import run
from utils.mail_own import decor as _decor, own as _own


class _Admins:
    """Как message.answer, но всем админам (для try_card)."""
    def __init__(self, bot):
        self.bot = bot

    async def answer(self, text, **kw):
        for a in config.admin:
            try:
                await self.bot.send_message(a, text, **kw)
            except Exception:  # сбой одного админа не должен рвать разбор пачки писем
                logging.exception('Почта: не написали админу %s', a)


def _sender(letter):
    """Почта, с которой пришло письмо (Reply-To, иначе From) — контактная почта заказчика (Евгений 30.11).
    Наши ящики (@armada.sx) — не заказчик: пустая строка."""
    from email.utils import parseaddr
    addr = parseaddr(letter.get('reply_to') or letter.get('from') or '')[1].lower()
    from utils import company
    return '' if not addr or company.is_ours(addr) else addr


async def _zayavka(bot, letter, name, path, text, how, fields, mark=''):
    from handlers.admin.zayavka import summary, _btn
    from aiogram.types import InlineKeyboardMarkup
    from utils.db_query import get_users
    from utils.zayavka_resend import digest
    zid = store.new()
    src = store.path(zid, 'src' + os.path.splitext(name)[1].lower())
    shutil.copy(path, src)
    fields['date'] = fields['date'].strftime('%d.%m.%Y') if fields.get('date') else ''
    from utils import zayavka_history  # 16.12: контакты/адреса/ставка — из прошлой заявки этого же заказчика
    fields, cached = zayavka_history.fill(fields, zid)
    bank_store.remember_name(fields.get('customer'), fields.get('inn'))  # 30.11: заказчик — по ИНН
    if fields.get('inn') and _sender(letter):  # 30.11: почта заказчика — с которой пришла заявка
        bank_store.save_client(fields['inn'], email=_sender(letter), **({'name': fields['customer']}
                               if fields.get('customer') and not bank_store.client(fields['inn']).get('name') else {}))
    from utils.zayavka_req import remember  # 30.11: реквизиты и почтовый адрес из заявки — в карточку заказчика
    await run(remember, text, fields)
    meta = store.save(zid, src=src, src_hash=digest(src), how=how, text=text, fields=fields, extra=[],
                      mail_from=letter['from'], mail_subject=letter['subject'], mail_box=letter.get('box', ''),
                      mail_reply_to=_sender(letter), mail_message_id=letter.get('message_id', ''),
                      mail_contact=__import__('utils.mail_contact').mail_contact.line(letter.get('body')),
                      mail_body=letter.get('thread_body') or letter.get('body') or '')  # 17.12: переписка — для разбора/дополнения заявки
    from utils.zayavka_glue import glue  # 1.12: заказ по этой заявке уже идёт/закрыт — привязать
    glued = await glue(bot, zid, meta)
    try:  # 17.12: черновик этой заявки — в АРМАДУ (если ещё не привязана к заказу)
        from utils import armada_sync
        armada_sync.push_request_draft_bg(zid)
    except Exception:
        logging.exception('АРМАДА: черновик новой заявки %s', zid)
    async with bot['session_factory']() as db:
        riders = await get_users(db)
    m = InlineKeyboardMarkup(row_width=2)
    m.add(*[_btn(f'👤 {r.username}', f'zv_r_{r.user_id}') for r in riders])
    m.row(_btn('✍️ Подписать заявку', 'zv_sign'), _btn('🧾 Счёт / акт', 'bk_z'))  # 30.11
    m.row(_btn('📎 К заказу', 'zv_link'))  # 11.12: привязать заявку к заказу
    m.add(_btn('🚫 Отмена', 'zv_cancel'))
    __import__('handlers.admin.post_addr').admin.post_addr.add(m, fields.get('inn'), store.load(zid).get('track_id') or '')
    from middlewares.zv_tag import tag  # 1.12: кнопки помнят свою заявку
    tag(m, zid)
    dp = Dispatcher.get_current()
    for a in config.admin:
        if dp:  # кнопки «👤 водитель» работают с заявкой из «zv» — как после пересылки файла
            await dp.current_state(chat=a, user=a).update_data(zv=zid)
        await bot.send_message(a, f'📧 Новая заявка из почты ({letter.get("box", "")})\nОт: {letter["from"]}'
                                  + (f'\nЛогист: {meta["mail_contact"]}' if meta.get('mail_contact') else '')
                                  + f'\nТема: {letter["subject"]}{mark}\n\n'
                                  + summary(meta) + ('\n\n' + zayavka_history.note(cached) if cached else '')
                                  + ('\n\n' + glued if glued else '\n\nКому отправить?'),
                               reply_markup=m)


async def _pochta(bot, letter):
    from utils.pochta_token import from_letter
    text = await run(from_letter, letter)
    if text:
        await _Admins(bot).answer(text)
    return bool(text)


def _drop(letter):
    for _, path in letter['files']:
        try:
            os.remove(path)
        except OSError:
            pass


async def _one(bot, letter, user):
    """Одно письмо из ящика (бывшее тело цикла): заявка / карточка / ответ / реклама. Исключение здесь не должно
    терять остальные письма пачки — его ловит _check_box и сообщает админам."""
    from handlers.admin.bank_card import try_card
    from utils.zayavka_read import read
    from handlers.admin.mail_reply import is_reply, notify
    if letter.get('full') and await _pochta(bot, letter):  # 1.12: письмо с токеном API Почты
        return
    if is_reply(letter):  # 4.12 (ответ «ВетерЭкспресс»): наш logo.png в цитате — не документ
        letter['files'] = [(n, p) for n, p in letter['files'] if not _decor(n, p)]
    if not letter['files'] and is_reply(letter):  # 25.11: вопрос заказчика в ответ на счёт/акт
        try:  # 17.12: письмо из переписки может дополнять уже созданную заявку (контакт на выгрузке, время, маршрут)
            if not _own(letter):
                from utils import mail_thread_update
                upd = await run(mail_thread_update.apply, letter)
                if upd and upd.get('changed'):
                    logging.info('Заявка %s дополнена из переписки: %s', upd.get('zid'), ', '.join(upd.get('fields') or []))
        except Exception:
            logging.exception('Почта: дополнение заявки из переписки')
        await notify(bot, letter, user)
        return
    if _own(letter):  # 26.11: наша же копия письма со счётом (Bcc себе) — не заявка и не карточка заказчика
        _drop(letter)
        return
    from handlers.admin.mail_armada import handle as by_armada  # 27.12: вид/поля письма — из Армады (doc-intake/email); mail_kind — только фолбэк
    if await by_armada(_Admins(bot), letter):
        _drop(letter)
        return
    from utils.mail_sigimg import strip, with_body  # 9.12: картинки подписи — не документы
    strip(letter)
    if not letter['files']:  # 3.12: письмо без вложений и не ответ на наше (Лунев: «Оплата до 08.12…») — молча пропадало
        if not await run(__import__('utils.mail_spam').mail_spam.quiet, letter):
            await notify(bot, letter, user)
        _drop(letter)
        return
    skipped, zs = [], []
    letter['box'] = user
    from utils.doc_kind import kind
    for name, path in letter['files']:
        try:
            text, how, fields = await run(read, path)
        except Exception:
            skipped.append(f'{name} — не прочитал')
            from utils.learn_log import note
            note('Не прочитал файл из почты', f'{name} от {letter.get("from")}', [path])
            continue
        k, title = kind(text, fields)
        if k == 'zayavka':  # 30.11: одна заявка в Word и PDF — берём ту, где бот нашёл больше пунктов
            zs.append((name, path, text, how, fields))
        elif k in ('card', 'contract', 'unknown') and await try_card(_Admins(bot), text, fields, _sender(letter)):
            pass  # карточка/договор заказчика — реквизиты записаны
        else:  # 30.11 (Евгений: «понимать, какие мне присылают документы») — назвать, что пришло
            skipped.append(f'{name} — {title}')
            if k not in ('receipt_post',):
                if k == 'unknown':
                    from utils import relearn
                    relearn.add(path, name, letter, k, [])
                from utils.learn_log import note
                note(f'Документ из почты: {title}', f'{name} от {letter.get("from")}:\n{(text or "")[:1200]}', [path])
    if zs:
        from utils.zayavka_read import _missing
        name, path, text, how, fields = min(zs, key=lambda z: len(_missing(z[4])))
        # 17.12: переписка (не только вложение и последнее письмо) — заказчик дописывает заявку
        # в соседнем письме без вложения: подача 8:00, маршрут, требования, подпись.
        from utils import mailbox, mail_body_fields
        try:
            thread = await run(mailbox.thread_bodies, letter)
        except Exception:
            thread = [letter.get('body') or '']
        thread_text = '\n\n'.join(x for x in thread if x)
        letter['thread_body'] = thread_text
        client_name = ''
        if fields.get('inn'):
            client_name = (bank_store.client(fields['inn']) or {}).get('name') or ''
        fields = mail_body_fields.enrich(fields, thread_text, client_name)
        try:
            from email.utils import parseaddr
            who = parseaddr(letter.get('from') or '')[0].strip()
            if who and not fields.get('contact_name'):
                fields['contact_name'] = who
        except Exception:
            pass
        if _missing(fields):  # 30.11: журнал для Claude — что не нашёл в заявке из почты (с файлом)
            from utils import relearn  # и отложить: после доучивания бот прочитает заново
            relearn.add(path, name, letter, 'zayavka', _missing(fields))
            from utils.learn_log import note
            note('Заявка из почты: не нашёл ' + ', '.join(_missing(fields)),
                 f'{name} ({how}) от {letter.get("from")}:\n{(text or "")[:1300]}', [path])
        await _zayavka(bot, letter, name, path, text, how, fields)
        skipped += [f'{z[0]} — та же заявка (взял {name})' for z in zs if z[0] != name]
    if skipped and not zs and await run(__import__('utils.mail_spam').mail_spam.quiet, letter):  # 1.12: рассылка от незнакомого — в журнал, не в чат
        skipped = []
    if skipped:
        await _Admins(bot).answer(with_body(letter, f'📧 {user}: письмо от {letter["from"]} «{letter["subject"]}»:\n'
                                            + '\n'.join(f'📎 {x}' for x in skipped)))
    _drop(letter)
