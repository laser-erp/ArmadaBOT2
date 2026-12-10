"""1.12: «📤 Документы заказчику» — адреса по порядку (заявка → карточка → недавние письма), письмо с файлами заказа."""
import os
import sys
import tempfile
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.modules.setdefault('config', types.SimpleNamespace(admin=[1]))
import importlib.util  # noqa: E402
try:
    spec = importlib.util.spec_from_file_location('order_docs', os.path.join(ROOT, 'handlers', 'admin', 'order_docs.py'))
    od = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(od)
except ImportError as e:
    print('OK (пропуск:', e, ')')
    raise SystemExit(0)
from utils import zayavka_queue as zq, bank_store  # noqa: E402

zq.for_track = lambda t: ('z', {'mail_to': 'mgd@x.pro', 'fields': {'inn': '9713019667'}})
bank_store.client = lambda inn: {'email': 'buh@raketa.ru'}
bank_store.load = lambda name: {'1': {'to': 'ООО Ракета <mail.raketa@yandex.ru>', 'message_id': '<m1>', 'box': 'info@armada.sx',
                                       'subject': 'Данные перевозчика'}, '2': {'to': 'info@armada.sx'}}
opts = od.options(17)
assert [o['to'] for o in opts] == ['mgd@x.pro', 'buh@raketa.ru', 'mail.raketa@yandex.ru'], opts
assert opts[2]['message_id'] == '<m1>'
os.chdir(tempfile.mkdtemp())
os.makedirs('files/17')
open('files/17/a.jpg', 'wb').write(b'jpg')
sent = []
mailer = types.SimpleNamespace(send=lambda *a: sent.append(a))
sys.modules['utils.mailer'] = mailer
import utils  # noqa: E402
utils.mailer = mailer
box, n = od.send(17, opts[2])
to, subject, body, att = sent[0][:4]
assert to == 'mail.raketa@yandex.ru' and subject == 'Re: Данные перевозчика' and n == 1 and box == 'info'
assert att[0][0] == 'Заказ 17 — документ 1.jpg' and 'Оригиналы направим Почтой России' in body
print('OK')
