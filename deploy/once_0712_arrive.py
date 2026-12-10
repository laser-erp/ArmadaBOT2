"""Разово 7.12: сегодня почасовая заявка Мирончука; «На загрузке» Наволоцкий нажал в 09:32 — до учёта времени
(utils/trip_times). Записываем это прибытие, чтобы при закрытии заказа бот посчитал часы (водитель подтвердит/поправит).
Только если заказ ещё не закрыт после обновления (иначе время прибытия не к чему привязать)."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT); os.chdir(ROOT)
from utils import bank_store, trip_status  # noqa: E402

UID = 5803525583
d = bank_store.load('trip_times') or {}
if trip_status.get(UID) in ('loading', 'loaded') and f'u{UID}' not in d:
    d[f'u{UID}'] = {'arrive': '2026-12-07T09:32'}
    bank_store.save('trip_times', d)
    print('Прибытие 07.12 09:32 записано')
else:
    print('Прибытие не записывал: заказ уже закрыт или время есть', trip_status.get(UID))
