"""Статус водителя между заказами: None → «Выехал» → «На загрузке» → создал заказ → «Загрузился» → закрыл (Евгений 18.11).

1.12: шаги заказа идут строго по порядку (кнопка «Закрыть заказ» — только после «📦 Загрузился»), поэтому статус
хранится в файле files/trip_status.json — перезапуск/обновление бота посреди заказа шаг не сбрасывает.
"""
import json
import os
import threading

FILE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'files', 'trip_status.json')
_LOCK = threading.RLock()  # 16.12 (аудит 3.5): запись под локом, атомарная замена tmp → os.replace


def _load():
    try:
        with open(FILE, encoding='utf-8') as f:
            return {int(k): v for k, v in json.load(f).items()}
    except (OSError, ValueError):
        return {}


_status = _load()


def _save():
    try:
        os.makedirs(os.path.dirname(FILE), exist_ok=True)
        tmp = f'{FILE}.{os.getpid()}.{threading.get_ident()}.tmp'
        try:
            with open(tmp, 'w', encoding='utf-8') as f:
                json.dump({str(k): v for k, v in _status.items()}, f)
            os.replace(tmp, FILE)
        finally:
            if os.path.exists(tmp):
                try:
                    os.remove(tmp)
                except OSError:
                    pass
    except OSError:
        pass


def get(user_id):
    return _status.get(user_id)


def _set(user_id, value):
    with _LOCK:
        _status[user_id] = value
        _save()


def set_departed(user_id):
    _set(user_id, 'departed')


def set_loading(user_id):
    _set(user_id, 'loading')


def set_loaded(user_id):  # 1.12: «📦 Загрузился» — едет на выгрузку
    _set(user_id, 'loaded')


# 15.12: шаги выгрузки (факт разгрузки, utils/unload_facts) — статус «на выгрузке» → «Выгружают» → убыл → …
UNLOAD = ('unload', 'unloading', 'unload_departed', 'cargo', 'unload_done')


def set_unload(user_id):  # «🚚 Прибыл на выгрузку»
    _set(user_id, 'unload')


def set_unloading(user_id):  # «⏳ Выгружают»
    _set(user_id, 'unloading')


def set_unload_departed(user_id):  # «🏁 Убытие»
    _set(user_id, 'unload_departed')


def set_cargo(user_id):  # состояние груза отмечено
    _set(user_id, 'cargo')


def set_unload_done(user_id):  # замечания сохранены — можно «Закрыть заказ»
    _set(user_id, 'unload_done')


def in_unload(user_id):
    """Водитель уже на выгрузке (статус из шагов выгрузки)."""
    return get(user_id) in UNLOAD


async def active_orders(db, user_id):
    """Активные заказы водителя в БД (status == 'active') — 16.12: trip_status сбрасывается сразу после создания."""
    from utils.db_query import get_all_tracks_by_user_id
    try:
        tracks = await get_all_tracks_by_user_id(db, user_id)
    except Exception:  # база недоступна — шаг не роняем, остаётся проверка по trip_status
        import logging
        logging.exception('Не проверили активные заказы водителя %s', user_id)
        return []
    return [t for t in tracks if t.status == 'active']


async def busy(db, user_id):
    """Идёт заказ: шаг в trip_status («На загрузке», «Загрузился», выгрузка) ИЛИ активный заказ в БД.
    Смену закрывать/аннулировать рано, пока заказ не закрыт."""
    if get(user_id) in ('loading', 'loaded') + UNLOAD:
        return True
    return bool(await active_orders(db, user_id))


def reset(user_id):
    with _LOCK:
        _status.pop(user_id, None)
        _save()
