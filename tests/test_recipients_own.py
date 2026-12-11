"""11.12: «кому отправить» — только адреса этого заказчика (чужие фирмы не подмешиваются).
Запуск: python tests/test_recipients_own.py"""
import os
import sys
import types
import tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
cfg = types.ModuleType('config')
cfg.__dict__.update(admin=[1], token='', GS_table='', GS_macros='', TOCHKA_JWT='x')
sys.modules['config'] = cfg
import gspread  # noqa: E402
gspread.service_account = lambda **kw: types.SimpleNamespace(open_by_url=lambda u: None)
from utils import bank_store  # noqa: E402
bank_store.BASE = tempfile.mkdtemp()

from utils import zayavka_queue as zq  # noqa: E402
from handlers.admin import order_docs as od  # noqa: E402

# заявка заказа №23 — Мирончук (pkfmetprom.ru); в почте есть письма от чужой фирмы (altlines.ru)
zq.for_track = lambda tid: ('20261211-104012-365', {
    'fields': {'customer': 'ИП Мирончук Константин Олегович', 'inn': '6673218065',
               'name': 'Индивидуальный предприниматель Мирончук Константин Олегович'},
    'mail_reply_to': 'Мирончук <manager@pkfmetprom.ru>',
    'mail_message_id': '<x@pkfmetprom.ru>', 'mail_box': 'info@armada.sx', 'mail_subject': 'Заявка'})
bank_store.save('clients', {'6673218065': {'name': 'Общество с ограниченной ответственностью',
                                           'email': 'buh@pkfmetprom.ru'}})  # 11.12: в карточке названия нет
bank_store.save('mail_replies', {
    '1': {'to': 'Ирина <irina@altlines.ru>', 'box': 'info@armada.sx', 'message_id': '<a@altlines.ru>'},  # чужая фирма
    '2': {'to': 'Отдел <logist@pkfmetprom.ru>', 'box': 'info@armada.sx', 'message_id': '<b@pkfmetprom.ru>'},
})

opts = od.options(23)
addrs = [o['to'] for o in opts]
assert addrs[0] == 'manager@pkfmetprom.ru', addrs        # из заявки — первым
assert 'buh@pkfmetprom.ru' in addrs, addrs               # из карточки заказчика
assert 'logist@pkfmetprom.ru' in addrs, addrs            # его же письма — можно
assert 'irina@altlines.ru' not in addrs, addrs           # чужая фирма — нельзя
assert len(opts) <= 5, opts
# 11.12: название берём из заявки/заказа, а не из пустой карточки — иначе кнопка была бы «ООО» или адресом
assert opts[0]['firm'] == 'ИП Мирончук К.О.', opts[0]
print('ok: в «кому отправить» только адреса этого заказчика')
