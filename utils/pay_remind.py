"""Оплата не пришла к сроку (Евгений 2.12: схема «уведомление → мягкое напоминание → жёстче → претензия»).
1) На следующий рабочий день после контрольной даты (P или H) — вежливое напоминание, сам, один раз (без санкций).
2) Через 5 рабочих дней просрочки — админу кнопки: «📧 Жёсткое напоминание» (ст. 395 ГК РФ, претензия) — только по кнопке.
Обещанная дата из ответа заказчика — set_promised (столбец P)."""
import datetime
import logging

from utils import bank_store
from utils.pay_ask import COL, control, groups, items_text, mark, send, track_ids

SOFT = ('Добрый день!\n\nОплата ожидалась:\n{items}\n\nЕсли платёж уже отправлен — пришлите, пожалуйста, '
        'платёжное поручение. Спасибо!')
HARD = ('Добрый день!\n\nОплата просрочена:\n{items}\n\nПросим оплатить до {until}. В противном случае будем вынуждены '
        'начислить проценты за пользование чужими денежными средствами (ст. 395 ГК РФ) и направить претензию.\n\n'
        'Если платёж уже отправлен — пришлите, пожалуйста, платёжное поручение.')


def workdays_after(d, n):
    from utils.holidays import add_workdays  # 2.12: с праздниками
    return add_workdays(d, n)


def _soft_due(r, a, today):
    d = control(r)
    sent_today = today.isoformat() in (a.get('ask'), a.get('notice'))  # одно письмо заказчику в день
    return bool(d) and d < today and not a.get('remind') and not sent_today and today >= workdays_after(d, 1)


def _alert_due(r, a, today):
    d = control(r)
    return bool(d) and a.get('remind') and not a.get('alert') and today >= workdays_after(d, 5)


def run(today=None):
    """→ [(текст для админа, ключи для кнопок или None)]."""
    from gs import pay_calendar as pc
    today = today or datetime.date.today()
    if today.weekday() >= 5:
        return []
    rows = pc._ws().get_all_values()
    out = []
    for items in groups(rows, _soft_due, today).values():
        keys, rs = [k for k, _ in items], [r for _, r in items]
        try:
            to = send(keys, rs, track_ids(keys), SOFT.format(items=items_text(rs)), 'remind')
        except Exception as e:
            from utils.mailer import CustomerEmailDisabled
            if isinstance(e, CustomerEmailDisabled):
                logging.info('Напоминание об оплате: %s — письма заказчику отключены в АРМАДЕ', rs[0][2])
                continue
            logging.exception('Напоминание об оплате: %s', rs[0][2])
            continue
        if to:  # 16.12 (аудит): без адреса не отмечаем — иначе после добавления почты напоминание не уйдёт
            mark(keys, 'remind', today)
        out.append((f'⏰ {rs[0][2]}: оплата не пришла — ' + (f'напомнил ({to})' if to else 'не знаю почту, напомните сами')
                    + '\n' + items_text(rs), None))
    for items in groups(rows, _alert_due, today).values():
        keys, rs = [k for k, _ in items], [r for _, r in items]
        mark(keys, 'alert', today)
        out.append((f'⏰ {rs[0][2]}: просрочка больше 5 рабочих дней\n' + items_text(rs), keys))
    return out


def hard_text(keys, today=None):
    from gs import pay_calendar as pc
    today = today or datetime.date.today()
    rows = [list(r) + [''] * 16 for r in pc._ws().get_all_values()[7:]]
    rs = [r for r in rows if str(r[11]).strip() in keys]
    return rs, HARD.format(items=items_text(rs), until=workdays_after(today, 5).strftime('%d.%m.%Y'))


def send_hard(keys):
    rs, body = hard_text(keys)
    to = send(keys, rs, track_ids(keys), body, 'hard')
    mark(keys, 'hard', datetime.date.today())
    return to


def set_promised(main_rows, d):
    """Обещанная дата → столбец P строк рейсов ('807' или '803,807'); отметка «ответили»."""
    from gs import pay_calendar as pc
    ws = pc._ws()
    rows = ws.get_all_values()
    for mr in str(main_rows).split(','):
        row = pc.row_of_trip(rows, mr)
        if row and d:
            ws.update(f'{COL}{row}', [[d.strftime('%d.%m.%Y')]], value_input_option='USER_ENTERED')
    asks = bank_store.load('pay_ask')
    for mr in str(main_rows).split(','):  # новая дата — напоминания по ней заново
        asks[mr] = {k: v for k, v in asks.get(mr, {}).items() if k in ('ask', 'notice')}
    bank_store.save('pay_ask', asks)
