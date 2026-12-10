"""Статус водителя между заказами: None → «Выехал» → «На загрузке» → создал заказ → «Загрузился» → закрыл (Евгений 18.11).

1.12: шаги заказа идут строго по порядку (кнопка «Закрыть заказ» — только после «📦 Загрузился»), поэтому статус
хранится в файле files/trip_status.json — перезапуск/обновление бота посреди заказа шаг не сбрасывает.
"""
import json
import os

FILE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'files', 'trip_status.json')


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
        with open(FILE, 'w', encoding='utf-8') as f:
            json.dump({str(k): v for k, v in _status.items()}, f)
    except OSError:
        pass


def get(user_id):
    return _status.get(user_id)


def _set(user_id, value):
    _status[user_id] = value
    _save()


def set_departed(user_id):
    _set(user_id, 'departed')


def set_loading(user_id):
    _set(user_id, 'loading')


def set_loaded(user_id):  # 1.12: «📦 Загрузился» — едет на выгрузку
    _set(user_id, 'loaded')


def reset(user_id):
    _status.pop(user_id, None)
    _save()
