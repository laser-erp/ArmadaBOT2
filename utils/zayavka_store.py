"""Где лежат заявки: files/zayavki/<номер>/ — исходник и meta.json (поля, водитель, что дописали, отправлено ли).

files/ выкладка не трогает (deploy копирует только .py и photo/).
"""
import datetime
import json
import os
import threading

BASE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'files', 'zayavki')
_LOCK = threading.RLock()  # 16.12 (аудит 3.5): чтение-изменение-запись meta.json под локом + атомарная замена


def new():
    """Номер по времени до миллисекунды; занят (две заявки в одну мс — почта, пересылка пачкой) — следующий."""
    while True:
        zid = datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f')[:-3]
        try:
            os.makedirs(path(zid))
            return zid
        except FileExistsError:
            import time
            time.sleep(0.002)


def path(zid, name=''):
    return os.path.join(BASE, zid, name)


def load(zid):
    try:
        with open(path(zid, 'meta.json'), encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def save(zid, **changes):
    with _LOCK:
        meta = {**load(zid), **changes}
        p = path(zid, 'meta.json')
        tmp = f'{p}.{os.getpid()}.{threading.get_ident()}.tmp'
        try:
            with open(tmp, 'w', encoding='utf-8') as f:
                json.dump(meta, f, ensure_ascii=False, default=str)
            os.replace(tmp, p)
        finally:
            if os.path.exists(tmp):
                try:
                    os.remove(tmp)
                except OSError:
                    pass
    return meta
