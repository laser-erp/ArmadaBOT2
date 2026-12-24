"""Оплата — по «Платёжному календарю» (Евгений 8.12: «Ратибор висит в неоплаченных, хотя они оплатили и оплата уже есть
в календаре, а бот пишет, что не оплачено»). Счёт №79 у бота был с чужим ИНН — платёж из банка к нему не привязался.
Теперь: в календаре у строки «Счёт №N» есть «Дата оплаты» (I) или статус «Оплачено» (J) → счёт №N в боте оплачен."""
import datetime
import re

from utils import bank_store


def _iso(s):
    try:
        return datetime.datetime.strptime(str(s).strip()[:10], '%d.%m.%Y').date().isoformat()
    except ValueError:
        return ''


def paid_bills(rows):
    """{номер счёта: дата оплаты ISO} из строк календаря."""
    out = {}
    for r in rows[7:]:
        r = list(r) + [''] * 20
        if len(r) > 18 and r[18] == 'armada' and not r[17]:
            continue  # 24.12: счёт заказа АРМАДЫ (не счёт Точки) — docs.json не трогаем
        m = re.match(r'\s*Сч[её]т\s*№\s*(\d+)', str(r[4]))
        if m and (_iso(r[8]) or 'оплачено' in str(r[9]).lower() and 'не' not in str(r[9]).lower()):
            out[m.group(1)] = _iso(r[8]) or datetime.date.today().isoformat()
    return out


def sync(rows=None):
    """→ [«№79 ООО «Ратибор» — 27.11»] — что отметил оплаченным по календарю."""
    if rows is None:
        from utils import armada_pay_rows
        rows = armada_pay_rows.rows()
    paid, done = paid_bills(rows), []
    for key, d in bank_store.load('docs').items():
        no = str(d.get('bill_no') or '')
        if d.get('bill') and d.get('status') != 'paid' and no in paid:
            bank_store.save_doc(key, status='paid', paid=paid[no], paid_at=paid[no], paid_by='календарь')  # 16.12: и paid, и paid_at
            done.append(f'№{no} {d.get("name", "")} — {paid[no][8:10]}.{paid[no][5:7]}')
    return done
