"""«Письмо прибыло в отделение / ожидает адресата» → заказчику письмо автоматически
(Евгений 16.12: «бот отправлял Мирончуку сообщения, что письма прибыли в отделение?» → «1, 2»:
1 — авто-уведомление при прибытии, 2 — отправить Мирончуку сейчас).
Один раз на трек; только на адрес, в котором уверены (как «Неудачная попытка»: откуда заявка / адрес из заявки /
карточка заказчика); в письме — отделение (индекс, для 197348 — адрес), трек и ссылка на отслеживание."""
import datetime
import logging

from utils.busy import run

SURE = ('откуда пришла заявка', 'адрес из заявки', 'карточка заказчика')
# 16.12: проверенный адрес отделения 197348 (СПб, Богатырский пр-кт, 8, лит. А) — для писем Мирончуку
INDEX_ADDR = {'197348': 'Санкт-Петербург, Богатырский пр-кт, д. 8, лит. А'}


def _place(index=''):
    if not index:
        return 'в отделении почтовой связи по вашему адресу'
    addr = INDEX_ADDR.get(str(index))
    return f'в отделении почтовой связи {index}' + (f' ({addr})' if addr else '')


def body(track, index=''):
    """(intro, items, outro, текст) — письмо заказчику по одному отправлению."""
    place = _place(index)
    intro = ('Добрый день!\n\nЗаказное письмо с оригиналами документов (Почта России) прибыло в отделение и ожидает '
             f'получения: {place}. При себе нужен документ, удостоверяющий личность, и доверенность организации. '
             'Срок хранения — около 30 дней, затем письмо вернётся к нам.')
    items = [f'Трек-номер: {track}']
    outro = ('Просим получить письмо в отделении. Если оно вернётся отправителю, повторную отправку мы будем вынуждены '
             'выполнить за ваш счёт.\n\n'
             f'Отследить: pochta.ru/tracking#{track}\nЭлектронные копии документов мы направляли ранее; если нужны ещё раз — '
             'ответьте на это письмо.')
    return intro, items, outro, intro + '\n\n  📎 ' + items[0] + '\n\n' + outro


def body_many(entries, index=''):
    """[(подпись, трек)] → одно письмо на несколько отправлений (напр. №85, №86, №88)."""
    place = _place(index)
    intro = ('Добрый день!\n\nЗаказные письма с оригиналами документов (Почта России) прибыли в отделение и ожидают '
             f'получения: {place}. При себе нужен документ, удостоверяющий личность, и доверенность организации. '
             'Срок хранения — около 30 дней, затем письма вернутся к нам.')
    items = [(f'{label}: трек {track}' if label else f'Трек-номер: {track}') for label, track in entries]
    outro = ('Просим получить письма в отделении. Если они вернутся отправителю, повторную отправку мы будем вынуждены '
             'выполнить за ваш счёт.\n\nОтследить: ' + ' · '.join(f'pochta.ru/tracking#{t}' for _, t in entries) +
             '\nЭлектронные копии документов мы направляли ранее; если нужны ещё раз — ответьте на это письмо.')
    text = intro + '\n\n' + '\n'.join('  📎 ' + x for x in items) + '\n\n' + outro
    return intro, items, outro, text


def _index(track):
    try:
        from utils import pochta_otpravka as po
        for x in po._call('GET', '/1.0/shipment/search', params={'query': track}).json() or []:
            if str(x.get('barcode')) == track:
                return str(x.get('index-to') or '')
    except Exception:
        logging.exception('Письмо в отделении: индекс отделения %s', track)
    return ''


def _mbox(o):
    return 'buh' if str(o.get('box', '')).startswith('buh') else 'info'


def _subject(o, default):
    subject = o.get('subject') or ''
    return (subject if subject.lower().startswith('re:') else f'Re: {subject}') if subject else default


def _mark(tids, track, to, index=''):
    today = datetime.date.today()
    note = f'{today:%d.%m.%Y} письмо прибыло в отделение' + (f' ({index})' if index else '') + f' → письмо {to}'
    try:
        from gs import pay_calendar
        for tid in tids:
            pay_calendar.add_scans(int(tid), note)
    except Exception:
        logging.exception('Письмо в отделении: пометка в календаре')
    try:
        from utils import bank_store
        arrived = bank_store.load('track_arrive')
        arrived[track] = f'sent:{to}'
        bank_store.save('track_arrive', arrived)
    except Exception:
        logging.exception('Письмо в отделении: отметка track_arrive')


def send(tid, track):
    """→ адрес, на который ушло письмо, или None (уверенного адреса нет)."""
    from handlers.admin.order_docs import options
    from utils import company, mail_sign, mailer
    opts = [o for o in options(tid) if o.get('why') in SURE]
    if not opts:
        return None
    o = opts[0]
    box = _mbox(o)
    index = _index(track)
    intro, items, outro, text = body(track, index)
    sign = mail_sign.info_text() if box == 'info' else mail_sign.text()
    subject = _subject(o, f'Письмо с документами ждёт в отделении — {company.get("name")}')
    mailer.send(o['to'], subject, text + '\n\n--\n' + sign, [], o.get('message_id', ''), (intro, items, outro), sign, box,
                kind='arrive')
    _mark([tid], track, o['to'], index)
    return o['to']


def send_many(pairs):
    """pairs: [(tid, track, подпись)] → одно письмо заказчику. → (to, index) / (None, '')."""
    from handlers.admin.order_docs import options
    from utils import company, mail_sign, mailer
    o = None
    for tid, _, _ in pairs:
        opts = [x for x in options(tid) if x.get('why') in SURE]
        if opts:
            o = opts[0]
            break
    if not o:
        return None, ''
    box = _mbox(o)
    index = ''
    for _, t, _ in pairs:
        index = _index(t) or index
    intro, items, outro, text = body_many([(label, track) for _, track, label in pairs], index)
    sign = mail_sign.info_text() if box == 'info' else mail_sign.text()
    subject = _subject(o, f'Письма с документами ждут в отделении — {company.get("name")}')
    mailer.send(o['to'], subject, text + '\n\n--\n' + sign, [], o.get('message_id', ''), (intro, items, outro), sign, box,
                kind='arrive')
    for tid, track, _ in pairs:
        _mark([tid], track, o['to'], index)
    return o['to'], index


async def notify(bot, admins, row, who, track, status):
    from handlers.admin.receipt_send import _row_info
    from utils import bank_store
    from utils.mailer import CustomerEmailDisabled
    disabled = False
    try:
        _, tid = await run(_row_info, row)
        to = await run(send, tid, track) if tid else None
    except CustomerEmailDisabled:
        logging.info('Письмо в отделении: письмо заказчику (трек %s) отключено в АРМАДЕ', track)
        disabled, to, tid = True, None, None
        text = f'📮 {who}: «{status}» (трек {track}). Письма заказчику отключены в АРМАДЕ — не отправлял.'
    except Exception:
        logging.exception('Письмо в отделении: письмо заказчику (трек %s)', track)
        to, tid = None, None
        text = f'📮 {who}: «{status}» (трек {track}). Письмо заказчику не ушло — ошибка, сообщите заказчику сами.'
    else:
        if to:
            text = f'📮 {who}: «{status}» (трек {track}). Заказчику ушло письмо на {to}: письмо ждёт в отделении.'
        else:
            text = f'📮 {who}: «{status}» (трек {track}). Почты заказчика не знаю — сообщите ему сами (письмо ждёт в отделении).'
    if not to:
        arrived = bank_store.load('track_arrive')
        arrived[track] = 'disabled' if disabled else 'no_address'
        bank_store.save('track_arrive', arrived)
    for a in admins:
        await bot.send_message(a, text)
