"""7.12: «📮 Трек заказчику» — письмо с треком и запись в календарь (столбец O). Без сети. Запуск: python tests/test_track_send.py"""
import ast
import datetime
import os
import sys
import types
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
SENT, MARKS = [], []
mailer = types.SimpleNamespace(send=lambda *a: SENT.append(a))
sys.modules['utils.mailer'] = mailer
sys.modules['utils.mail_sign'] = types.SimpleNamespace(info_text=lambda: 'Подпись', text=lambda: 'Подпись бух')
pc = types.SimpleNamespace(mark_scans=lambda tid, text: MARKS.append((tid, text)) or 27)
sys.modules['gs.pay_calendar'] = pc
import utils  # noqa: E402
import tempfile  # noqa: E402
from utils import bank_store  # noqa: E402
bank_store.BASE = tempfile.mkdtemp()
import gs  # noqa: E402
utils.mailer, utils.mail_sign, gs.pay_calendar = mailer, sys.modules['utils.mail_sign'], pc
ns_extra = {'bank_store': bank_store}
src = open(os.path.join(ROOT, 'handlers/admin/track_send.py'), encoding='utf-8').read()
fn = next(n for n in ast.parse(src).body if isinstance(n, ast.FunctionDef) and n.name == 'send')
ns = {'bank_store': bank_store, 'datetime': datetime, 'company': types.SimpleNamespace(get=lambda k: 'ООО «АРМАДА»')}
exec(compile(ast.Module([fn], []), 'ts', 'exec'), ns)
day, row = ns['send']({'tid': '18', 'track': '80204028171025'}, {'to': 'a@geo.ru', 'subject': 'Счёт', 'message_id': 'm1', 'box': 'info'})
to, subject, body = SENT[0][:3]
assert to == 'a@geo.ru' and subject == 'Re: Счёт' and '80204028171025' in body and 'pochta.ru/tracking#80204028171025' in body, SENT
assert SENT[0][3] == [] and SENT[0][4] == 'm1'  # без вложений, в ту же переписку
assert MARKS == [(18, f'{day:%d.%m.%Y} трек 80204028171025 → a@geo.ru')] and row == 27, MARKS
assert bank_store.load('track_offer') == {'80204028171025': 'sent'}
print('OK')
