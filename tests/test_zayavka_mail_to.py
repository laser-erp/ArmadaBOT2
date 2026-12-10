"""30.11: адрес для подписанной заявки, пересланной боту вручную, — первый чужой e-mail в тексте заявки. Без сети."""
import os
import sys
import types

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
for name in ('aiogram', 'aiogram.dispatcher', 'aiogram.types', 'utils.busy', 'utils.zayavka_store'):
    sys.modules.setdefault(name, types.ModuleType(name))
sys.modules['aiogram'].Dispatcher = object
sys.modules['aiogram.dispatcher'].FSMContext = object
for n in ('CallbackQuery', 'InlineKeyboardMarkup', 'InlineKeyboardButton', 'InputFile'):
    setattr(sys.modules['aiogram.types'], n, object)
sys.modules['utils.busy'].busy = sys.modules['utils.busy'].run = None
import utils  # noqa: E402
utils.zayavka_store = sys.modules['utils.zayavka_store']
sys.modules['gs.customers'] = types.SimpleNamespace(get_client=lambda inn: {})
import importlib.util  # noqa: E402  — по пути, минуя handlers/admin/__init__
_spec = importlib.util.spec_from_file_location('zayavka_sign', os.path.join(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))), 'handlers', 'admin', 'zayavka_sign.py'))
_m = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_m)
mail_of = _m.mail_of

text = ('Транспортная компания ООО «ГЕОТЕХНОЛОГИЯ СПБ»\nmgd@gruzovozkin.pro, 89000000001\n...\n'
        'E-mail: info@gruzovozkin.pro\nE-mail: info@armada.sx')
assert mail_of({'text': text, 'fields': {'inn': '7807039055'}}) == 'mgd@gruzovozkin.pro'
assert mail_of({'text': 'E-mail: info@armada.sx', 'fields': {}}) == ''
sys.modules['gs.customers'] = types.SimpleNamespace(get_client=lambda inn: {'email': 'buh@client.ru, x@y.ru'})
assert mail_of({'text': text, 'fields': {'inn': '7807039055'}}) == 'buh@client.ru'  # карточка заказчика — первой
print('OK')
