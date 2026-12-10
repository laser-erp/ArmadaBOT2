"""Заказы, по которым счёт не нужен, потому что рейс уже оплачен (Евгений 7.12: «почему Ракете и АТП ещё нужен счёт?»:
«Ракета» платит на карту в зачёт аренды, АТП-15 оплатил без счёта — в «Платёжном календаре» у них «Оплачено», а список
заказов смотрел только на записи счетов бота). Один проход по таблице — не на каждый заказ."""


def paid_ids():
    """→ {'10', '17', …} — номера заказов, у которых строка календаря (по столбцу L) оплачена (I или J) или оплата наличными."""
    from gs import pay_calendar as pc
    from gs.gs import _book
    from gs.sheets import main as sheet_main
    from utils.cash_word import is_cash
    rows = pc._ws().get_all_values()
    z = sheet_main(_book()).col_values(26)
    by_main = {}
    for i, r in enumerate(rows, 1):
        if i < pc.FIRST:
            continue
        r = list(r) + [''] * 14
        if str(r[11]).strip().isdigit() and (str(r[8]).strip() or str(r[9]).strip() == 'Оплачено' or is_cash(r[4])):
            by_main[int(r[11])] = True
    return {str(v).strip() for n, v in enumerate(z, 1) if str(v).strip().isdigit() and by_main.get(n)}


def is_test(track):
    """Тестовая запись («Тестовый заказ») — в списке «Требуют действий» её не показываем (Евгений 7.12: «убери тестовый»)."""
    return 'тестов' in f'{getattr(track, "customer", "") or ""} {getattr(track, "track", "") or ""}'.lower()
