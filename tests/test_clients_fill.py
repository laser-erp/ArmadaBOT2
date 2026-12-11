"""11.12: карточка заказчика дозаполняется тем, что бот уже знает (название из заявок/писем, почта).
Запуск: python tests/test_clients_fill.py"""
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
from utils import clients_fill  # noqa: E402

bank_store.save('clients', {
    '1': {'name': 'Общество с ограниченной ответственностью', 'email': 'mgd@gruzovozkin.pro'},
    '2': {'name': 'ООО ПКФ «Метпром-Урал»', 'email': ''},
    '3': {'name': '', 'email': ''},
})
bank_store.save('mail_replies', {'x': {'from': 'ООО Ракета <mail.raketa@yandex.ru>'}})

# 1. формальное «ООО» заменяется настоящим названием
ch = clients_fill.fill('1', name='Общество с ограниченной ответственностью «ГЕОТЕХНОЛОГИЯ СПБ» Мешков Г.Д.')
assert 'ГЕОТЕХНОЛОГИЯ' in ch['name'], ch
assert 'ГЕОТЕХНОЛОГИЯ' in bank_store.client('1')['name']

# 2. нормальное название не затирается, пустая почта — заполняется
ch = clients_fill.fill('2', name='Другое название', email='logo1@pkfmetprom.ru')
assert ch == {'email': 'logo1@pkfmetprom.ru'}, ch
assert bank_store.client('2')['name'] == 'ООО ПКФ «Метпром-Урал»'

# 3. пустая карточка заполняется целиком
ch = clients_fill.fill('3', name='ИП Иванов Иван Иванович', email='i@ivanov.ru')
assert ch['name'] == 'ИП Иванов Иван Иванович' and ch['email'] == 'i@ivanov.ru', ch

# 4. название по адресу — из письма
assert clients_fill.name_for('mail.raketa@yandex.ru') == 'ООО Ракета'
assert clients_fill.name_for('нет@такого.ру') == ''

# 5. обрывок заявки в карточку не попадает
ch = clients_fill.fill('4', name='ООО АТП-15 ЛОГИСТИКА. Перевозчик : ООО АРМАДА')
assert ch == {}, ch
assert not bank_store.client('4').get('name')

print('ok: карточки заказчиков дозаполняются, готовое не затирается')
