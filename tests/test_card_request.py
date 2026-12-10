"""2.12: /kartochka — у кого нет р/с или БИК, кому писать (в переписку заявки). Без сети.
Запуск: python tests/test_card_request.py"""
import os
import sys
import types
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
cfg = types.ModuleType('config')
cfg.__dict__.update(admin=[1], token='', GS_table='', GS_macros='')
sys.modules['config'] = cfg
import gspread  # noqa: E402
gspread.service_account = lambda **kw: types.SimpleNamespace(open_by_url=lambda u: None)
from handlers.admin import card_request as cr  # noqa: E402
import gs.customers as C  # noqa: E402
ROWS = [['Заказчик'], ['ООО «Ракета»', '', '', '', '9713019667', '', '', '', '', '', '', 'адрес', 'mail.raketa@yandex.ru'],
        ['ИП Лунев', '', '', '', '761002429796', '', '40802810120000529690', '044525104']]
C._sheet = lambda: types.SimpleNamespace(get_all_values=lambda: ROWS)
assert cr.lacking() == [('9713019667', 'ООО «Ракета»')], cr.lacking()
cr.track_of = lambda inn: 17
import handlers.admin.order_docs as od  # noqa: E402
od.options = lambda tid: [{'to': 'mail.raketa@yandex.ru', 'why': 'откуда пришла заявка', 'message_id': '<m@y>', 'subject': 'Заявка'}]
cr.bank_store.client = lambda inn: {'email': 'mail.raketa@yandex.ru'}
opts = cr.options('9713019667')
assert len(opts) == 1 and opts[0]['message_id'] == '<m@y>', opts
SENT = []
import utils.mailer as mailer  # noqa: E402
import utils.mail_sign as ms  # noqa: E402
mailer.send = lambda *a, **k: SENT.append(a)
ms.info_text = lambda: 'Армада'
cr.send('9713019667', opts[0])
assert SENT[0][0] == 'mail.raketa@yandex.ru' and SENT[0][1] == 'Re: Заявка' and 'карточку предприятия' in SENT[0][2], SENT
print('OK')
