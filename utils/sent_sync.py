"""Отправка оригиналов — по «Платёжному календарю» и письмам «Почта Бизнес» (Евгений 7.12: «Геотехнология и Мирончук
отправлены, почему бот их не видит?»). Письмо оформляли кнопкой «📮» — дата отправки и трек писались ТОЛЬКО в календарь
(F, M), а утренняя сводка и «📮 Документы» смотрят записи бота (docs.json, docs_sent) — там пусто. Теперь перед сводкой и
списками бот сверяет: у строки календаря есть дата отправки (F) / получения (G) / трек (M) → то же в записи счёта.
Заказ, вошедший в письмо вместе с другими (общий конверт №16+№18), берёт отправку соседа."""
import datetime
import json
import re

from utils import bank_store


def _iso(s):
    try:
        return datetime.datetime.strptime(str(s).strip()[:10], '%d.%m.%Y').date().isoformat()
    except ValueError:
        return ''


def _letters():
    try:
        from utils.pochta_letters import LETTERS
        with open(LETTERS, encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError, ImportError):
        return {}


def _calendar(rows):
    """→ ({строка основной таблицы: (отправка, получение, трек)}, {номер счёта: то же})."""
    from gs import pay_calendar
    by_main, by_bill = {}, {}
    for n, r in enumerate(rows[pay_calendar.FIRST - 1:], pay_calendar.FIRST):
        r = list(r) + [''] * 14
        rec = (_iso(r[5]), _iso(r[6]), re.sub(r'\D', '', str(r[12])), n)  # + номер строки календаря
        if str(r[11]).strip().isdigit():
            by_main[int(r[11])] = rec
        m = re.match(r'\s*Сч[её]т\s*№\s*(\d+)', str(r[4]))
        if m:
            by_bill[m.group(1)] = rec
    return by_main, by_bill


def index(rows, z):
    """→ (по строке основной таблицы, по номеру счёта, номер заказа → последняя строка основной таблицы)."""
    by_main, by_bill = _calendar(rows)
    last = {}
    for i, v in enumerate(z):  # номер заказа (Z) → последняя строка основной таблицы (старые номера повторяются)
        if str(v).strip().isdigit():
            last[str(v).strip()] = i + 1
    return by_main, by_bill, last


def row_of(d, by_main, by_bill, last):
    """Строка календаря этого счёта по ДАННЫМ (номер счёта, заказ), а не по запомненному cal_row: при сдвиге строк он
    устаревает (7.12: оплата №82 легла в строку Мирончука, №81 — в строку «Ракеты»)."""
    tid = str(d.get('track_id') or '')
    rec = by_bill.get(str(d.get('bill_no'))) or (by_main.get(last.get(tid)) if tid in last else None)
    return rec[3] if rec and len(rec) > 3 else None


def sync(rows=None, z=None, put=None):
    """→ [«№81 ООО Геотехнология СПб — отправлено 03.12»] — что отметил отправленным; put(строка, что, значение) — дописать
    пустые «Отправка»/«Трек» в календарь у заказов общего конверта (Евгений 7.12: «у второго письма не указан трек»)."""
    if rows is None:
        if put is None:
            from gs import pay_calendar as _pc
            put = _pc.put
        from gs import pay_calendar
        rows = pay_calendar._ws().get_all_values()
    if z is None:
        from gs.gs import _book
        from gs.sheets import main as sheet_main
        z = sheet_main(_book()).col_values(26)
    by_main, by_bill, last = index(rows, z)
    docs, letters = bank_store.load('docs'), _letters()
    found = {}
    for key, d in docs.items():
        if not d.get('bill'):
            continue
        tid = str(d.get('track_id') or '')
        found[key] = by_bill.get(str(d.get('bill_no'))) or (by_main.get(last.get(tid)) if tid in last else None)
    out = []
    for key, d in docs.items():
        own = found.get(key)  # строка календаря этого счёта (если есть)
        rec = own
        tid = str(d.get('track_id') or '')
        if not (rec and rec[0]) and tid:  # общий конверт: сосед по письму уже отправлен
            for t in (letters.get(f'armada-{tid}') or {}).get('tids') or []:
                other = next((found.get(k) for k, x in docs.items() if str(x.get('track_id')) == str(t) and found.get(k)
                              and found[k][0]), None)
                if other:
                    rec = other
                    break
        if not rec or not (rec[0] or rec[1] or rec[2]):
            continue
        if put and own and len(own) > 3:  # соседу по конверту отметили, а строка этого заказа в календаре пустая
            for what, i in (('sent', 0), ('track', 2)):
                if rec[i] and not own[i]:
                    put(own[3], what, rec[i])
                    out.append(f'№{d.get("bill_no")} — в календарь (строка {own[3]}) записал {"отправку" if i == 0 else "трек"} '
                               f'{rec[i] if i else rec[i][8:10] + "." + rec[i][5:7]} из общего конверта')
        change = {}
        if rec[0] and not d.get('docs_sent'):
            change['docs_sent'] = rec[0]
        if rec[1] and not d.get('docs_got'):
            change['docs_got'] = rec[1]
        if rec[2] and not d.get('track'):
            change['track'] = rec[2]
        if change:
            bank_store.save_doc(key, **change)
            if 'docs_sent' in change:
                out.append(f'№{d.get("bill_no")} {d.get("name", "")} — отправлено {change["docs_sent"][8:10]}.{change["docs_sent"][5:7]}')
    return out


def attach(bill_no, with_bill, put=None):
    """Счёт №bill_no ушёл в одном конверте со счётом №with_bill (Евгений 7.12: «счёт на 12 000 отправлен с предыдущим
    письмом Мирончуку»): дата отправки и трек — как у того письма, в записи бота и в календаре; оба заказа — в одном письме."""
    docs = bank_store.load('docs')
    key = next((k for k, d in docs.items() if str(d.get('bill_no')) == str(bill_no) and d.get('bill')), None)
    base = next((d for k, d in docs.items() if str(d.get('bill_no')) == str(with_bill) and d.get('docs_sent')), None)
    if not key or not base:
        return ''
    sent, track = base['docs_sent'], base.get('track') or ''
    bank_store.save_doc(key, docs_sent=sent, **({'track': track} if track else {}))
    tids = [str(base.get('track_id')), str(docs[key].get('track_id'))]
    try:  # письмо «Почта Бизнес» помнит оба заказа — для /konvert и /pechat
        from utils import pochta_otpravka as po
        for t in tids:
            po.remember(f'armada-{t}', tids=tids, **({'track': track} if track else {}))
    except Exception:
        pass
    if put is None:
        from gs import pay_calendar
        rows = pay_calendar._ws().get_all_values()

        def put(what, value):
            for i, r in enumerate(rows):
                if i >= pay_calendar.FIRST - 1 and re.match(r'\s*Сч[её]т\s*№\s*' + str(bill_no) + r'\b',
                                                             str((list(r) + [''] * 5)[4])):
                    pay_calendar.put(i + 1, what, value)
                    return i + 1
    row = put('sent', sent)
    if track:
        put('track', track)
    return f'№{bill_no} — отправлен вместе с №{with_bill} ({sent[8:10]}.{sent[5:7]}, трек {track or "—"}){f", строка {row}" if row else ""}'
