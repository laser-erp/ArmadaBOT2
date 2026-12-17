"""Раз в 5 минут — новые письма в ящике заявок (utils/mailbox.py): каждое вложение разбираем сами.
Заявка → карточка админу «📧 Новая заявка из почты» с выбором водителя (дальше всё как при пересылке файла);
карточка предприятия / договор → реквизиты в «Заказчики»; остальное — коротко «не заявка»."""
import datetime
import logging
import os
import shutil

from aiogram import Dispatcher

import config
from utils import bank_store, zayavka_store as store
from utils.busy import run

DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), 'files', 'mail')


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


from handlers.admin.mail_relearn import _relearn  # noqa: E402  (1.12: вынесено без изменений)


from utils.mail_own import decor as _decor, own as _own  # noqa: E402  (4.12: вынесено — файл > 200 строк)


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


async def check_job(bot):
    from utils import mailbox
    from handlers.admin.mail_check import reload_config
    reload_config()  # 30.11: новый пароль в config.py подхватывается без перезапуска
    os.makedirs(DIR, exist_ok=True)
    try:
        await _relearn(bot)  # 30.11: после доучивания — отложенные документы заново
    except Exception:
        logging.exception('Почта: повторное распознавание')
    for box in mailbox.boxes():  # info@ и buh@
        await _check_box(bot, box)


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
    from utils.mail_kind import handle as by_kind  # 7.12: счёт поставщика, уведомление, чек, реклама — не заявки
    if await by_kind(_Admins(bot), letter):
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


async def _check_box(bot, box):
    """Проверить ящик. 16.12 (аудит 1.13): разбираем ВСЕ новые письма пачками по 20; last_uid сохраняем только
    ПОСЛЕ разбора пачки (сбой/исключение не теряет остаток). Ошибка в одном письме не отменяет остальные."""
    from utils import mailbox
    user = box[1]
    from utils import mail_proc
    all_st = bank_store.load('mail')
    st = all_st.get(user, {})
    pending, announced, batches = st.get('last_uid'), False, 0
    while True:
        try:
            # 14.12: чтение и разбор письма — в отдельном процессе с таймаутом: «плохое» письмо больше не вешает бота
            res = await mail_proc.fetch_new(box, pending, DIR, timeout=120)
            if res.get('timeout'):
                stuck = res.get('stuck_uid')
                if stuck is not None:
                    all_st = bank_store.load('mail')
                    all_st[user] = {**all_st.get(user, {}), 'last_uid': stuck, 'fails': 0}
                    bank_store.save('mail', all_st)
                    logging.error('Почта: письмо uid %s не разобралось за 2 мин — пропустил', stuck)
                    await _Admins(bot).answer(
                        f'📧 Письмо из почты {user} (uid {stuck}) не разобралось за 2 минуты — пропустил его, '
                        'чтобы бот не завис. Откройте ящик и посмотрите вручную.')
                    return
                raise TimeoutError('mail fetch timeout')
            if res.get('error'):
                raise RuntimeError(res['error'])
            last, letters = res['last'], res['letters']
        except Exception as e:
            fails = st.get('fails', 0) + 1  # 1.12: сервер почты ночью/утром иногда не отвечает 1–2 раза — это не повод писать
            if isinstance(e, (TimeoutError, OSError)) and fails < 4:
                logging.warning('Почта: %s не ответила (%s), попытка %s — проверю через 5 мин', user, type(e).__name__, fails)
            else:
                logging.exception('Почта: не зашли в ящик %s', user)
            all_st = bank_store.load('mail')
            all_st[user] = {**st, 'fails': fails}
            today = datetime.date.today().isoformat()
            if fails >= 4 and st.get('error_day') != today:  # ~20 мин подряд не работает — сообщить, раз в день
                all_st[user]['error_day'] = today
                await _Admins(bot).answer(f'📧 Почта {user} не отвечает уже ~20 минут: {str(e)[:150]}. '
                                          'Письма не пропадут — прочитаю, как только почта заработает.')
            bank_store.save('mail', all_st)
            return
        if not announced:  # 30.11: была ошибка входа — сказать, что почта снова работает (только если писали о сбое)
            announced = True
            if st.get('error_day'):
                await _Admins(bot).answer(f'✅ Почта {user} снова работает — письма читаю.')
        if not letters:
            pending = last
            break
        if pending is not None and last <= pending:  # защита от повторной пачки (сбой/мок): не дублируем
            pending = last
            break
        for letter in letters:
            try:
                await _one(bot, letter, user)
            except Exception:
                logging.exception('Почта: письмо uid %s из %s не разобралось', letter.get('uid'), user)
                await _Admins(bot).answer(
                    f'📧 Письмо из почты {user} (uid {letter.get("uid")}) не разобралось — пропустил его, '
                    'чтобы не потерять остальные. Откройте ящик и посмотрите вручную.')
        pending = last
        all_st = bank_store.load('mail')
        all_st[user] = {**all_st.get(user, {}), 'last_uid': pending, 'error_day': '', 'fails': 0}
        bank_store.save('mail', all_st)
        st = all_st[user]
        batches += 1
        # fetch_new отдаёт до 20 писем за раз; если пришло меньше 20 — новых больше нет, лишний заход не нужен
        if len(letters) < 20 or batches >= 100:  # не больше 2000 писем за один запуск
            break
    all_st = bank_store.load('mail')
    all_st[user] = {**all_st.get(user, {}), 'last_uid': pending, 'error_day': '', 'fails': 0}
    bank_store.save('mail', all_st)
