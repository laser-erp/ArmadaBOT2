"""«✏️ Дописать в заявку» (Евгений 1.12: дописал «Выгрузка: Новгородская 6 Контакт: 89324011437», а у водителя
в «Адресах заказа» выгрузка — пусто). Из дописанного текста — пустые пункты заявки: загрузка/выгрузка и их контакты,
дата/время. Заполняем только пустое; сам текст остаётся и в примечании.

16.12 (аудит 1.9): «Контакт на выгрузке: Иван, тел. 8999…» больше не считается адресом (слово «на выгрузке» —
часть подписи контакта), телефон не обрезается на запятой; несколько контактов/телефонов в одной строке сохраняются.
Адресные ярлыки («Загрузка:», «Выгрузка:», «Адрес погрузки:»…) — только в начале или после разделителя.
"""
import re

# адресный ярлык: в начале текста или после разделителя; «на выгрузке/на загрузке» сюда не попадают
_SEP = r',;\n•·\-—–(.>→'
ADDR = re.compile(
    r'(?i)(?:^|[' + _SEP + r'])\s*(?:(?:адрес|место)\s+(?:места\s+)?)?'
    r'(?P<label>загрузк\w*|погрузк\w*|выгрузк\w*|разгрузк\w*)\s*:?\s*')

# подпись контакта: «Контакт:», «Контакты:», «Контактное лицо:», «Контакт на загрузке/выгрузке:»
CONTACT = re.compile(
    r'(?i)(?P<label>контакт(?:ы|а|ов)?\b(?:\s+лиц\w*)?|контактн\w+\s+лиц\w*)'
    r'(?:\s+на\s+(?P<side>загрузк\w*|погрузк\w*|выгрузк\w*|разгрузк\w*))?'
    r'\s*(?!\s*(?:дадут|уточн\w*|сообщ\w*|будет\s+позже))\s*[:;]?\s*')

# «тел. 8932…» отдельно после адреса: адрес заканчивается на «тел.», телефон — в контакт
TEL = re.compile(r'(?i)\bтел(?:\.|ефон\w*)?\s*:?\s*')


def _clean(s):
    return ' '.join(str(s or '').split()).strip(' ,;.|:-—–→>')


def _side(word):
    return 'unload' if (word or '').lower().startswith(('выг', 'разг')) else 'load'


def _split_tel(value):
    """«Новгородская 6, тел. 8932…» → (адрес, телефон). В контакте «Иван, тел. …» не режем — это контакт."""
    m = TEL.search(value)
    if not m:
        return value, ''
    head, tail = value[:m.start()], value[m.end():]
    return (head, tail) if _clean(head) else ('', tail)


def _add_contact(out, key, value):
    v = _clean(value)
    if not v:
        return
    old = out.get(key) or ''
    if v in old:
        return
    out[key] = f'{old}, {v}' if old else v


def fields_from(text):
    """→ {'unload': …, 'unload_contact': …, 'load': …, 'load_contact': …} что нашли."""
    t = re.sub(r'[ \t]+', ' ', str(text or '').replace('\r', '\n')).strip()
    if not t:
        return {}
    tokens = [(m.start(), m.end(), 'addr', m) for m in ADDR.finditer(t)]
    tokens += [(m.start(), m.end(), 'contact', m) for m in CONTACT.finditer(t)]
    tokens.sort(key=lambda x: (x[0], -x[1]))
    out, where, pos = {}, None, 0
    for n, (start, end, kind, m) in enumerate(tokens):
        if start < pos:  # пересечение — токен уже внутри разобранного значения
            continue
        after = len(t)
        for s2, _, _, _ in tokens[n + 1:]:
            if s2 >= end:
                after = s2
                break
        value = t[end:after]
        pos = end
        if kind == 'addr':
            side = _side(m.group('label'))
            addr, tel = _split_tel(value)
            where = side
            if _clean(addr):
                out.setdefault(side, _clean(addr))
            if tel:
                _add_contact(out, f'{side}_contact', tel)
        else:
            side = _side(m.group('side')) if m.group('side') else where
            if side:
                _add_contact(out, f'{side}_contact', value)
                where = side
    return out


def merge(fields, text):
    """Пустые пункты заявки ← из дописанного; → (новые поля, [что добавили])."""
    got = fields_from(text)
    new = dict(fields or {})
    added = [k for k, v in got.items() if v and not new.get(k)]
    for k in added:
        new[k] = got[k]
    return new, added
