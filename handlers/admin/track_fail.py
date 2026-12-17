"""«Неудачная попытка вручения» → заказчику письмо автоматически (Евгений 8.12: «хочу, чтобы это уведомление уходило
автоматически»). Письмо уходит один раз на трек, только на адрес, в котором уверены (откуда пришла заявка / адрес из заявки /
карточка заказчика), в ту же переписку. Админам — сообщение, кому и что ушло (или что адреса нет и надо написать самому)."""
import datetime
import logging

from utils.busy import run

SURE = ('откуда пришла заявка', 'адрес из заявки', 'карточка заказчика')


def body(track, index=''):
    """(intro, items, outro, текст) — письмо заказчику."""
    place = f'в отделении почтовой связи {index}' if index else 'в отделении почтовой связи по вашему адресу'
    intro = ('Добрый день!\n\nЗаказное письмо с оригиналами документов (Почта России) не удалось вам вручить. '
             f'Письмо ожидает получения {place}; при себе нужен документ, удостоверяющий личность, '
             'и доверенность организации. Срок хранения около 30 дней, затем письмо вернётся к нам.')
    items = [f'Трек-номер: {track}']
    outro = ('Просим получить письмо в указанный срок: если оно вернётся отправителю, повторную отправку мы будем вынуждены '
             'выполнить за ваш счёт (стоимость — по тарифам Почты России).\n\n'
             f'Отследить: pochta.ru/tracking#{track}\nЭлектронные копии документов мы направляли ранее; если нужны ещё раз — '
             'ответьте на это письмо.')
    return intro, items, outro, intro + '\n\n  📎 ' + items[0] + '\n\n' + outro


def _index(track):
    try:
        from utils import pochta_otpravka as po
        for x in po._call('GET', '/1.0/shipment/search', params={'query': track}).json() or []:
            if str(x.get('barcode')) == track:
                return str(x.get('index-to') or '')
    except Exception:
        logging.exception('Неудачная попытка: индекс отделения %s', track)
    return ''


def send(tid, track):
    """→ адрес, на который ушло письмо, или None (адреса, в котором уверены, нет)."""
    from handlers.admin.order_docs import options
    from utils import company, mail_sign, mailer
    opts = [o for o in options(tid) if o.get('why') in SURE]
    if not opts:
        return None
    o = opts[0]
    box = 'buh' if str(o.get('box', '')).startswith('buh') else 'info'
    subject = o.get('subject') or ''
    subject = (subject if subject.lower().startswith('re:') else f'Re: {subject}') if subject else \
        f'Заказное письмо с документами — {company.get("name")}'
    intro, items, outro, text = body(track, _index(track))
    sign = mail_sign.info_text() if box == 'info' else mail_sign.text()
    mailer.send(o['to'], subject, text + '\n\n--\n' + sign, [], o.get('message_id', ''), (intro, items, outro), sign, box,
                kind='fail')
    try:
        from gs import pay_calendar
        pay_calendar.mark_scans(int(tid), f'{datetime.date.today():%d.%m.%Y} неудачная попытка вручения → письмо {o["to"]}')
    except Exception:
        logging.exception('Неудачная попытка: пометка в календаре')
    return o['to']


async def notify(bot, admins, row, who, track, status):
    from handlers.admin.receipt_send import _row_info
    from utils import bank_store
    from utils.mailer import CustomerEmailDisabled
    disabled = False
    try:
        _, tid = await run(_row_info, row)
        to = await run(send, tid, track) if tid else None
    except CustomerEmailDisabled:
        logging.info('Неудачная попытка: письмо заказчику (трек %s) отключено в АРМАДЕ', track)
        disabled, to, tid = True, None, None
        text = f'📮 {who}: «{status}» (трек {track}). Письма заказчику отключены в АРМАДЕ — не отправлял.'
    except Exception:
        logging.exception('Неудачная попытка: письмо заказчику (трек %s)', track)
        to, tid = None, None
        text = f'📮 {who}: «{status}» (трек {track}). Письмо заказчику не ушло — ошибка, сообщите заказчику сами.'
    else:
        if to:
            text = f'📮 {who}: «{status}» (трек {track}). Заказчику ушло письмо на {to}: письмо ждёт в отделении.'
        else:
            text = f'📮 {who}: «{status}» (трек {track}). Почты заказчика не знаю — сообщите ему сами (письмо ждёт в отделении).'
    failed = bank_store.load('track_fail')
    failed[track] = f'sent:{to}' if to else ('disabled' if disabled else 'no_address')
    bank_store.save('track_fail', failed)
    for a in admins:
        await bot.send_message(a, text)
