"""Срок оплаты в «Платёжном календаре» — из заявки рейса (Евгений 2.12: «ты в заявке посмотри» → «и бота научи»).
У Лунева стояло «Счёт №77; без срока», K пусто — письмо вручено 28.11, а статус «Ожидает документы».
Строка без условия (пусто / «без срока» / «уточнить») и без «Дней на оплату» (K): берём заявку рейса (столбец L → номер
заказа в Z основной таблицы → заявка), пишем условие из неё в E и дни в K. Наличные и оплаченные не трогаем.
Запуск — вместе с проверкой треков Почты (utils/scheduler.post_track_job)."""
import re
from utils.cash_word import is_cash  # 3.12: «безналичный» — не наличные

VAGUE = r'(?i)без\s+срока|уточнить'


def needs(r):
    """Строке нужно условие из заявки? r — значения строки календаря (A…)."""
    r = list(r) + [''] * 15
    if not str(r[2]).strip() or not str(r[3]).strip() or str(r[8]).strip():
        return False  # пусто или уже оплачено
    if 'не требуется' in (str(r[5]) + ' ' + str(r[6])).lower():
        return False  # 16.12: документы не нужны (ЭДО/наличные) — условие из заявки не перезаписываем
    cond, k = str(r[4]), str(r[10]).strip()
    if is_cash(cond):
        return False
    return not k or not cond.strip() or bool(re.search(VAGUE, cond))


def new_cond(old, hint):
    m = re.match(r'\s*(Сч[её]т\s*№\s*\d+)', old or '')  # 16.12: «Счет» и «Счёт»
    return (m.group(1) + '; ' if m else '') + ' '.join(hint.split())


def fill():
    """→ строки для админа: где поставили условие и срок."""
    from gs import pay_calendar as pc
    from gs.gs import _book
    from gs.sheets import main as sheet_main
    from utils import act_text, zayavka_queue as zq
    ws = pc._ws()
    rows = ws.get_all_values()
    z = None
    out = []
    for i in range(pc.FIRST - 1, len(rows)):
        r = rows[i] + [''] * 15
        if not needs(r) or not str(r[11]).strip().isdigit():
            continue
        if z is None:
            z = sheet_main(_book()).col_values(26)
        main_row = int(r[11])
        tid = str(z[main_row - 1]).strip() if main_row <= len(z) else ''
        if not tid:
            continue
        _, meta = zq.for_track(tid)
        hint = act_text.term_hint((meta or {}).get('text', ''))
        days = act_text.term_days(hint) if hint else None
        if not hint or not days:
            continue
        ws.update(f'E{i + 1}', [[new_cond(r[4], hint)]], value_input_option='USER_ENTERED')
        ws.update(f'K{i + 1}', [[days]], value_input_option='USER_ENTERED')
        out.append(f'🗓 {r[2]}: срок оплаты из заявки — {days} дн. ({" ".join(hint.split())[:120]})')
    return out
