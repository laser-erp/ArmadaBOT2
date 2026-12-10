"""Разово 3.12: ответ ИП Лунева (11:23, новым письмом с evro_fura@mail.ru) бот пропустил: «Оплата по заявке до 08.12
5-7 бд. И прошу прислать договор». 1) почта в карточке — evro_fura@mail.ru (как в заявке и в ответе; была evro-fura);
2) обещанная дата оплаты рейса 25.11 (строка 806) — 08.12.2026 в «Платёжный календарь»."""
import datetime
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT); os.chdir(ROOT)
from utils import bank_store, pay_remind  # noqa: E402

data = bank_store.load('clients')
data.setdefault('761002429796', {})['email'] = 'evro_fura@mail.ru'
bank_store.save('clients', data)
pay_remind.set_promised('806', datetime.date(2026, 12, 8))
print('Лунев: почта evro_fura@mail.ru, обещанная дата оплаты 08.12.2026')
