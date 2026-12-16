"""«✏️ Дописать в заявку» (Евгений 1.12: дописал «Выгрузка: Новгородская 6 Контакт: 89324011437», а у водителя
в «Адресах заказа» выгрузка — пусто). Из дописанного текста — пустые пункты заявки: загрузка/выгрузка и их контакты,
дата/время. Заполняем только пустое; сам текст остаётся и в примечании."""
import re

PARTS = r'(загрузк\w*|погрузк\w*|выгрузк\w*|разгрузк\w*|контакт\w*|тел\w*)'


def fields_from(text):
    """→ {'unload': …, 'unload_contact': …, 'load': …, 'load_contact': …} что нашли."""
    t = ' '.join((text or '').split())
    out, where = {}, None
    # 16.12: «Контакт на выгрузке: Пётр +7…» / «Контакт на загрузке: …» — явная подпись (без «Выгрузка:» перед ней)
    for m in re.finditer(r'(?i)контакт\w*\s+на\s+(выгруз\w*|разгруз\w*|загруз\w*|погруз\w*)\s*:?\s*([^,;\n]+)', t):
        w = 'unload' if m.group(1).lower().startswith(('выг', 'разг')) else 'load'
        out.setdefault(f'{w}_contact', m.group(2).strip(' ,;.'))
    for m in re.finditer(r'\b' + PARTS + r'\s*:?\s*(.*?)(?=[\s,;]*\b' + PARTS + r'\b|$)', t, re.I):
        label, value = m.group(1).lower(), m.group(2).strip(' ,;.')
        if not value:
            continue
        if label.startswith(('загруз', 'погруз')):
            where = 'load'
            out.setdefault('load', value)
        elif label.startswith(('выгруз', 'разгруз')):
            where = 'unload'
            out.setdefault('unload', value)
        elif where:  # «Контакт: …» после «Выгрузка: …» — контакт выгрузки
            out.setdefault(f'{where}_contact', value)
    return out


def merge(fields, text):
    """Пустые пункты заявки ← из дописанного; → (новые поля, [что добавили])."""
    got = fields_from(text)
    new = dict(fields or {})
    added = [k for k, v in got.items() if v and not new.get(k)]
    for k in added:
        new[k] = got[k]
    return new, added
