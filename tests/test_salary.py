"""Проверка напоминания о З/П и «📅 Дни выплаты ЗП» без Telegram и Google.
Запуск: python3 tests/test_salary.py"""
import asyncio
import datetime
import os
import sys
import tempfile
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT); os.chdir(ROOT)
# --- заглушки config, gs.gs (gspread), sqlalchemy-запросов, aiogram ---
cfg = types.ModuleType('config'); cfg.admin = [1]; sys.modules['config'] = cfg
ROWS = [
    ['', '', '06.11.2026', '', 'Иван', 'ООО А', '', '', '4500'],
    ['', '', '06.11.2026', '', 'Иван', 'ООО Б', '', '', '2400'],
    ['', '', '11.11.2026', '', 'Пётр', 'ООО В', '', '', '2 100'],
    ['', '', '11.11.2026', '', 'Пётр', 'ООО Г', '', '', '3600'],
    ['', '', '12.11.2026', '', 'Пётр', 'ООО Д', '', '', ''],          # без ставки
    ['', '', '13.11.2026', '', 'Иван', 'Тестовый заказ', '', '', '999'],
    ['', '', '20.11.2026', '', 'Иван', 'ООО Е', '', '', '5000'],      # вне периода
    ['', '', '14.11.2026', '', 'Сергей', 'ООО Ж', '', '', '1000'],    # нет в боте
    ['Дата', '', 'Дата', '', 'Водитель'],
]
FAIL = {'on': False}
class Sheet:
    def get_all_values(self):
        if FAIL['on']: raise RuntimeError('429')
        return ROWS
gsm = types.ModuleType('gs.gs'); gsm._book = lambda: types.SimpleNamespace(sheet1=Sheet()); sys.modules['gs.gs'] = gsm
rf = types.ModuleType('gs.row_fill'); rf._settings = lambda: None; rf.car_consumption = lambda *a: 0; sys.modules['gs.row_fill'] = rf
R = [types.SimpleNamespace(user_id=1, username='Иван', balance=6900), types.SimpleNamespace(user_id=2, username='пётр ', balance=0)]
T = {1: [types.SimpleNamespace(status='done', time='06.11.2026', salary=4500)], 2: []}
dbq = types.ModuleType('utils.db_query')
async def get_all_rider(sf): return R
async def get_all_tracks_by_user_id(s, uid): return T[uid]
dbq.get_all_rider, dbq.get_all_tracks_by_user_id = get_all_rider, get_all_tracks_by_user_id
sys.modules['utils.db_query'] = dbq
aio = types.ModuleType('aiogram'); aio.Dispatcher = object
disp = types.ModuleType('aiogram.dispatcher'); disp.FSMContext = object
tps = types.ModuleType('aiogram.types'); tps.Message = tps.CallbackQuery = object
class _Btn:
    def __init__(self, text, callback_data): self.text, self.callback_data = text, callback_data
class _Markup:
    def __init__(self, **kw): self.rows = []
    def add(self, *b): self.rows.extend(b); return self
tps.InlineKeyboardButton, tps.InlineKeyboardMarkup = _Btn, _Markup
sys.modules.update({'aiogram': aio, 'aiogram.dispatcher': disp, 'aiogram.types': tps})

from utils import bot_settings
bot_settings.PATH = os.path.join(tempfile.mkdtemp(), 'bot_settings.json')
from utils import salary_notice as sn
import importlib.util
spec = importlib.util.spec_from_file_location('pset', 'handlers/admin/settings.py')
hs = importlib.util.module_from_spec(spec); spec.loader.exec_module(hs)  # без handlers/admin/__init__ (там весь бот)


class Sess:
    async def __aenter__(self): return None
    async def __aexit__(self, *a): return False


def check():
    today = datetime.date(2026, 11, 24)
    assert sn.pay_period(today) == (datetime.date(2026, 11, 1), datetime.date(2026, 11, 15))
    assert sn.is_reminder_day(today)
    text = asyncio.run(sn.build_notice(Sess, today))
    print(text, '\n')
    assert '6 900 ₽ за 2 заказ(ов)' in text and '5 700 ₽ за 2 заказ(ов)' in text
    assert 'ещё 1 заказ(ов) без ставки' in text and 'Сергей: 1 000 ₽' in text and '999' not in text
    assert 'Источник: Google Таблица' in text
    FAIL['on'] = True
    text = asyncio.run(sn.build_notice(Sess, today))
    assert 'суммы по базе бота' in text and '4 500 ₽ за 1 заказ(ов)' in text
    FAIL['on'] = False
    # дни выплаты из настроек
    assert hs.parse_days('25, 10') == [10, 25] and hs.parse_days('10') is None and hs.parse_days('0 32') is None
    assert hs.parse_days('5 5') is None
    bot_settings.save(pay_days=[5, 20], remind_before=2)
    assert sn.next_payday(today) == datetime.date(2026, 12, 5)
    assert sn.is_reminder_day(datetime.date(2026, 12, 3)) and not sn.is_reminder_day(today)
    assert sn.pay_period(datetime.date(2026, 12, 3)) == (datetime.date(2026, 11, 16), datetime.date(2026, 11, 30))
    assert '5 и 20 числа' in hs._text() and any(b.text.startswith('✅ за 2') for b in hs._menu().rows)
    print('OK')


check()
