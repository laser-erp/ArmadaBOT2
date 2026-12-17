"""Что бот знает о деньгах (files/bank/*.json; выкладка files/ не трогает).

docs.json   — документы по заказам: {track_id: {bill, act, inn, name, amount, due, status, paid_at, ...}}
clients.json — по заказчику (ИНН): срок оплаты, почта, тип (ip/company)
state.json  — какие поступления уже видели, accountId/customerCode
closed.json — дата закрытия заказа водителем (= дата выгрузки в акте)
"""
import json
import os
import threading

BASE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'files', 'bank')
_LOCK = threading.RLock()  # 26.11: календарь пишет из фонового потока — не затирать друг друга; 16.12: и save()


def _path(name):
    os.makedirs(BASE, exist_ok=True)
    return os.path.join(BASE, name + '.json')


def load(name):
    try:
        with open(_path(name), encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def save(name, data):
    """Атомарно (уникальный tmp → os.replace) и под локом: общий .tmp двух потоков/процессов не бьётся,
    читатель не видит недописанный JSON (16.12, аудит 3.5)."""
    path = _path(name)
    with _LOCK:
        tmp = f'{path}.{os.getpid()}.{threading.get_ident()}.tmp'
        try:
            with open(tmp, 'w', encoding='utf-8') as f:
                json.dump(data, f, ensure_ascii=False, indent=1)
            os.replace(tmp, path)
        finally:
            if os.path.exists(tmp):
                try:
                    os.remove(tmp)
                except OSError:
                    pass
    return data


def doc(key):
    return load('docs').get(str(key), {})


def save_doc(_key, **changes):
    with _LOCK:
        docs = load('docs')
        docs[str(_key)] = {**docs.get(str(_key), {}), **changes}
        save('docs', docs)
        return docs[str(_key)]


def client(inn):
    return load('clients').get(str(inn), {})


def save_client(inn, **changes):
    data = load('clients')
    data[str(inn)] = {**data.get(str(inn), {}), **changes}
    save('clients', data)
    _to_sheet(str(inn), data[str(inn)])
    try:  # бот → АРМАДА: новый/обновлённый контрагент появляется в кабинете сразу
        from utils import armada_sync
        armada_sync.push_client_bg(str(inn))
    except Exception:
        import logging
        logging.exception('АРМАДА: не поставили контрагента %s на отправку', inn)
    return data[str(inn)]


def _to_sheet(inn, record):
    """25.11: копия в лист «Заказчики» (видно и правится в таблице) — в фоне, бот не ждёт таблицу."""
    import logging
    import threading

    def job():
        try:
            from gs.customers import put_client
            put_client(inn, record)
        except Exception:
            logging.exception('Заказчики: не записали реквизиты %s в таблицу', inn)
    if inn:
        threading.Thread(target=job, daemon=True).start()


def refresh_client(inn, name=''):
    """Перед счётом (в потоке): то, что в таблице, главнее — админ мог поправить ячейку."""
    try:
        from gs.customers import get_client
        sheet = get_client(inn, name)
    except Exception:
        return client(inn)
    if not sheet:
        return client(inn)
    data = load('clients')
    old = data.get(str(inn), {})
    data[str(inn)] = {**old, **{k: v for k, v in sheet.items() if k != 'req'},
                      'req': {**old.get('req', {}), **sheet.get('req', {})}}
    save('clients', data)
    return data[str(inn)]


def mark_closed(track_id, date):
    data = load('closed')
    data[str(track_id)] = date
    save('closed', data)


def remember_name(name, inn):
    """30.11: название заказчика → ИНН (из заявки/карточки) — по нему потом находим заказчика везде."""
    if name and inn:
        names = load('names')
        if names.get(str(name).strip().lower()) != str(inn):
            names[str(name).strip().lower()] = str(inn)
            save('names', names)
