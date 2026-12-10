"""Группы строк «−/+» в «Основной таблице 2023» (Евгений 24.11: «текущий месяц и день развёрнут, прошлые свёрнуты»).

При закрытии смены (после «Итог дня»): заказы дня — группа (развёрнута), остальные группы — свёрнуты;
прошлый месяц 2026+ — группа (свёрнута; видна строка «Итог за …» скрипта или заголовок следующего месяца).
Кнопка «−/+» стоит на строке ПОСЛЕ группы (rowGroupControlAfter) — на «Итог дня» / «Итог за …».
Историю до строки FIRST_ROW не трогаем: там месяцы уже сгруппированы скриптом.
"""
import re

FIRST_ROW = 780  # «2026 год»; выше — история со своими группами
DATE = re.compile(r'^(\d{2})\.(\d{2})\.(\d{4})$')


def _range(sid, first, last):
    return {'sheetId': sid, 'dimension': 'ROWS', 'startIndex': first - 1, 'endIndex': last}


def month_blocks(rows, today_ym):
    """{(год, месяц): (первая, последняя строка)} для прошлых месяцев ниже FIRST_ROW (по датам в C)."""
    out = {}
    for i, r in enumerate(rows, start=1):
        m = DATE.match((r[2] if len(r) > 2 else '').strip())
        if i < FIRST_ROW or not m:
            continue
        ym = (int(m.group(3)), int(m.group(2)))
        if ym >= today_ym:
            continue
        a, b = out.get(ym, (i, i))
        out[ym] = (min(a, i), max(b, i))
    return out


def groups(ws):
    meta = ws.spreadsheet.fetch_sheet_metadata(params={'fields': 'sheets(properties(sheetId),rowGroups)'})
    for s in meta.get('sheets', []):
        if s['properties']['sheetId'] == ws.id:
            return s.get('rowGroups', [])
    return []


def apply(ws, rows, first, last, today_ym):
    """rows — значения листа ДО вставки итога дня (прошлые месяцы выше — номера не сдвинулись);
    first..last — заказы сегодняшнего дня (номера строк)."""
    sid = ws.id
    have = {(g['range']['startIndex'], g['range']['endIndex']) for g in groups(ws)}
    reqs = []
    for a, b in sorted(month_blocks(rows, today_ym).values()):
        if (a - 1, b) not in have:
            reqs.append({'addDimensionGroup': {'range': _range(sid, a, b)}})
    if (first - 1, last) not in have:
        reqs.append({'addDimensionGroup': {'range': _range(sid, first, last)}})
    if reqs:
        ws.spreadsheet.batch_update({'requests': reqs})
    collapse = []
    for g in groups(ws):
        r = g['range']
        today = r['startIndex'] < last and r['endIndex'] > first - 1
        if not today and not g.get('collapsed') and r['startIndex'] >= FIRST_ROW - 1:
            collapse.append({'updateDimensionGroup': {'dimensionGroup': {**g, 'collapsed': True}, 'fields': 'collapsed'}})
    if collapse:
        ws.spreadsheet.batch_update({'requests': collapse})
    return len(reqs), len(collapse)
