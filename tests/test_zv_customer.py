"""9.12: «✏️ Заказчик» в карточке заявки (название и ИНН одной строкой). Запуск: python tests/test_zv_customer.py"""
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
from handlers.admin.zayavka_edit import apply, FIELDS
from handlers.admin.zayavka import send_menu

assert 'customer' in FIELDS
f = apply({'customer': '', 'inn': ''}, 'customer', 'ООО ПКФ «Метпром-Урал», ИНН 6673218065')
assert f['customer'] == 'ООО ПКФ «Метпром-Урал»' and f['inn'] == '6673218065', f
f = apply({'customer': 'А', 'inn': '1234567890'}, 'customer', 'ООО Ромашка')
assert f['customer'] == 'ООО Ромашка' and f['inn'] == '1234567890', f  # ИНН не написали — прежний остаётся
f = apply({'customer': 'А', 'inn': '1234567890'}, 'customer', '-')
assert f['customer'] == '', f
assert 'zv_e_customer' in [b.callback_data for row in send_menu().inline_keyboard for b in row]
print('OK')
