"""Повторные письма по одному счёту (11.12: по СЗУК бот завёл дубль без суммы — кнопка «Платёжка»
просила сумму, хотя полный счёт уже был). Склеиваем по номеру счёта + ИНН поставщика."""


def key(rec):
    """Ключ счёта: номер + ИНН (без ИНН — адрес отправителя). Без номера склеивать нечего."""
    no = str(rec.get('no') or '').strip()
    if not no:
        return ''
    who = str(rec.get('inn') or rec.get('sender') or '').strip().lower()
    return no + '·' + who


def find(data, rec):
    """id уже заведённого счёта с тем же номером или '' — тогда новый не создаём."""
    k = key(rec)
    if not k:
        return ''
    for bid, old in (data or {}).items():
        if key(old) == k:
            return str(bid)
    return ''


def merge(old, rec):
    """Дополняет старую запись из нового письма; известное (в т. ч. правки Евгения) не затирает."""
    for k, v in rec.items():
        if v and not old.get(k):
            old[k] = v
    return old
