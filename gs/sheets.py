"""Листы таблицы — по их постоянному номеру (gid), а не по месту и не по названию (Евгений 30.11: «сделай привязку
к листам, а не к их названию, чтобы не зависеть от их местоположения»). Лист можно передвинуть и переименовать —
бот найдёт его по gid. Номера сняты 30.11 из таблицы «Учёт поездок». Листы, которые бот создаёт сам
(«Расчётный счёт», «Заметки для Claude», «Расходы 804»…), — при создании запоминаются в bot_settings 'sheet_ids'."""
GIDS = {
    'Основная таблица 2023': 1876439163,  # заказы — раньше «первый лист» (sheet1)
    'ЕТО': 418891360,
    'Платёжный календарь': 57323629,
    'Расходы': 1472596710,
    'Расходы 277': 168700902,
    'Расходы 535': 1038082430,
    'Настройки 2022': 821334839,
    'Постоянные расходы': 507971571,
    'Заказчики': 49303338,
    'Заправки': 1795177715,
    'Бот: журнал': 385539324,
}
MAIN = 'Основная таблица 2023'


def _known(title):
    if title in GIDS:
        return GIDS[title]
    try:
        from utils import bot_settings
        return bot_settings.load().get('sheet_ids', {}).get(title)
    except Exception:
        return None


def remember(title, gid):
    try:
        from utils import bot_settings
        ids = {**bot_settings.load().get('sheet_ids', {}), title: gid}
        bot_settings.save(sheet_ids=ids)
    except Exception:
        pass


def by_id(book, gid):
    try:
        return next((w for w in book.worksheets() if w.id == gid), None)
    except Exception:
        return None


def ws(book, title):
    """Лист по gid; не нашли (новый лист, gid ещё не знаем) — по названию, и запомнить его gid."""
    gid = _known(title)
    w = by_id(book, gid) if gid else None
    if w is not None:
        return w
    w = book.worksheet(title)
    if getattr(w, 'id', None) is not None and title not in GIDS:
        remember(title, w.id)
    return w


def main(book):
    """«Основная таблица 2023» — куда бот пишет заказы (по gid, а не «первый по порядку»)."""
    w = by_id(book, GIDS[MAIN])
    return w if w is not None else book.sheet1


def created(title, w):
    """Бот создал лист — запомнить его gid."""
    remember(title, getattr(w, 'id', None))
    return w
