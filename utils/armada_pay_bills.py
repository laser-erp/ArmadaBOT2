"""Оплата счетов по данным Точки → календарь АРМАДЫ (24.12.2026).

Было: bank_jobs.check читал docs.json бота и для каждого счёта спрашивал Точку. Теперь строки берутся из
платёжного календаря АРМАДЫ (строки с externalInvoiceId — счёт Точки), оплата пишется в АРМАДУ,
а docs.json только синхронизируется для остальных функций бота.
"""
import datetime
import logging

def _rub(kop):
    return f'{int(kop or 0) / 100:,.0f}'.replace(',', ' ')


def check(tochka, code, today=None):
    """→ тексты админам по счетам, которые банк уже оплатил (bill_status = payment_paid)."""
    from utils import armada_pay_rows as A, armada_pay_write as W
    today = str(today or datetime.date.today().isoformat())[:10]
    out = []
    for r in A.raw_rows():
        if not r or not r.get('isOpen') or not r.get('externalInvoiceId'):
            continue
        no = str(r.get('externalInvoiceNo') or '').strip()
        try:
            status = tochka.bill_status(code, r['externalInvoiceId'])
        except Exception:
            logging.exception('Точка: статус счёта %s', no)
            continue
        if status != 'payment_paid':
            continue
        res = W.mark_paid(A.key_of(r), amount_kop=r.get('remainingKop'), paid_at=today,
                          comment=f'Оплата по счёту №{no} (Точка)', how='банк сопоставил со счётом')
        if not res.get('ok') or res.get('idempotent'):
            continue
        tid = str((r.get('legacy') or {}).get('trackId') or '').strip()
        out.append(f'💰 Оплачен счёт №{no}: {r.get("customerName") or ""}, '
                   f'{_rub(r.get("remainingKop") or r.get("amountKop"))} ₽'
                   + (f' (заказ №{tid})' if tid else ''))
    return out
