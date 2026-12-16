"""Лист «Платёжный календарь» (Евгений 26.11: «А в листе платёжный календарь нету?» → «Да делай»).

Столбцы (строка 7 — шапка, данные с 8-й): A № заказа за день · B Дата рейса · C Заказчик · D Сумма · E Условие оплаты ·
F Отправка документов · G Получение контрагентом · H Срок оплаты (формула) · I Дата оплаты · J Статус (формула) ·
K Дней на оплату (раб.) · L Строка в осн. таблице · M Трек-номер Почты России.
Срок считается от ПОЛУЧЕНИЯ документов (G) — так задумано в самом листе. Бот пишет A–G, I, K–M; формулы H и J
не трогает (кроме срока «30 дней» — там своя формула H = G + 30). Порядок листов и столбцов не меняем."""
import datetime

from gs.gs import _book
from gs.sheets import main as sheet_main, ws as sheet_ws, created as sheet_created  # 30.11: листы по gid
from utils.cash_word import is_cash  # 3.12: «безналичный» — не наличные

SHEET = 'Платёжный календарь'
FIRST = 8
TERM_DAYS = {'5': 5, '7': 7, '10': 10}
TERM_TEXT = {'5': '5 раб. дней', '7': '7 раб. дней', '10': '10 раб. дней', '30c': '30 дней', '0': 'Без срока'}
COLS = {'sent': 'F', 'got': 'G', 'paid': 'I', 'track': 'M', 'post': 'N', 'scans': 'O', 'post_online': 'Q'}  # N — «Почта, ₽» (26.11), O — сканы (1.12)


def _ws():
    return sheet_ws(_book(), SHEET)


def ru(iso_or_ru):
    """'2026-11-26' / '26.11.2026' / date → '26.11.2026' (таблица в русской локали поймёт как дату)."""
    if isinstance(iso_or_ru, (datetime.date, datetime.datetime)):
        return iso_or_ru.strftime('%d.%m.%Y')
    s = str(iso_or_ru or '').strip()
    if len(s) == 10 and s[4] == '-':
        return f'{s[8:10]}.{s[5:7]}.{s[:4]}'
    return s


def free_row(rows):
    """Первая строка с 8-й, где пусто в «Заказчик» и «Сумма» (формулы H/J там уже стоят)."""
    for i in range(FIRST - 1, len(rows)):
        r = rows[i] + [''] * 4
        if not str(r[2]).strip() and not str(r[3]).strip():
            return i + 1
    return max(len(rows) + 1, FIRST)


def _main_row(track_id):
    """(строка в осн. таблице, № заказа за день) по номеру заказа в столбце Z."""
    if not track_id:
        return '', ''
    from gs.gs import find_id
    row = find_id(str(track_id))
    day_no = sheet_main(_book()).acell(f'H{row}').value or ''
    return row, day_no


STATUS = ('=IF(AND(C{r}="";D{r}="");"";IF(I{r}<>"";"Оплачено";IF(H{r}="";"Ожидает документы";IF(H{r}<TODAY();'
          '"Просрочено";IF(H{r}=TODAY();"Должно поступить";"Срок идёт")))))')  # как в заготовленных строках листа


def row_values(rec, main_row='', day_no=''):
    term = str(rec.get('term') or '0')
    cond = f'Счёт №{rec.get("bill_no", "")}; {TERM_TEXT.get(term, term)} с получения документов'
    if term == '0':
        cond = f'Счёт №{rec.get("bill_no", "")}; без срока'
    if rec.get('cond'):  # 1.12: условие — как в заявке заказчика (а не «без срока»)
        cond = (f'Счёт №{rec["bill_no"]}; ' if rec.get('bill_no') else '') + rec['cond']
    return [day_no, ru(rec.get('load_date', '')), rec.get('name', ''), float(rec.get('amount') or 0), cond,
            ru(rec.get('docs_sent', '')), ru(rec.get('docs_got', ''))], \
        [ru(rec.get('paid_at') or rec.get('paid') or '') if rec.get('status') == 'paid' else ''], \
        [rec.get('days') or TERM_DAYS.get(term, ''), main_row, "'" + rec['track'] if rec.get('track') else '']


def row_of_trip(rows, main_row):
    """Строка календаря этого рейса (столбец L = строка в основной таблице) или None."""
    if not main_row:
        return None
    for i in range(FIRST - 1, len(rows)):
        if str((rows[i] + [''] * 12)[11]).strip() == str(main_row):
            return i + 1
    return None


def _row_by_data(rows, rec, main_row=''):
    """Строка календаря счёта по данным: номер счёта (E, «Счёт №…») или рейс (L) — как pay_cal.verified_row."""
    from utils import sent_sync
    try:
        by_main, by_bill, _ = sent_sync.index(rows, [])
    except Exception:
        return None
    tid = str(rec.get('track_id') or '')
    last = {tid: main_row} if tid and main_row else {}
    return sent_sync.row_of(rec, by_main, by_bill, last)


def add(rec):
    """Новая строка по счёту → номер строки. Уже есть — обновить её.
    16.12 (аудит 2.10): строку ищем по номеру счёта/рейсу (а не только по точному названию заказчика),
    ручные H/J не перезаписываем (только пустые/формулы)."""
    ws = _ws()
    rows = ws.get_all_values()
    try:
        main_row, day_no = _main_row(rec.get('track_id'))
    except Exception:
        main_row, day_no = '', ''
    found = _row_by_data(rows, rec, main_row)
    if found:
        i = found
    else:
        i = rec.get('cal_row')
        if not (i and i <= len(rows) and (rows[i - 1] + [''] * 3)[2] == rec.get('name')):
            i = row_of_trip(rows, main_row) or free_row(rows)  # 1.12: строка рейса уже есть (с закрытия) — обновить её
    # 1.12: свободная строка — это подсказка «Новая строка: …» (ячейки A:L объединены — всё, что пишем в B–L, пропадает;
    # так «Ракета» осталась пустой) → вставить чистую строку над подсказкой; и снять объединение на всякий случай
    if str((rows[i - 1] if i <= len(rows) else [''])[0]).startswith('Новая строка'):
        ws.insert_row([], index=i, value_input_option='USER_ENTERED')
        rows.insert(i - 1, [])
    try:
        ws.unmerge_cells(f'A{i}:O{i}')
    except Exception:
        pass
    a_g, i_col, k_m = row_values(rec, main_row, day_no)
    old = (rows[i - 1] if i <= len(rows) else []) + [''] * 15  # 1.12: обновление строки не стирает отправку,
    a_g = [v if v not in ('', None) else old[n] for n, v in enumerate(a_g)]  # получение, оплату, трек, вписанные раньше
    i_col = [i_col[0] or old[8]]
    k_m = [v if v not in ('', None) else old[10 + n] for n, v in enumerate(k_m)]
    ws.update(f'A{i}:G{i}', [a_g], value_input_option='USER_ENTERED')
    ws.update(f'I{i}', [i_col], value_input_option='USER_ENTERED')
    ws.update(f'K{i}:M{i}', [k_m], value_input_option='USER_ENTERED')
    # 1.12: ниже заготовленных строк формул нет («Геотехнология»: статус пустой) — ставим срок и статус всегда
    if i > FIRST:  # 1.12: оформление новой строки — как у первой строки данных (₽, даты, рамки, шрифт)
        try:
            ws.spreadsheet.batch_update({'requests': [{'copyPaste': {
                'source': {'sheetId': ws.id, 'startRowIndex': FIRST - 1, 'endRowIndex': FIRST, 'startColumnIndex': 0,
                           'endColumnIndex': 15},
                'destination': {'sheetId': ws.id, 'startRowIndex': i - 1, 'endRowIndex': i, 'startColumnIndex': 0,
                                'endColumnIndex': 15}, 'pasteType': 'PASTE_FORMAT'}}]})
        except Exception:
            pass
    h = f'=IF(G{i}="";"";G{i}+30)' if str(rec.get('term')) == '30c' else f'=IF(OR(G{i}="";K{i}="");"";WORKDAY(G{i};K{i};Праздники!$A$2:$A$300))'
    # 16.12 (аудит 2.10): ручные H (срок) и J (статус письма/оплаты) не затираем — пишем только пустое или формулу
    old_h, old_j = str(old[7]).strip(), str(old[9]).strip()
    if not old_h or old_h.startswith('='):
        ws.update(f'H{i}', [[h]], value_input_option='USER_ENTERED')
    if not old_j or old_j.startswith('='):
        ws.update(f'J{i}', [[STATUS.format(r=i)]], value_input_option='USER_ENTERED')
    return i


def _scans_write(row, text):
    """Записать O как есть (шапка столбца — если её ещё нет)."""
    ws = _ws()
    if not (ws.acell('O7').value or '').strip():
        ws.update('O7', [['Фото документов по e-mail']], value_input_option='USER_ENTERED')  # слова Евгения 1.12
    ws.update(f'O{row}', [[str(text or '')]], value_input_option='USER_ENTERED')


def put(row, what, value):
    """what: 'sent' | 'got' | 'paid' (дата), 'track' (текст) или 'scans' (O).
    16.12 (аудит 2.10): 'scans' дописывается к прежней пометке, а не затирает её."""
    if what == 'scans':
        add_scans_row(row, value)
        return
    val = "'" + str(value) if what == 'track' else value if what in ('post', 'post_online') else ru(value)  # трек — текстом
    _ws().update(f'{COLS[what]}{row}', [[val]], value_input_option='USER_ENTERED')


def mark_scans(track_id, text):
    """1.12 (Евгений: «пометил где-нибудь, что „Ракете“ фото уже отправили?»): строка рейса (по столбцу L) → O.
    16.12: дописывает к прежней пометке (совместимо со старыми вызовами)."""
    main_row, _ = _main_row(track_id)
    rows = _ws().get_all_values()
    row = row_of_trip(rows, main_row)
    if row:
        add_scans_row(row, text)
    return row


def add_scans_row(row, text):
    """16.12: дописать к O (столбец «Фото документов по e-mail») в строку, не затирая прежнюю пометку."""
    if not row:
        return 0
    rows = _ws().get_all_values()
    old = str((rows[row - 1] + [''] * 20)[14]).strip() if row - 1 < len(rows) else ''
    if text and text not in old:
        _scans_write(row, (old + '; ' + text) if old else text)
    return row


def add_scans(track_id, text):
    """16.12: дописать к O, не затирая прежнюю пометку (напр. «11.12 трек … → почта»): «старое; новое»."""
    main_row, _ = _main_row(track_id)
    rows = _ws().get_all_values()
    row = row_of_trip(rows, main_row)
    return add_scans_row(row, text) if row else 0


def unpaid_rows():
    """[(строка, заказчик, сумма)] — есть заказчик и сумма, нет «Даты оплаты» (I)."""
    rows = _ws().get_all_values()
    out = []
    for i in range(FIRST - 1, len(rows)):
        r = rows[i] + [''] * 10
        if str(r[2]).strip() and str(r[3]).strip() and not str(r[8]).strip():
            out.append((i + 1, r[2], r[3]))
    return out


def unsent_rows():
    """[(строка, заказчик, сумма, дата рейса)] — документы ещё не отправлены (F пусто), рейс не оплачен наличными."""
    rows = _ws().get_all_values()
    out = []
    for i in range(FIRST - 1, len(rows)):
        r = rows[i] + [''] * 10
        if str(r[2]).strip() and str(r[3]).strip() and not str(r[5]).strip() and not is_cash(r[4]):
            out.append((i + 1, r[2], r[3], r[1]))
    return out


def clear_trip(track_id):
    """1.12: рейс вошёл в общий счёт — его отдельную строку очистить (A:O). → номер строки или None."""
    main_row, _ = _main_row(track_id)
    ws = _ws()
    row = row_of_trip(ws.get_all_values(), main_row)
    if row:
        ws.update(f'A{row}:O{row}', [[''] * 15], value_input_option='USER_ENTERED')
    return row
