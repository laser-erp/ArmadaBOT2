"""Лист «Заказчики»: откуда пришёл заказчик (Евгений 23.11: «первый раз с Авито, а потом напрямую»).

Источник — у заказчика (первое обращение), не у заказа: спрашиваем один раз, повторные заказы берут его отсюда.
Лист создаётся сам последним (порядок листов не трогаем). Столбцы: Заказчик · Откуда пришёл · Первый заказ · Кто записал.
"""
import datetime
import re

from gs.gs import _book
from gs.sheets import main as sheet_main, ws as sheet_ws, created as sheet_created  # 30.11: листы по gid

SHEET = 'Заказчики'
HEAD = ['Заказчик', 'Откуда пришёл', 'Первый заказ', 'Кто записал']
SOURCES = ['Авито', 'Знакомые', 'Биржа / ТК', 'Сайт', 'Сам нашёл', 'Не помню']


def norm(name):
    """«ООО «Келле» » → «келле»: без кавычек, ООО/ИП, регистра, ё, лишних пробелов."""
    s = str(name or '').lower().replace('ё', 'е')
    s = re.sub(r'[«»"\'()]', ' ', s)
    # 2.12: в листе «Заказчики» названия полностью — «Общество с ограниченной ответственностью «Ракета»» = «ООО «Ракета»»
    s = re.sub(r'(?:публичное |закрытое |открытое )?(?:акционерное общество|общество с ограниченной ответственностью)'
               r'|индивидуальный предприниматель', ' ', s)
    s = re.sub(r'\b(ооо|оао|зао|пао|ао|ип|тк|гк)\b', ' ', s)
    return re.sub(r'\s+', ' ', s).strip()


def same(a, b):
    """Один и тот же заказчик? 30.11 (Евгений: «ИП Мирончук» и «ИП Мирончук Константин Олегович» — один
    контрагент): у ИП — та же фамилия, а имя/отчество или инициалы не противоречат («К.О.» = «Константин Олегович»)."""
    na, nb = norm(a), norm(b)
    if not na or not nb:
        return False
    if na == nb:
        return True
    ip = re.search(r'(?i)\bип\b|индивидуальн', f'{a} {b}')
    wa, wb = re.findall(r'[а-яa-z0-9-]+', na), re.findall(r'[а-яa-z0-9-]+', nb)
    if not (ip and wa and wb and wa[0] == wb[0] and len(wa[0]) >= 3):
        return False
    short, full = (wa[1:], wb[1:]) if len(wa) <= len(wb) else (wb[1:], wa[1:])
    return all(i < len(full) and full[i].startswith(w[0]) and (len(w) == 1 or full[i] == w) for i, w in enumerate(short))


def _sheet():
    book = _book()
    try:
        ws = sheet_ws(book, SHEET)
    except Exception:
        ws = None
    if ws is not None:
        if getattr(ws, 'col_count', 14) < 14:  # 30.11: в листе 4 столбца, реквизиты пишем в E–N → «exceeds grid limits»
            ws.add_cols(14 - ws.col_count)
        return ws
    ws = book.add_worksheet(SHEET, rows=500, cols=14)
    sheet_created(SHEET, ws)
    ws.update('A1', [HEAD])
    return ws


def inn_of(name, inn=''):
    """30.11 (Евгений: «сравнение должно быть по ИНН и у ИП, и у ООО»): ИНН — данный, иначе из того, что бот уже
    знает (названия → ИНН из заявок, карточек, счетов), с учётом «ИП Фамилия» = «ИП Фамилия Имя Отчество»."""
    if inn:
        return str(inn)
    try:
        from utils import bank_store
        names = bank_store.load('names')
    except Exception:
        return ''
    low = str(name or '').strip().lower()
    return names.get(low) or next((v for k, v in names.items() if same(k, name)), '')


def _find(rows, name, inn=''):
    """Строка заказчика: сначала по ИНН (столбец E), нет ИНН/строки — по названию."""
    inn = inn_of(name, inn)
    if inn:
        hit = next((i for i, r in enumerate(rows[1:], start=2) if len(r) > 4 and r[4].strip() == inn), None)
        if hit:
            return hit
    return next((i for i, r in enumerate(rows[1:], start=2) if r and same(r[0], name)), None)


def find_source(name, inn=''):
    """Источник заказчика или None, если ещё не записан."""
    if not norm(name) and not inn:
        return None
    rows = _sheet().get_all_values()
    i = _find(rows, name, inn)
    row = rows[i - 1] if i else []
    return row[1].strip() if len(row) > 1 and row[1].strip() else None


def save_source(name, source, who='', today=None, inn=''):
    ws = _sheet()  # 25.11: строку мог уже завести бот с реквизитами — источник пишем в неё, без дубля (30.11: по ИНН)
    rows = ws.get_all_values()
    inn = inn_of(name, inn)
    found = _find(rows, name, inn)
    row = found or len(rows) + 1  # 1.12: не по столбцу A — строку без названия (ИНН есть) затирало
    day = (today or datetime.date.today()).strftime('%d.%m.%Y')
    ws.update(f'A{row}', [[str(name).strip(), source, day, who]])
    if inn and not found:
        ws.update(f'E{row}', [[inn]])
    return row


# 25.11 (Евгений «переносим»): реквизиты контрагентов — тоже здесь, столбцы справа (E–N), видно и можно поправить.
# Бот читает отсюда перед каждым счётом (правка в таблице сразу идёт в документ) и дописывает новое.
REQ_HEAD = ['ИНН', 'КПП', 'Р/с', 'БИК', 'К/с', 'Банк', 'Юр. адрес', 'Почтовый адрес (оригиналы)', 'Почта', 'Срок оплаты']


def _row_of(rows, inn, name):
    return _find(rows, name, inn)


def get_client(inn, name=''):
    """{name, req{...}, post_address, email, term} из листа; нет строки — {}."""
    rows = _sheet().get_all_values()
    i = _row_of(rows, inn, name)
    if not i:
        return {}
    r = rows[i - 1] + [''] * 14
    req = {'kpp': r[5], 'bankCorrAccount': r[8], 'bankName': r[9], 'legalAddress': r[10]}
    if r[6] and r[7]:
        req['accountId'] = f'{r[6]}/{r[7]}'
    # 2.12 (Евгений): срок оплаты — только в платёжном календаре; столбец N листа бот не читает и не пишет
    out = {'name': r[0], 'req': {k: v.strip() for k, v in req.items() if v.strip()},
           'post_address': r[11].strip(), 'email': r[12].strip()}
    return {k: v for k, v in out.items() if v}


def _name_of(inn):
    """1.12: название по ИНН из заявок (строка «Альтернативных линий» появилась без названия), сокращённо."""
    try:
        from utils import zayavka_queue as zq
        return next((zq.customer_name(m['fields']) for _, m in reversed(zq._all())
                     if (m.get('fields') or {}).get('inn') == inn and zq.customer_name(m['fields'])), '')
    except Exception:
        return ''


def put_client(inn, data):
    """Записать/обновить строку контрагента (по ИНН или названию; нет — новая строка внизу)."""
    ws = _sheet()
    if not ws.acell('E1').value:
        ws.update('E1', [REQ_HEAD])
    rows = ws.get_all_values()
    i = _row_of(rows, inn, data.get('name', ''))
    req = data.get('req', {})
    rs, bik = (req.get('accountId', '/').split('/') + [''])[:2]
    values = [inn, req.get('kpp', ''), rs, bik, req.get('bankCorrAccount', ''), req.get('bankName', ''),
              req.get('legalAddress', ''), data.get('post_address', ''), data.get('email', '')]  # E–M, без N (2.12)
    if i:  # 1.12: пустое не затирает записанное («Ратибор»: фото карточки без КПП/р/с стёрло их в таблице)
        old = (rows[i - 1] + [''] * 14)[4:13]
        values = [v if str(v).strip() else old[n] for n, v in enumerate(values)]
    if not i:
        i = len(rows) + 1  # 1.12: по последней строке листа, а не по столбцу A (строку без названия затирало)
        ws.update(f'A{i}', [[data.get('name') or _name_of(inn), '', '', 'бот (реквизиты)']])
    elif not (rows[i - 1] + [''])[0].strip() and (data.get('name') or _name_of(inn)):
        ws.update(f'A{i}', [[data.get('name') or _name_of(inn)]])  # строка без названия — дописать
    ws.update(f'E{i}', [values])
    return i
