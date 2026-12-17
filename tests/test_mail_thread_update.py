"""17.12: письмо из переписки дополняет существующую заявку (время/маршрут/контакт выгрузки)."""
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
cfg = __import__('types').ModuleType('config')
cfg.__dict__.update(admin=[1], GS_macros='', GS_table='')
sys.modules['config'] = cfg
import gspread  # noqa: E402
gspread.service_account = lambda **kw: __import__('types').SimpleNamespace(open_by_url=lambda u: None)
from utils import bank_store, zayavka_store, mail_thread_update as T  # noqa: E402

bank_store.BASE = tempfile.mkdtemp()
zayavka_store.BASE = tempfile.mkdtemp()
bank_store.save('clients', {'7805694717': {'name': 'ООО «АС-НОВА»'}})
ZID = '20261217-131015-481'
os.makedirs(zayavka_store.path(ZID))
zayavka_store.save(ZID, fields={'date': '19.12.2026', 'time': '09:00', 'load': 'старый', 'unload': 'мусор',
                                'customer': 'ООО «AC-HOBA» Код АТИ', 'inn': '7805694717', 'price': 9000},
                   mail_from='Светлана <svet_dzhalaya@mail.ru>', mail_subject='Re: заявка',
                   mail_message_id='<id-1>', mail_box='info@armada.sx')
MSGS = [
    {'id': '<id-3>', 'ts': 3, 'body': 'контакт на Чугунной улице (19/12/2026):\n\nул. Чугунная, д. 20\n\nКонюхов Денис Петрович +7 (911)730-15-51'},
    {'id': '<id-2>', 'ts': 2, 'body': 'Заявка на субботу во вложении. Чуть позже пришлю контакт на выгрузке.'},
    {'id': '<id-1>', 'ts': 1, 'body': '19 декабря (суббота)- подача авто в 8,00\nМаршрут: проспект Александровской фермы, д. 29 – ул. Чугунная, д. 20\nНужна небольшая машина (открытый борт). Ограничение по высоте до 3,9 м.\nС уважением,\nООО "АС-НОВА"'},
]
r = T.apply({'from': 'Светлана <svet_dzhalaya@mail.ru>', 'subject': 'Re: заявка',
             'message_id': '<id-3>', 'box': 'info@armada.sx'}, messages=MSGS)
assert r and r['zid'] == ZID and r['changed'], r
meta = zayavka_store.load(ZID)
f = meta['fields']
assert f['time'] == '08:00' and f['date'] == '19.12.2026', f
assert f['unload'] == 'ул. Чугунная, д. 20' and f['customer'] == 'ООО «АС-НОВА»', f
assert 'Конюхов' in f.get('unload_contact', '') and 'открытый борт' in f.get('requirements', ''), f
assert f.get('contact_name') == 'Светлана', f
assert meta.get('mail_thread_ids') and '<id-1>' in meta['mail_thread_ids'], meta
print('test_mail_thread_update OK')
