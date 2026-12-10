"""Настройки бота, которые админ меняет в боте (Евгений 24.11: «сделать возможность менять эти даты»).

Файл bot_settings.json рядом с ботом на сервере. Выкладка его не трогает (копирует только .py и photo/).
"""
import json
import os

PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'bot_settings.json')
DEFAULTS = {'pay_days': [10, 25], 'remind_before': 1}


def load():
    try:
        with open(PATH, encoding='utf-8') as f:
            return {**DEFAULTS, **json.load(f)}
    except (OSError, ValueError):
        return dict(DEFAULTS)


def save(**changes):
    data = {**load(), **changes}
    with open(PATH, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False)
    return data
