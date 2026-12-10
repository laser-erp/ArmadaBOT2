"""7.12: счёт поставщика → платёжка на подпись в Точке (тело по спецификации), оплачено, срок. Без сети.
Запуск: python tests/test_supplier_bills.py"""
import asyncio
import datetime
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
from utils import supplier_bills as sb  # noqa: E402

BILL = ('Счет на оплату № 7712-55 от 30.11.2026\nПоставщик: ПАО "ВымпелКом" ИНН 7713076301 КПП 997750001\n'
        'Банк получателя ПАО Сбербанк г. Москва БИК 044525225 Сч. № 30101810400000000225\n'
        'Сч. № 40702810938000005678\nПокупатель: ООО «Армада» ИНН 7802655283\nИтого к оплате: 1 234,56 руб.\n'
        'В т.ч. НДС (20%) 205,76')
p = sb.parse(BILL)
assert p['inn'] == '7713076301' and p['kpp'] == '997750001', p
assert p['accountId'] == '40702810938000005678/044525225' and p['bankCorrAccount'] == '30101810400000000225', p
assert p['no'] == '7712-55' and p['date'] == '30.11.2026' and p['nds'] == '205,76', p
letter = {'from': 'invoice@beeline.ru', 'subject': 'Счёт за услуги связи'}
bid = sb.new(letter, {'who': 'Билайн (связь)', 'sum': '1 234,56', 'due': '10.12.2026'}, BILL)
rec = sb.get(bid)
assert not sb.missing(rec), sb.missing(rec)
b = sb.body(rec, '40702810003500000001/044525104', datetime.date(2026, 12, 7))['Data']
need = ['accountCode', 'bankCode', 'counterpartyBankBic', 'counterpartyAccountNumber', 'counterpartyName',
        'paymentAmount', 'paymentDate', 'paymentPurpose']
assert all(b.get(k) for k in need), b
assert b['accountCode'] == '40702810003500000001' and b['bankCode'] == '044525104' and b['paymentAmount'] == 1234.56
assert b['paymentDate'] == '2026-12-07' and b['paymentPurpose'] == 'Оплата по счёту № 7712-55 от 30.11.2026. В т.ч. НДС 205,76 руб.'
# реквизиты запомнены по отправителю — следующий счёт без PDF уже с ними
bid2 = sb.new(letter, {'who': 'Билайн', 'sum': '900', 'due': ''}, 'Счёт за декабрь')
assert sb.get(bid2)['accountId'] == rec['accountId'] and not sb.missing(sb.get(bid2))
assert [x for x, _ in sb.due_soon(datetime.date(2026, 12, 9))] == [bid]
sb.put(bid, status='paid')
assert sb.due_soon(datetime.date(2026, 12, 9)) == []
# кнопка «Создать в банке» → for_sign с телом; 403 — понятный ответ
from handlers.admin import supplier_bill as h  # noqa: E402
from utils import tochka  # noqa: E402
CALLS, OUT = [], []
tochka.account = lambda: ('40702810003500000001/044525104', 'C1')
tochka.for_sign = lambda body: CALLS.append(body) or ('req-1', 'https://i.tochka.com/sign/req-1')


async def ans(*a, **k):
    OUT.append(a[0] if a else '')
q = types.SimpleNamespace(data=f'sb_go_{bid2}', answer=ans, message=types.SimpleNamespace(answer=ans))
asyncio.run(h.go(q))
assert CALLS and sb.get(bid2)['status'] == 'to_sign' and 'i.tochka.com/sign' in OUT[-1], OUT
import requests  # noqa: E402


def deny(body):
    raise requests.HTTPError(response=types.SimpleNamespace(status_code=403, text='Forbidden'))
tochka.for_sign = deny
asyncio.run(h.go(q))
assert 'CreatePaymentForSign' in OUT[-1]
print('OK')
