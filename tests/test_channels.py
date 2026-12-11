"""11.12: привычный канал заказчика запоминается — в карточке кнопка ЭДО подписана по-другому.
Запуск: python tests/test_channels.py"""
import os
import sys
import tempfile
import types
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
cfg = types.ModuleType('config')
cfg.__dict__.update(admin=[1], token='', GS_table='', GS_macros='', TOCHKA_JWT='x')
sys.modules['config'] = cfg
import gspread  # noqa: E402
gspread.service_account = lambda **kw: types.SimpleNamespace(open_by_url=lambda u: None)
from utils import bank_store  # noqa: E402
bank_store.BASE = tempfile.mkdtemp()

from utils import channels  # noqa: E402
from handlers.admin import order_card as oc  # noqa: E402

# 1. запомнили / прочитали / неизвестное — пусто
assert channels.get('6673218065') == ''
assert channels.set_('6673218065', 'edo') == 'edo'
assert channels.get('6673218065') == 'edo'
assert channels.set_('6673218065', 'чепуха') == ''      # мусор не пишем
assert channels.get('6673218065') == 'edo'
assert channels.word('edo') == 'ЭДО' and channels.word('mail') == 'бумага (Почта)'

# 2. в карточке кнопка ЭДО подписана как привычный путь
class Track:
    id, status = 24, 'payment'


def cbs(m):
    return [(b.text, b.callback_data) for row in m.inline_keyboard for b in row]


k = cbs(oc.keys(Track(), 'K', {'bill': 1, 'act': 2}, {'cash': False, 'sent': '', 'scans': '', 'paid': '',
                                                       'got': '', 'cond': '', 'status': '', 'track': ''},
                None, True, channel='edo'))
edo = [t for t, d in k if d == 'oed_24']
assert edo and edo[0] == '✅ Счёт и акт по ЭДО', (edo, k)
k = cbs(oc.keys(Track(), 'K', {'bill': 1, 'act': 2}, {'cash': False, 'sent': '', 'scans': '', 'paid': '',
                                                       'got': '', 'cond': '', 'status': '', 'track': ''},
                None, True))
edo = [t for t, d in k if d == 'oed_24']
assert edo and 'отправить по ЭДО' in edo[0], edo

print('ok: канал заказчика запоминается, кнопка ЭДО подписана как привычный путь')
