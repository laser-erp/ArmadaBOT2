"""Строки «Платёжного календаря» АРМАДЫ в формате прежнего листа Google (24.12.2026).

Зачем: сводка 10:00, напоминания и «💳 Оплаты» читали свой Google-лист (gs.pay_calendar). Источник истины —
АРМАДА: GET /payments/calendar/bot/state. Здесь строки АРМАДЫ раскладываются по тем же столбцам, что ждут
utils/pay_view/pay_ask/pay_remind (A…P), плюс номер заказа бота в столбце Q (служебный).
Ключ строки — короткий стабильный хэш externalKey: он попадает в callback-кнопки Telegram (лимит 64 байта).
"""
import hashlib

FIRST = 8  # как в листе: 7 строк шапки, данные с 8-й
_B36 = '0123456789abcdefghijklmnopqrstuvwxyz'
_TRACK, _INV_ID, _SRC = 16, 17, 18  # служебные Q/R/S: заказ бота, счёт Точки, источник


def space():
    from utils import armada_paycal
    return armada_paycal._space()


def raw_rows(space=None):
    from utils import armada_paycal
    return armada_paycal._state_rows(space or armada_paycal._space())


def _ru(s):
    """ISO 'YYYY-MM-DD' → 'DD.MM.YYYY' (как в листе)."""
    s = str(s or '').strip()
    if len(s) >= 10 and s[4] == '-':
        return f'{s[8:10]}.{s[5:7]}.{s[:4]}'
    return s


def _rub(kop):
    rub = int(kop or 0) / 100
    s = f'{rub:,.2f}'.replace(',', ' ').replace('.', ',')
    if s.endswith(',00'):
        s = s[:-3]
    return s + ' ₽'


def _b36(n, width=5):
    out = ''
    for _ in range(width):
        n, r = divmod(n, 36)
        out = _B36[r] + out
    return out


def key_of(r):
    """Короткий стабильный ключ строки (6 символов) по externalKey."""
    ext = str((r or {}).get('externalKey') or (r or {}).get('calendarId') or '')
    if not ext:
        return ''
    h = int.from_bytes(hashlib.sha1(ext.encode('utf-8')).digest()[:5], 'big')
    return 'k' + _b36(h, 5)


def _bot_track(r):
    """Номер заказа бота для писем: legacy.trackId или orderId bot-track-N."""
    legacy = (r or {}).get('legacy') or {}
    tid = str(legacy.get('trackId') or '').strip()
    if tid:
        return tid
    oid = str((r or {}).get('orderId') or '')
    if oid.startswith('bot-track-'):
        return oid[len('bot-track-'):]
    return ''


def _condition(r, cash):
    """Условие E: начинается с «Счёт №N» (bill_of), затем условие; наличные/безнал — как в АРМАДЕ."""
    terms = str((r or {}).get('termsText') or '').strip()
    parts = []
    no = str((r or {}).get('externalInvoiceNo') or '').strip()
    if no:
        parts.append(f'Счёт №{no}')
    parts.append('Наличные' if cash else 'Безналичный расчёт')
    if terms:
        parts.append(terms)
    return '; '.join(parts)


def to_row(r):
    """Сырая строка АРМАДЫ → строка календаря (как A…P листа + служебный Q)."""
    r = r or {}
    cash = bool(r.get('isCash')) or str(r.get('termKind') or '') == 'cash'
    state = str(r.get('paymentState') or '')
    paid = state == 'paid'
    # частично оплаченная строка: в долг/список идёт остаток, а не вся сумма
    amount_kop = int(r.get('amountKop') or 0)
    if state == 'partial' and r.get('remainingKop') is not None:
        amount_kop = int(r.get('remainingKop') or 0)
    paid_at = _ru(r.get('paidAt') or r.get('lastPaidAt'))
    paid_mark = paid_at if paid else ''
    if paid and not paid_mark:
        paid_mark = 'оплачено'
    row = [''] * 19
    row[0] = str(r.get('orderSeq') or '')
    row[1] = _ru(r.get('tripDate'))
    row[2] = str(r.get('customerName') or '').strip()
    row[3] = _rub(amount_kop)
    row[4] = _condition(r, cash)
    row[5] = _ru(r.get('docsSentAt'))
    row[6] = _ru(r.get('docsReceivedAt'))
    row[7] = _ru(r.get('dueDate'))
    row[8] = paid_mark
    row[9] = str(r.get('statusLabel') or '')
    row[10] = r.get('termDays') if r.get('termDays') not in (None, 0) else ''
    row[11] = key_of(r)
    row[12] = str(r.get('trackNo') or '')
    row[15] = _ru(r.get('promisedDate'))
    row[_TRACK] = _bot_track(r)
    row[_INV_ID] = str(r.get('externalInvoiceId') or '')
    row[_SRC] = str(r.get('source') or '')
    return row


def rows(state=None):
    """Строки листа: 7 шапок + данные. Скрываем отменённые/архивные и строки без заказчика/суммы."""
    raw = raw_rows() if state is None else list(state or [])
    out = [[''] * 19 for _ in range(FIRST - 1)]
    for r in raw:
        if not r or r.get('cancelledAt') or r.get('archivedAt'):
            continue
        if not str(r.get('customerName') or '').strip() or int(r.get('amountKop') or 0) <= 0:
            continue
        out.append(to_row(r))
    return out


def _keys(keys):
    if isinstance(keys, str):
        return [k.strip() for k in keys.split(',') if k.strip()]
    return [str(k).strip() for k in (keys or []) if str(k).strip()]


def find(rows_, keys):
    wanted = set(_keys(keys))
    return [r for r in (rows_ or [])[FIRST - 1:] if str(r[11]).strip() in wanted]


def track_ids(keys, rows_=None):
    """Номер заказа бота по ключам строк (для адресов/переписки письма об оплате)."""
    for r in find(rows() if rows_ is None else rows_, keys):
        tid = str(r[_TRACK]).strip() if len(r) > _TRACK else ''
        if tid:
            return tid
    return ''
