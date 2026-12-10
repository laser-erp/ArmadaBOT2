"""9.12: сообщение «Начислена оплата…» — с меню водителя (кнопки «Выехал»/«Закрыть смену» под последним сообщением).
Запуск: python tests/test_salary_menu.py"""
import asyncio
import os
import sys
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT); os.chdir(ROOT)
cfg = types.ModuleType('config')
cfg.__dict__.update(DATABASE_URL='postgresql+asyncpg://u:p@localhost/x', GS_macros='', GS_table='', admin=[1],
                    bot_api='123:ABC', employees=[], host='', name='', password='', port='', token='', user='')
sys.modules['config'] = cfg
import gspread
gspread.service_account = lambda **kw: types.SimpleNamespace(open_by_url=lambda u: None)
from utils import salary, service

SENT = []


class Bot:
    async def send_message(self, chat, text, reply_markup=None):
        SENT.append((chat, text, reply_markup))


class DB:
    async def execute(self, *a, **k): pass
    async def commit(self): pass


async def get_track(db, i): return types.SimpleNamespace(user_id=77, salary=0, track='А → Б')
async def get_rider(db, u): return types.SimpleNamespace(user_id=77, username='Наволоцкий Е.Н.', balance=0)
async def noop(*a, **k): return None
async def run(fn, *a): return fn(*a) if callable(fn) else fn


class Ws:
    def cell(self, *a): return types.SimpleNamespace(value='М277НО198')
    def update(self, *a): pass


salary.get_all_tracks_by_id, salary.get_rider_by_user_id = get_track, get_rider
salary.update_tracking_status = salary.update_balance = noop
salary.sheet_main = lambda book: Ws()
salary._book = lambda: None
salary.find_id = lambda t: 5
salary.driver_rate = lambda name, car: 0.3
import utils.busy
utils.busy.run = run

MENU = object()


async def menu(user_id, db): return MENU


service.choose_menu = menu
text = asyncio.run(salary.apply_salary(DB(), Bot(), 23, '8000'))
assert SENT and SENT[0][1].startswith('Начислена оплата за заказ №23') and '2400' in SENT[0][1], SENT
assert SENT[0][2] is MENU, SENT  # меню — под сообщением об оплате
assert '2400' in text
print('OK')
