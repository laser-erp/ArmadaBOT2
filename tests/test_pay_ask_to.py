"""3.12: письмо о дате оплаты — только на адрес заказа/заказчика, не «недавно писал». Без сети.
Запуск: python tests/test_pay_ask_to.py"""
import os
import sys
import tempfile
import types
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
cfg = types.ModuleType('config')
cfg.__dict__.update(admin=[1], token='', GS_table='', GS_macros='')
sys.modules['config'] = cfg
import gspread  # noqa: E402
gspread.service_account = lambda **kw: types.SimpleNamespace(open_by_url=lambda u: None)
from utils import bank_store, pay_ask, mailer  # noqa: E402
bank_store.BASE = tempfile.mkdtemp()
import handlers.admin.order_docs as od  # noqa: E402

OPTS = [{'to': 'mail.raketa@yandex.ru', 'why': 'недавно писал', 'message_id': 'x'}]
od.options = lambda tid: OPTS
SENT = []
mailer.send = lambda to, *a, **k: SENT.append(to) or 'mid1'
row = ['', '18.11.2026', 'ООО «Альтернативные линии»', '8 130', '', '', '01.12.2026', '', '', '', '', '40']
assert pay_ask.send(['40'], [row], '12', 'текст', 'ask') == '' and SENT == []
OPTS.insert(0, {'to': 'buh@alt.ru', 'why': 'карточка заказчика'})
assert pay_ask.send(['40'], [row], '12', 'текст', 'ask') == 'buh@alt.ru' and SENT == ['buh@alt.ru']
OPTS[:] = []  # заказ без заявки — карточка по названию (3.12: ИП Мирончук)
bank_store.save('clients', {'781141917507': {'name': 'ИП Мирончук Константин Олегович', 'email': 'k79812039101@yandex.ru'}})
row[2] = 'ИП Мирончук'
assert pay_ask.send(['40'], [row], '11', 'текст', 'ask') == 'k79812039101@yandex.ru'
row[2] = 'ООО «Логистический Путь»'
assert pay_ask.send(['40'], [row], '9', 'текст', 'ask') == ''
c = bank_store.load('clients'); c['без ИНН: Логистический Путь'] = {'name': 'ООО «Логистический Путь»', 'email': 'manager02@veterexpress.com'}
bank_store.save('clients', c)
assert pay_ask.send(['40'], [row], '9', 'текст', 'ask') == 'manager02@veterexpress.com'
print('OK')
# 3.12: ответ новым письмом (своя тема, без In-Reply-To на наше) — по адресу последнего вопроса об оплате
from handlers.admin import pay_ask_reply as par  # noqa: E402
bank_store.save('mail_sent', {'<a@x>': {'to': 'evro_fura@mail.ru', 'pay_ask_row': '806', 'pay_items': [{'key': '806'}]},
                              '<b@x>': {'to': 'other@x.ru', 'pay_ask_row': '1'}})
assert par._rec({'from': '_Еврофура_ <evro_fura@mail.ru>', 'in_reply_to': '<zzz@mail.ru>'})['pay_ask_row'] == '806'
assert par._rec({'from': 'x@y.ru', 'in_reply_to': ''}) is None
print('OK2')
