"""Лист «Модель» (этап C): параметры финансовой модели и результаты по трём сценариям.
Правки админ делает в колонке B блока «ПАРАМЕТРЫ»; /model пересчитывает и переписывает блок «РЕЗУЛЬТАТЫ».
"""
import datetime
import re

from gs import sheets
from utils import model

TITLE = 'Модель'
HEAD = ['Показатель', 'Значение', 'Комментарий']


def _ws(book):
    try:
        return sheets.ws(book, TITLE)
    except Exception:
        w = book.add_worksheet(title=TITLE, rows=80, cols=len(HEAD))
        sheets.created(TITLE, w)
        return w


def _norm(s):
    """12.12: подписи в листе могут быть с единицами («Расход, л/100 км»), а в LABELS — без.
    Сравниваем без знаков, пробелов и регистра, иначе параметр молча не читается."""
    return re.sub(r'[^а-яa-z0-9]', '', str(s).lower())


def _num(s):
    try:
        return float(str(s).replace(' ', '').replace('\u00a0', '').replace('₽', '').replace(',', '.'))
    except ValueError:
        return None


def read_params(w):
    """Читаем параметры: строка-подпись в A, значение в B. Что не нашли — умолчания."""
    labels = {_norm(v): k for k, v in model.LABELS.items()}
    out, fixed = {}, {}
    block = ''
    for row in w.get_all_values():
        r = list(row) + ['', '', '']
        a, b = r[0].strip(), r[1]
        if a.startswith('ПАРАМЕТРЫ'):
            block = 'p'
            continue
        if a.startswith('ПОСТОЯННЫЕ'):
            block = 'f'
            continue
        if a.startswith('РЕЗУЛЬТАТЫ'):
            block = ''
            continue
        key = labels.get(_norm(a))
        if key and block == 'p':
            v = _num(b)
            if v is not None:
                out[key] = v
        elif a and block == 'f' and a not in ('Показатель',):
            v = _num(b)
            if v is not None:
                fixed[a] = v
    if fixed:
        out['fixed'] = fixed
    return out


def _rows(p):
    out = [['ПАРАМЕТРЫ', '', 'правьте значения в колонке B — /model пересчитает'],
           ['Показатель', 'Значение', 'Комментарий']]
    for key, label in model.LABELS.items():
        out.append([label, round(p[key], 2), ''])
    out += [['', '', ''],
            ['ПОСТОЯННЫЕ (₽/мес)', '', 'аренда, машина и т. п.'],
            ['Показатель', 'Значение', 'Комментарий']]
    for name, val in p['fixed'].items():
        out.append([name, round(val, 2), ''])
    out += [['', '', ''], ['РЕЗУЛЬТАТЫ', datetime.datetime.now().strftime('%d.%m.%Y %H:%M'), ''],
            ['Сценарий', 'Рейсов', 'Выручка, ₽']]
    for name, r in model.scenarios(p):
        out.append([f'{name} · топливо {model.money(r["fuel"])} · ЗП {model.money(r["salary"])} · '
                    f'налог {model.money(r["tax"])} · прибыль {model.money(r["profit"])} ₽',
                    round(r['trips'], 1), round(r['revenue'], 0)])
    base = model.calc(p)
    out.append(['Безубыточность, рейсов/мес',
                round(base['breakeven'], 1) if base['breakeven'] is not None else 'нет',
                'при текущей ставке, топливе и ЗП'])
    return out


def write(book, p):
    """Переписать лист параметрами и результатами. → лист."""
    w = _ws(book)
    rows = _rows(p)
    w.clear()
    w.update('A1', rows)
    try:  # шапка жирным, чтобы глазом цеплялось
        w.format('A1:C1', {'textFormat': {'bold': True}})
    except Exception:
        pass
    return w


def set_param(book, key, value):
    """Записать параметр в лист «Модель» (по подписи в колонке A) — бот делает это кнопками из чата."""
    w = _ws(book)
    label = model.LABELS.get(key)
    if not label:
        return False
    want = _norm(label)
    for i, r in enumerate(w.get_all_values(), 1):
        if _norm(r[0]) == want:
            w.update_cell(i, 2, value)
            return True
    return False
