"""Несколько точек погрузки/выгрузки из табличных заявок (ЭЗЗ, PDF/фото).

В форме ЭЗЗ под одним заголовком «Погрузка» может быть несколько строк-адресов,
а «Разгрузка» продолжаться на следующей странице. Старые поля load/unload — одиночные,
поэтому дополнительные точки теряются. Здесь собираем все адреса и кладём в
loadPoints / unloadPoints; первый адрес остаётся в load/unload для совместимости.
"""
import re

_LOAD_HEAD = re.compile(r'^\W*(?:погрузка|загрузка|адрес\s+(?:погрузки|загрузки))\b', re.I)
_UNLOAD_HEAD = re.compile(r'^\W*(?:разгрузка|выгрузка|адрес\s+(?:разгрузки|выгрузки))\b', re.I)
_STOP = re.compile(r'^\W*(?:требования\s+к\s+авто|стоимость\s+перевозки|условия\s+оплаты|документ\s+подписан|подпись)\b', re.I)
_ADDR = re.compile(
    r'(?:\b\d{2,3}\s*,\s*|\b(?:СПб|Санкт-Петербург|Москва)\s*,|\b(?:г\.|город|пос[её]лок|дер\.)\s)[^\n]{3,}',
    re.I,
)
_CAPTION = re.compile(r'^\s*\(.*\)\s*$')
_CONT = re.compile(r'^(?:литера|лит\.|корпус|корп\.|к\.|строение|стр\.|дом|д\.|офис|оф\.|кв\.|этаж|подъезд)\b', re.I)


def _clean(s):
    return re.sub(r'\s+', ' ', str(s or '')).strip(' |')


def _address(line):
    if _CAPTION.match(line):
        return ''
    m = _ADDR.search(line)
    if not m:
        return ''
    return _clean(line[m.start():])[:500]


def _section(lines, head, stop_at_unload=False):
    start = next((i for i, line in enumerate(lines) if head.match(line)), -1)
    if start < 0:
        return []
    out = []
    for line in lines[start + 1:]:
        if _STOP.match(line) or (stop_at_unload and _UNLOAD_HEAD.match(line)):
            break
        addr = _address(line)
        if addr:
            if addr not in out:
                out.append(addr)
        elif out and _CONT.match(line):
            out[-1] = _clean(out[-1] + ' ' + line)
    return out


def addresses(fields, key, singular):
    """Адреса из loadPoints/unloadPoints; если их нет — одиночное поле."""
    out = []
    for p in fields.get(key) or []:
        a = p.get('address') if isinstance(p, dict) else p
        a = _clean(a)
        if a and a not in out:
            out.append(a)
    if not out and fields.get(singular):
        out.append(_clean(fields[singular]))
    return out


_MARK = re.compile(r'\(\s*(?:выгрузка\s*/\s*загрузка|загрузка\s*/\s*выгрузка|выгрузка|разгрузка|загрузка|погрузка)\s*\)', re.I)
_WORD = re.compile(r'выгрузка|разгрузка|загрузка|погрузка', re.I)


def _inline_points(lines):
    """Точки, где тип стоит в самой строке адреса: «адрес (загрузка)», «адрес (выгрузка/загрузка)» — порядок как в заявке."""
    pts = []
    for line in lines:
        m = _MARK.search(line)
        if not m:
            continue
        addr = _clean(_MARK.sub('', line).rstrip(' -–—'))
        if not addr:
            continue
        for mm in _WORD.finditer(m.group(0)):
            kind = 'unloading' if mm.group(0).lower().startswith(('выгру', 'разгру')) else 'loading'
            pts.append({'kind': kind, 'address': addr})
    return pts


def attach(fields, text):
    """Добавляет loadPoints/unloadPoints; одиночные load/unload берет из первых точек.
    Если тип точки указан в строке адреса (Мирончук и др.) — сохраняет последовательность в fields['points']."""
    lines = [line.strip() for line in (text or '').splitlines() if line.strip()]
    inline = _inline_points(lines)
    if inline:
        loads = []
        unloads = []
        for p in inline:
            bucket = loads if p['kind'] == 'loading' else unloads
            if p['address'] not in bucket:
                bucket.append(p['address'])
        if loads:
            fields['loadPoints'] = [{'address': a} for a in loads]
            fields['load'] = loads[0]
        if unloads:
            fields['unloadPoints'] = [{'address': a} for a in unloads]
            fields['unload'] = unloads[0]
        if len(inline) > 2:
            fields['points'] = inline
        return fields
    loads = _section(lines, _LOAD_HEAD, stop_at_unload=True)
    unloads = _section(lines, _UNLOAD_HEAD)
    if loads:
        fields['loadPoints'] = [{'address': a} for a in loads]
        fields['load'] = loads[0]
    if unloads:
        fields['unloadPoints'] = [{'address': a} for a in unloads]
        fields['unload'] = unloads[0]
    return fields


def route_rows(fields):
    """Строки для карточки администратора: по одной на каждую точку."""
    out = []
    for title, key, singular in (('Загрузка', 'loadPoints', 'load'), ('Выгрузка', 'unloadPoints', 'unload')):
        items = addresses(fields, key, singular)
        if len(items) > 1:
            out += [f'{title} {i}: {a}' for i, a in enumerate(items, 1)]
        else:
            out.append(f'{title}: {items[0] if items else "—"}')
    return out
