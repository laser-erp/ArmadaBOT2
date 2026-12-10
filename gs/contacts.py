"""Лист «Контакты» — база контактов на загрузке и выгрузке (Евгений 1.12: «контакты на загрузке и выгрузке тоже
куда-то записывать, это всё-таки база контактов»). Лист бот создаёт сам (последним, по gid). Одна строка — один
контакт одного заказа (заказ + где); повторно не пишет. Столбцы: Дата · Заказ № · Заказчик · Где · Адрес · Контакт."""
import logging
import re
import threading

SHEET = 'Контакты'
HEAD = ['Дата', 'Заказ №', 'Заказчик', 'Где', 'Адрес', 'Контакт', 'Телефон']


def _sheet():
    from gs.gs import _book
    from gs.sheets import ws as sheet_ws, created as sheet_created
    book = _book()
    try:
        w = sheet_ws(book, SHEET)
    except Exception:
        w = None
    if w is None:
        w = book.add_worksheet(SHEET, rows=1000, cols=len(HEAD))
        sheet_created(SHEET, w)
        w.update('A1', [HEAD])
    return w


def phone(text):
    m = re.search(r'(?<!\d)(\+7|8)[\s\-(]*(\d{3})[\s\-)]*(\d{3})[\s\-]*(\d{2})[\s\-]*(\d{2})(?!\d)', text or '')
    return f'+7 {m.group(2)} {m.group(3)}-{m.group(4)}-{m.group(5)}' if m else ''


def _txt(v):
    """Текст, начинающийся с + - = @, таблица принимает за формулу (#ERROR!) — пишем как текст."""
    v = str(v or '')
    return "'" + v if v[:1] in '+-=@' else v


def rows_for(track_id, date=''):
    from utils.order_info import fields_for
    f = fields_for(track_id)
    out = []
    for where, addr, contact in (('Загрузка', f.get('load'), f.get('load_contact')),
                                 ('Выгрузка', f.get('unload'), f.get('unload_contact'))):
        if contact:
            out.append([date or f.get('date') or '', str(track_id), f.get('customer') or '', where, addr or '', contact, phone(contact)])
    return out


def save(track_id, date=''):
    """Записать контакты заказа (те, которых ещё нет). → сколько записали."""
    rows = rows_for(track_id, date)
    if not rows:
        return 0
    w = _sheet()
    have = {(r[1], r[3]) for r in w.get_all_values()[1:] if len(r) > 3}
    new = [r for r in rows if (r[1], r[3]) not in have]
    if new:
        w.append_rows([r[:5] + [_txt(r[5]), _txt(r[6])] for r in new], value_input_option='USER_ENTERED')
    return len(new)


def save_later(track_id, date=''):
    def job():
        try:
            save(track_id, date)
        except Exception:
            logging.exception('Контакты: заказ %s', track_id)
    threading.Thread(target=job, daemon=True).start()
