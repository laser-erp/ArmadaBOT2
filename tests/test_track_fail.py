import os
import re
import sys
import types

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
cfg = types.ModuleType('config')
cfg.__dict__.update(admin=[1], token='', GS_table='', GS_macros='')
sys.modules['config'] = cfg
import gspread  # noqa: E402
gspread.service_account = lambda **kw: types.SimpleNamespace(open_by_url=lambda u: None)
from utils import post_track  # noqa: E402
from handlers.admin import track_fail as tf  # noqa: E402

# статусы, на которые письмо заказчику уходит / не уходит
assert re.search(post_track.FAIL, 'Неудачная попытка вручения')
assert re.search(post_track.FAIL, 'неудачная  попытка вручения 2')
assert not re.search(post_track.FAIL, 'Прибыло в место вручения') and not re.search(post_track.FAIL, 'Вручено')

# текст письма
intro, items, outro, text = tf.body('80204028171025', '197198')
assert '197198' in intro and items == ['Трек-номер: 80204028171025'] and 'pochta.ru/tracking#80204028171025' in outro
assert 'по вашему адресу' in tf.body('x')[0]
assert 'за ваш счёт' in outro and 'Просим получить письмо в указанный срок' in outro

# адрес — только «уверенный»: «недавно писал» не берём
from handlers.admin import order_docs  # noqa: E402
order_docs.options = lambda tid: [{'to': 'a@x.ru', 'why': 'недавно писал'}]
sent = []
import utils  # noqa: E402
mailer = types.ModuleType('utils.mailer')
mailer.send = lambda *a, **k: sent.append(a)
sys.modules['utils.mailer'] = mailer
utils.mailer = mailer
assert tf.send('22', '80204028171025') is None and sent == []
order_docs.options = lambda tid: [{'to': 'a@x.ru', 'why': 'недавно писал'}, {'to': 'mgd@x.ru', 'why': 'адрес из заявки', 'subject': 'Заявка'}]
fake = types.ModuleType('gs.pay_calendar')
fake.mark_scans = lambda tid, text: 1
sys.modules['gs.pay_calendar'] = fake
import gs  # noqa: E402
gs.pay_calendar = fake
tf._index = lambda t: '197198'
assert tf.send('22', '80204028171025') == 'mgd@x.ru' and sent[0][0] == 'mgd@x.ru' and sent[0][1] == 'Re: Заявка'
print('ok')
