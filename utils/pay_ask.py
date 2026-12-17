"""Дата оплаты (Евгений 2.12): «Б — на следующий день после вручения»; «первое сообщение — с вопросом о сроке, если
ответа не будет, тогда уже сообщаем про условия как в заявке».
1) Документы вручены (G) вчера или раньше, не оплачено, не наличные, обещанной даты (P) нет → вопрос «на какую дату
   запланирована оплата?» (одно письмо заказчику на все такие рейсы).
2) Ответа с датой нет 2 рабочих дня, срок по заявке (H) ещё не прошёл → «по условиям заявки ожидаем оплату до …».
Ответ разбирает handlers/admin/pay_ask_reply (→ P «Обещанная дата оплаты»). После срока — utils/pay_remind."""
import datetime
import logging
import re

from utils import bank_store
from utils.cash_word import is_cash  # 3.12: «безналичный» — не наличные

SURE = ('откуда пришла заявка', 'адрес из заявки', 'карточка заказчика')
COL = 'P'
HEAD = 'Обещанная дата оплаты'
ASK = ('Добрый день!\n\nОригиналы документов вам вручены {got}. Подскажите, пожалуйста, на какую дату запланирована '
       'оплата:\n{items}{how}\n\nСпасибо!')
HOW = '\n\nЕсли даты разные — ответьте по номерам, например: «1 — 10.12, 2 — 15.12».'
NOTICE = ('Добрый день!\n\nОригиналы документов вам вручены {got}. По условиям заявки ожидаем оплату:\n{items}\n\n'
          'Если оплата запланирована на другую дату — просто ответьте на это письмо, например: «{example}».\n\nСпасибо!')


def _d(s):
    try:
        return datetime.datetime.strptime(str(s).strip()[:10], '%d.%m.%Y').date()
    except ValueError:
        return None


def control(r):
    """Контрольная дата оплаты: обещанная (P), иначе срок по заявке (H)."""
    r = list(r) + [''] * 16
    return _d(r[15]) or _d(r[7])


def open_row(r):
    """Не оплачено, не наличные, документы вручены, есть строка основной таблицы."""
    r = list(r) + [''] * 16
    return bool(str(r[2]).strip()) and not str(r[8]).strip() and bool(_d(r[6])) and \
        not is_cash(r[4]) and 'отметить вручную' not in str(r[4]) and str(r[11]).strip().isdigit()
    # 2.12: «Ракета» платит на карту Стукаловой в счёт аренды — по выписке не придёт, письма о сроке не шлём


def bill_of(r):
    m = re.match(r'\s*Сч[её]т\s*№\s*(\d+)', str((list(r) + [''] * 5)[4]))  # 16.12: «Счет» и «Счёт»
    return m.group(1) if m else ''


def item(r, with_date=True, n=0):
    """Строка рейса в письме; n — номер (Евгений 2.12: «1 — 10.12, 2 — 15.12»), 0 — маркер «•»."""
    r = list(r) + [''] * 16
    b = bill_of(r)
    what = f'счёт №{b} (перевозка {str(r[1])[:5]})' if b else f'перевозка {str(r[1])[:10]}'
    d = control(r)
    return (f'{n}) ' if n else '• ') + f'{what} — {str(r[3]).strip()}' + (f' — до {d:%d.%m}' if with_date and d else '')


def items_text(rows, with_date=True):
    many = len(rows) > 1
    return '\n'.join(item(r, with_date, i + 1 if many else 0) for i, r in enumerate(rows))


def example(rows):
    d = control(rows[0]) or datetime.date.today()
    later = [(d + datetime.timedelta(days=3 + 5 * i)).strftime('%d.%m') for i in range(2)]
    return f'1 — {later[0]}, 2 — {later[1]}' if len(rows) > 1 else f'оплатим {later[0]}'


def _latest(vals):
    """16.12 (аудит): максимум дат «дд.мм.гггг» — по дате, а не строкой (28.11 > 03.12 было неверно)."""
    best, best_s = None, ''
    for v in vals:
        s = str(v or '')[:10]
        try:
            d = datetime.datetime.strptime(s, '%d.%m.%Y').date()
        except ValueError:
            continue
        if best is None or d > best:
            best, best_s = d, s
    return best_s or max((str(v or '')[:10] for v in vals), default='')


def letter(rows, kind='notice'):
    rows = [list(r) + [''] * 16 for r in rows]
    got = _latest([r[6] for r in rows])
    if kind == 'ask':
        return ASK.format(got=got, items=items_text(rows, False), how=HOW if len(rows) > 1 else '')
    return NOTICE.format(got=got, items=items_text(rows), example=example(rows))


def by_name(customer):
    """3.12: заказ без заявки в боте (ИП Мирончук, №11) — почта из карточки заказчика по названию; одна — иначе []."""
    from gs.customers import norm
    n = norm(customer)
    if len(n) < 4:
        return []
    found = {c['email'].strip().lower() for c in (bank_store.load('clients') or {}).values()
             if c.get('email') and (n in norm(c.get('name')) or (norm(c.get('name')) and norm(c.get('name')) in n))}
    return [{'to': found.pop(), 'why': 'карточка заказчика'}] if len(found) == 1 else []


def send(keys, rows, track_id, body, kind):
    """Письмо в переписку заказа → адрес или ''. Запоминаем рейсы письма — для разбора ответа."""
    from handlers.admin.order_docs import options
    from utils import mailer, mail_sign, company
    # 3.12 (Евгений, скрин: все вопросы ушли на mail.raketa@yandex.ru): «недавно писал» — чужой адрес, только адреса
    # этого заказа/заказчика
    opts = [o for o in (options(track_id) if track_id else []) if o.get('why') in SURE] or by_name(rows[0][2])
    if not opts:
        return ''
    o = opts[0]
    box = 'buh' if str(o.get('box', '')).startswith('buh') else 'info'
    subj = o.get('subject') or ''
    subj = (subj if subj.lower().startswith('re:') else f'Re: {subj}') if subj else f'Оплата по перевозке — {company.get("name")}'
    sign = mail_sign.info_text() if box == 'info' else mail_sign.text()
    mid = mailer.send(o['to'], subj, body + '\n\n--\n' + sign, [], o.get('message_id', ''), None, sign, box,
                      kind=('remind' if kind == 'hard' else kind))
    sent = bank_store.load('mail_sent')
    sent[mid] = {'key': '', 'subject': subj, 'to': o['to'], 'pay_ask_row': ','.join(keys), 'pay_kind': kind,
                 'pay_items': [{'key': k, 'n': i + 1, 'bill': bill_of(r), 'amount': re.sub(r'\D', '', str(r[3])),
                                'trip': str(r[1])[:10]} for i, (k, r) in enumerate(zip(keys, rows))]}
    bank_store.save('mail_sent', sent)
    return o['to']


def groups(rows, pick, today):
    """{заказчик: [(ключ, строка)]} строк, которые pick(r, a) отобрал; a — что уже отправляли по рейсу."""
    from gs.customers import norm
    asks, out = bank_store.load('pay_ask'), {}
    for r in rows[7:]:
        r = list(r) + [''] * 16
        key = str(r[11]).strip()
        if open_row(r) and pick(r, asks.get(key, {}), today):
            out.setdefault(norm(r[2]), []).append((key, r))
    return out


def track_ids(keys):
    from gs.gs import _book
    from gs.sheets import main as sheet_main
    z = sheet_main(_book()).col_values(26)
    return next((str(z[int(k) - 1]).strip() for k in keys if int(k) <= len(z) and str(z[int(k) - 1]).strip()), '')


def mark(keys, what, today):
    asks = bank_store.load('pay_ask')
    for k in keys:
        asks.setdefault(k, {})[what] = today.isoformat()
    bank_store.save('pay_ask', asks)


def workdays_since(a, b):
    from utils.holidays import workdays_between  # 2.12: с праздниками
    return workdays_between(a, b)


def _ask_due(r, a, today):
    d = control(r)  # срок уже прошёл — не спрашиваем, сразу напоминание (utils/pay_remind), чтобы не два письма в день
    return not a.get('ask') and not str(r[15]).strip() and _d(r[6]) < today and (not d or d >= today)


def _notice_due(r, a, today):
    d = _d(r[7])
    return bool(a.get('ask')) and not a.get('notice') and not str(r[15]).strip() and bool(d) and d >= today and \
        workdays_since(datetime.date.fromisoformat(a['ask']), today) >= 2


def run(today=None):
    """Вопрос о дате, потом уведомление о сроке → строки для админа."""
    from gs import pay_calendar as pc
    today = today or datetime.date.today()
    if today.weekday() >= 5:
        return []
    ws = pc._ws()
    if not (ws.acell(f'{COL}7').value or '').strip():
        ws.update(f'{COL}7', [[HEAD]])
    out, all_rows = [], ws.get_all_values()
    for kind, pick in (('ask', _ask_due), ('notice', _notice_due)):
        for items in groups(all_rows, pick, today).values():
            keys, rows = [k for k, _ in items], [r for _, r in items]
            try:
                to = send(keys, rows, track_ids(keys), letter(rows, kind), kind)
            except Exception as e:
                from utils.mailer import CustomerEmailDisabled
                if isinstance(e, CustomerEmailDisabled):
                    logging.info('Дата оплаты: %s — письма заказчику отключены в АРМАДЕ', rows[0][2])
                    continue
                logging.exception('Дата оплаты: письмо %s', rows[0][2])
                continue
            if to:  # 16.12 (аудит): не отмечали «спрошено», если письмо не ушло (почту добавят позже — вопрос должен уйти)
                mark(keys, kind, today)
            what = 'спросил, на какую дату запланирована оплата' if kind == 'ask' else \
                'ответа не было — сообщил срок оплаты по заявке'
            out.append(f'💬 {rows[0][2]}: {what} ({to})\n' + items_text(rows, kind == 'notice') if to else
                       f'💬 {rows[0][2]}: документы вручены, но не знаю почту — спросите дату оплаты сами.')
    return out
