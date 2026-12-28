"""Уведомление о начислении ЗП (28.12.2026, правило 35): сумма — только из Армады.

Отправляем админам один раз на заказ и один раз при изменении суммы. Отметка — bank_store
`payroll_notified` (файл бота), а не своя логика расчёта. После закрытия заказа связка
бот → Армада идёт в фоне, поэтому несколько попыток ждём появления closedAt/начисления.
"""
import datetime
import logging
import threading
import time

from utils import bank_store

KEY = 'payroll_notified'
LOCK = threading.RLock()


def _now():
    return datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def _rub(x):
    try:
        n = int(round(float(x or 0)))
    except Exception:
        n = 0
    return f'{n:,}'.replace(',', ' ') + ' ₽'


def text(track_id, amount, prev=0):
    """Текст уведомления: новое начисление или изменение суммы."""
    if prev and abs(float(prev) - float(amount)) >= 0.004:
        return f'💰 ЗП за заказ №{track_id} изменилась: {_rub(amount)} (было {_rub(prev)})'
    return f'💰 Начислено ЗП: заказ №{track_id} — {_rub(amount)}'


def notify_once(track_id, force=False):
    """Одна попытка. → sent / changed / same / not_ready / no_pay / error."""
    from utils import armada_payroll_pull as ap
    try:
        o = ap.order(track_id, force=force)
    except Exception:
        return 'error'
    if not o or not o.get('counted'):
        return 'not_ready'
    amount = float(o.get('driverPay') or 0)
    if amount <= 0:
        return 'no_pay'
    oid = str(o.get('orderId') or '')
    with LOCK:
        data = bank_store.load(KEY) or {}
        rec = data.get(str(track_id)) or {}
        prev = float(rec.get('amount') or 0)
        if rec and abs(prev - amount) < 0.004 and str(rec.get('orderId') or oid) == oid:
            return 'same'
        try:
            from utils.service import notify
            import config
            notify(config.admin, text(track_id, amount, prev if rec else 0))
        except Exception:
            logging.exception('ЗП: не отправили уведомление по заказу %s', track_id)
            return 'error'
        data[str(track_id)] = {'orderId': oid, 'amount': round(amount, 2), 'at': _now()}
        bank_store.save(KEY, data)
        return 'changed' if prev and abs(prev - amount) >= 0.004 else 'sent'


def start(track_id, attempts=4, delay=2.0):
    """После закрытия заказа: в фоне дождаться начисления в Армаде и уведомить один раз."""
    def run():
        for i in range(max(1, int(attempts))):
            try:
                if notify_once(track_id, force=True) in ('sent', 'changed', 'same'):
                    return
            except Exception:
                logging.exception('ЗП: уведомление по заказу %s', track_id)
            if i < attempts - 1:
                time.sleep(delay)
    threading.Thread(target=run, daemon=True).start()
