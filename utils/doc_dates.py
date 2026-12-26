"""Даты счёта и акта (Евгений 26.12): счёт — дата заявки, акт — дата окончания перевозки.

Порядок источников — как в АРМАДЕ (agent-23, armada-api/src/tochka/doc-dates.js): для счёта
o.date → o.vehicleAt → o.createdAt; для акта o.closedAt → unloadedAt/unloadAt/finishAt/endAt →
последняя точка маршрута. Заказ читаем по треку через armada_sync._get_order (чтение; ошибки не
ломают выставление). Если заказ недоступен — берём то, что есть у бота: дату заявки, факты
выгрузки (unload_facts), окончание рейса (trip_times), дату закрытия/выгрузки. Нет даты — поле
date в Точку не передаём (банк поставит сегодняшнюю, как было раньше)."""
import datetime
import logging
import re
from zoneinfo import ZoneInfo

MSK = ZoneInfo('Europe/Moscow')


def day(value):
    """Дата/метка времени/дд.мм.гггг → 'ГГГГ-ММ-ДД' по Москве; нет даты — ''."""
    if isinstance(value, datetime.datetime):
        dt = value if value.tzinfo else value.replace(tzinfo=MSK)
        return dt.astimezone(MSK).date().isoformat()
    if isinstance(value, datetime.date):
        return value.isoformat()
    s = str(value or '').strip()
    if not s:
        return ''
    if re.match(r'^\d{4}-\d{2}-\d{2}$', s):
        try:
            return datetime.date.fromisoformat(s).isoformat()
        except ValueError:
            return ''
    if 'T' in s or ' ' in s:
        try:
            dt = datetime.datetime.fromisoformat(s.replace('Z', '+00:00'))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=MSK)
            return dt.astimezone(MSK).date().isoformat()
        except ValueError:
            pass
    for fmt in ('%d.%m.%Y', '%d.%m.%y'):
        try:
            return datetime.datetime.strptime(s[:10], fmt).date().isoformat()
        except ValueError:
            pass
    return ''


def order_bill(order):
    """Дата заявки для счёта: дата заказа/подачи, иначе создания (как в АРМАДЕ)."""
    o = order or {}
    return day(o.get('date')) or day(o.get('vehicleAt')) or day(o.get('createdAt'))


def order_act(order):
    """Дата окончания перевозки для акта: закрытие, факт выгрузки, последняя точка маршрута."""
    o = order or {}
    for key in ('closedAt', 'unloadedAt', 'unloadAt', 'finishAt', 'endAt'):
        d = day(o.get(key))
        if d:
            return d
    last = ''
    for p in o.get('routePoints') or []:
        if not isinstance(p, dict) or p.get('cancelledAt'):
            continue
        d = day(p.get('doneAt'))
        if d and d > last:
            last = d
    if last:
        return last
    for key in ('loadedAt', 'arrivedAt', 'departAt', 'createdAt'):
        d = day(o.get(key))
        if d:
            return d
    return ''


def order(track_id):
    """Заказ АРМАДЫ по треку бота (только чтение; нет заказа/связи/сети — {})."""
    if not track_id:
        return {}
    try:
        from utils import armada_sync, armada_track_map
        oid = armada_track_map.mapped(track_id)
        return armada_sync._get_order(oid) if oid else {}
    except Exception as e:
        logging.info('даты счёта/акта: заказ АРМАДЫ по треку %s не прочитан: %s', track_id, e)
        return {}


def bill_day(order_obj, info):
    """Дата счёта: из заказа, иначе дата заявки (load_date из заявки/таблицы)."""
    return order_bill(order_obj) or day((info or {}).get('load_date'))


def _bot_act_day(info):
    tid = (info or {}).get('track_id')
    if tid:
        try:
            from utils import unload_facts
            d = day((unload_facts.get(tid) or {}).get('depart_date'))
            if d:
                return d
        except Exception:
            logging.exception('даты акта: факт выгрузки по заказу %s', tid)
        try:
            from utils import trip_times
            d = day((trip_times.get(tid) or {}).get('finish'))
            if d:
                return d
        except Exception:
            logging.exception('даты акта: окончание рейса по заказу %s', tid)
    return day(info.get('unload_date')) or day(info.get('load_date'))


def act_day(order_obj, info):
    """Дата акта: окончание перевозки из заказа, иначе факты бота (выгрузка/финиш/закрытие)."""
    return order_act(order_obj) or _bot_act_day(info or {})
